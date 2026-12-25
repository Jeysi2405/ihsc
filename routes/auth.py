import threading
import time
from functools import wraps
from urllib.parse import urlsplit
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash, generate_password_hash
from database.db import get_db
from services.audit import get_client_ip, log_action

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

LOGIN_RATE_LIMIT_MAX_ATTEMPTS = 5
LOGIN_RATE_LIMIT_WINDOW_SECONDS = 300
LOGIN_RATE_LIMIT_MAX_KEYS = 2000
_login_failures: dict[tuple[str, str], list[float]] = {}
_login_rate_lock = threading.Lock()


def reset_login_rate_limit():
    """Clears in-memory login rate-limit state (intended for tests)."""
    with _login_rate_lock:
        _login_failures.clear()


def _prune_login_attempts_locked(rate_key: tuple[str, str], now: float) -> list[float]:
    cutoff = now - LOGIN_RATE_LIMIT_WINDOW_SECONDS
    if len(_login_failures) > LOGIN_RATE_LIMIT_MAX_KEYS:
        stale_keys = [
            k for k, vals in _login_failures.items()
            if not any(ts > cutoff for ts in vals)
        ]
        for k in stale_keys:
            _login_failures.pop(k, None)
        while len(_login_failures) > LOGIN_RATE_LIMIT_MAX_KEYS:
            _login_failures.pop(next(iter(_login_failures)), None)

    recent = [ts for ts in _login_failures.get(rate_key, []) if ts > cutoff]
    if recent:
        _login_failures[rate_key] = recent
    else:
        _login_failures.pop(rate_key, None)
    return recent


def _is_login_rate_limited(rate_key: tuple[str, str], now: float) -> bool:
    with _login_rate_lock:
        return len(_prune_login_attempts_locked(rate_key, now)) >= LOGIN_RATE_LIMIT_MAX_ATTEMPTS


def _record_login_failure(rate_key: tuple[str, str], now: float) -> None:
    with _login_rate_lock:
        recent = _prune_login_attempts_locked(rate_key, now)
        recent.append(now)
        _login_failures[rate_key] = recent


def _clear_login_failures(rate_key: tuple[str, str]) -> None:
    with _login_rate_lock:
        _login_failures.pop(rate_key, None)

def is_safe_redirect_url(target: str) -> bool:
    """Verifies that redirect target is relative and points only to the local application."""
    if not target:
        return False
    # Avoid protocol-relative URLs (e.g. '//evil.com') and javascript: or external domains
    if target.startswith('//') or target.startswith('\\\\'):
        return False
    parsed = urlsplit(target)
    return parsed.scheme == '' and parsed.netloc == '' and parsed.path.startswith('/')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this station.', 'warning')
            return redirect(url_for('auth.login', next=request.path))
        return f(*args, **kwargs)
    return decorated_function

def get_role_landing_url(role_name: str) -> str:
    """Returns the primary landing page URL for a given staff role."""
    mapping = {
        'Receptionist': ('billing.intake', {}),
        'Cashier': ('billing.dashboard', {}),
        'Medical Records': ('records.queue', {}),
        'Physician': ('physician.queue', {}),
        'General Manager': ('reports.dashboard', {}),
        'Lab Tech': ('station.lab_queue', {}),
        'X-ray Staff': ('station.station_queue', {'station_code': 'XRAY'}),
        'Optical Staff': ('station.station_queue', {'station_code': 'OPTICAL'}),
        'Vital Signs Staff': ('station.station_queue', {'station_code': 'VITALS'}),
        'ECG Staff': ('station.station_queue', {'station_code': 'ECG'}),
        'Audiometry Staff': ('station.station_queue', {'station_code': 'AUDIO'}),
        'Dental Staff': ('station.station_queue', {'station_code': 'DENTAL'}),
        'Psychology Staff': ('station.station_queue', {'station_code': 'PSYCH'}),
        'Administrator': ('dashboard', {}),
    }
    endpoint, kwargs = mapping.get(role_name, ('dashboard', {}))
    return url_for(endpoint, **kwargs)

def roles_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash('Please log in to access this station.', 'warning')
                return redirect(url_for('auth.login', next=request.path))
            if session.get('role_name') not in allowed_roles:
                log_action(
                    'ACCESS_DENIED',
                    'Authorization',
                    f"User {session.get('username')} (role={session.get('role_name')}) denied access to {request.path}."
                )
                flash('Access denied. You do not have permission to access this module.', 'danger')
                return redirect(get_role_landing_url(session.get('role_name')))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def get_current_user():
    if 'user_id' not in session:
        return None
    return {
        'id': session.get('user_id'),
        'user_id': session.get('user_id'),
        'username': session.get('username'),
        'full_name': session.get('full_name'),
        'role_name': session.get('role_name')
    }

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(get_role_landing_url(session.get('role_name')))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')  # Do not strip passwords

        if not username or not password:
            flash('Please enter both username and password.', 'danger')
            return render_template('auth/login.html'), 400

        now = time.monotonic()
        rate_key = (get_client_ip(), username.lower())
        if _is_login_rate_limited(rate_key, now):
            log_action('LOGIN_FAILED', 'Authentication', f"Rate limit exceeded for username '{username}'.")
            flash('Too many failed login attempts. Please try again in 5 minutes.', 'danger')
            return render_template('auth/login.html'), 429

        db = get_db()
        user = db.execute(
            """SELECT u.id, u.username, u.password_hash, u.full_name, u.is_active, u.must_change_password, r.role_name
               FROM users u
               JOIN roles r ON u.role_id = r.id
               WHERE u.username = ?""",
            (username,)
        ).fetchone()

        if user is None or not check_password_hash(user['password_hash'], password):
            _record_login_failure(rate_key, now)
            log_action('LOGIN_FAILED', 'Authentication', f"Invalid credentials for username '{username}'.")
            flash('Invalid username or password.', 'danger')
            return render_template('auth/login.html'), 401

        if not user['is_active']:
            log_action('LOGIN_FAILED', 'Authentication', f"Deactivated account login attempt for '{username}'.")
            flash('Your account has been deactivated. Contact System Administrator.', 'danger')
            return render_template('auth/login.html'), 403

        _clear_login_failures(rate_key)

        # Session regeneration
        session.clear()
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['full_name'] = user['full_name']
        session['role_name'] = user['role_name']
        session['must_change_password'] = int(user['must_change_password'] or 0)
        session.permanent = True

        log_action('LOGIN', 'Authentication', f"User {user['username']} authenticated as {user['role_name']}.")
        flash(f"Welcome, {user['full_name']}!", 'success')

        # Validated next redirect target with role-based fallbacks
        next_candidate = request.args.get('next') or request.form.get('next')
        if next_candidate and is_safe_redirect_url(next_candidate):
            return redirect(next_candidate)

        # Default role landing page
        return redirect(get_role_landing_url(user['role_name']))

    return render_template('auth/login.html')

@auth_bp.route('/logout', methods=['POST'])
def logout():
    if 'user_id' in session:
        log_action('LOGOUT', 'Authentication', f"User {session.get('username')} logged out.")
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('auth.login'))

DEFAULT_PASSWORDS = {
    'admin123', 'developer123', 'generalmanager123', 'receptionist123',
    'cashier123', 'labtech123', 'xray123', 'optical123', 'vitals123',
    'ecg123', 'audiometry123', 'dental123', 'physician123', 'psychology123',
    'records123'
}

@auth_bp.route('/change-password', methods=['GET', 'POST'])
def change_password():
    if 'user_id' not in session:
        flash('Please log in to change your password.', 'warning')
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    db = get_db()
    user = db.execute('SELECT id, username, password_hash, full_name, must_change_password FROM users WHERE id = ?', (user_id,)).fetchone()
    if not user:
        session.clear()
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        current_password = request.form.get('current_password', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not current_password or not new_password or not confirm_password:
            flash('All password fields are required.', 'danger')
            return render_template('auth/change_password.html', user=user), 400

        if not check_password_hash(user['password_hash'], current_password):
            flash('Incorrect current password.', 'danger')
            return render_template('auth/change_password.html', user=user), 400

        if len(new_password) < 8:
            flash('New password must be at least 8 characters long.', 'danger')
            return render_template('auth/change_password.html', user=user), 400

        if new_password == current_password:
            flash('New password cannot be the same as your old password.', 'danger')
            return render_template('auth/change_password.html', user=user), 400

        if new_password in DEFAULT_PASSWORDS or new_password.lower() in DEFAULT_PASSWORDS:
            flash('New password cannot be any of the default system passwords.', 'danger')
            return render_template('auth/change_password.html', user=user), 400

        if new_password != confirm_password:
            flash('New password and confirm password do not match.', 'danger')
            return render_template('auth/change_password.html', user=user), 400

        # Update password and clear must_change_password
        db.execute(
            'UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?',
            (generate_password_hash(new_password), user_id)
        )
        db.commit()
        session['must_change_password'] = 0

        log_action('CHANGE_PASSWORD', 'Authentication', f"User {user['username']} successfully updated password.")
        flash('Password successfully updated! You can now continue.', 'success')

        role_name = session.get('role_name')
        return redirect(get_role_landing_url(role_name))

    return render_template('auth/change_password.html', user=user)
