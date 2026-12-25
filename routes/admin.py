import math
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_db
from routes.auth import login_required, roles_required, get_current_user, DEFAULT_PASSWORDS
from services.audit import log_action
from werkzeug.security import generate_password_hash

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# Role-to-Station Mapping para sa Reference Ranges
ROLE_STATION_MAP = {
    'Lab Tech': 'LAB',
    'Physician': 'LAB',
    'Vital Signs Staff': 'VITALS',
    'Optical Staff': 'OPTICAL',
    'Audiometry Staff': 'AUDIO'
}

@admin_bp.route('/')
@login_required
@roles_required('Administrator')
def index():
    db = get_db()
    active_tab = request.args.get('tab', 'users')

    users = db.execute(
        """SELECT u.id, u.username, u.full_name, u.is_active, u.created_at, r.role_name
           FROM users u
           JOIN roles r ON u.role_id = r.id
           ORDER BY u.id ASC"""
    ).fetchall()
    roles = db.execute("SELECT id, role_name FROM roles ORDER BY role_name ASC").fetchall()
    agencies = db.execute("SELECT * FROM agencies ORDER BY agency_name ASC").fetchall()
    packages = db.execute("SELECT * FROM medical_packages ORDER BY id ASC").fetchall()

    return render_template(
        'admin/index.html',
        users=users,
        roles=roles,
        agencies=agencies,
        packages=packages,
        active_tab=active_tab
    )

# User Management (Redirects back to unified Admin Control)
@admin_bp.route('/users', methods=['GET', 'POST'])
@login_required
@roles_required('Administrator')
def manage_users():
    if request.method == 'GET':
        return redirect(url_for('admin.index', tab='users'))

    db = get_db()
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    full_name = request.form.get('full_name', '').strip()
    role_id = request.form.get('role_id')

    if not username or not password or not full_name or not role_id:
        flash('All user creation fields are required.', 'danger')
    elif len(password) < 8:
        flash('Password must be at least 8 characters long.', 'danger')
    elif password in DEFAULT_PASSWORDS or password.lower() in DEFAULT_PASSWORDS:
        flash('Password cannot be any of the default system passwords.', 'danger')
    else:
        try:
            role_id_int = int(role_id)
            valid_role = db.execute("SELECT id FROM roles WHERE id = ?", (role_id_int,)).fetchone()
            if not valid_role:
                flash('Selected role does not exist.', 'danger')
                return redirect(url_for('admin.index', tab='users'))

            db.execute(
                """INSERT INTO users (username, password_hash, full_name, role_id, is_active, must_change_password)
                   VALUES (?, ?, ?, ?, 1, 1)""",
                (username, generate_password_hash(password), full_name, role_id_int)
            )
            db.commit()
            log_action('CREATE_USER', 'Admin Control', f"Created staff user account '{username}'.")
            flash(f"User account '{username}' successfully created.", 'success')
        except ValueError:
            flash('Invalid role selection.', 'danger')
        except Exception:
            flash("Error creating user: Username may already exist.", 'danger')

    return redirect(url_for('admin.index', tab='users'))

@admin_bp.route('/users/<int:user_id>/reset-password', methods=['POST'])
@login_required
@roles_required('Administrator')
def reset_user_password(user_id):
    new_password = request.form.get('new_password', '')
    if not new_password or len(new_password) < 8:
        flash('Password reset requires at least 8 characters.', 'danger')
        return redirect(url_for('admin.index', tab='users'))
    if new_password in DEFAULT_PASSWORDS or new_password.lower() in DEFAULT_PASSWORDS:
        flash('New password cannot be any of the default system passwords.', 'danger')
        return redirect(url_for('admin.index', tab='users'))

    db = get_db()
    user = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        flash('User record not found.', 'danger')
        return redirect(url_for('admin.index', tab='users'))

    db.execute(
        "UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ?",
        (generate_password_hash(new_password), user_id)
    )
    db.commit()
    log_action('RESET_PASSWORD', 'Admin Control', f"Reset password for staff user '{user['username']}' with forced change.")
    flash(f"Password for '{user['username']}' was reset. User must change it upon next login.", 'success')
    return redirect(url_for('admin.index', tab='users'))

@admin_bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@roles_required('Administrator')
def toggle_user_status(user_id):
    if session.get('user_id') == user_id:
        flash("Action denied: You cannot deactivate your own currently logged-in account.", "danger")
        return redirect(url_for('admin.index', tab='users'))
    db = get_db()
    user = db.execute("SELECT username, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if user:
        new_status = 0 if user['is_active'] else 1
        db.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_status, user_id))
        db.commit()
        log_action('UPDATE_USER_STATUS', 'Admin Control', f"Updated account status for '{user['username']}' to {new_status}.")
        flash(f"Status for '{user['username']}' updated successfully.", 'info')
    return redirect(url_for('admin.index', tab='users'))

@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
@roles_required('Administrator')
def delete_user(user_id):
    current_uid = session.get('user_id')
    if current_uid == user_id:
        flash("Action denied: You cannot delete your own currently logged-in account.", "danger")
        return redirect(url_for('admin.index', tab='users'))

    db = get_db()
    user = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        flash("User record not found.", "danger")
        return redirect(url_for('admin.index', tab='users'))

    # Check if user has associated transactions
    has_audit = db.execute("SELECT 1 FROM audit_logs WHERE user_id = ? LIMIT 1", (user_id,)).fetchone()
    has_results = db.execute("SELECT 1 FROM station_results WHERE recorded_by = ? LIMIT 1", (user_id,)).fetchone()
    has_reviews = db.execute("SELECT 1 FROM physician_reviews WHERE physician_id = ? LIMIT 1", (user_id,)).fetchone()
    has_releases = db.execute("SELECT 1 FROM release_records WHERE released_by = ? LIMIT 1", (user_id,)).fetchone()
    has_clearances = db.execute("SELECT 1 FROM clearance_logs WHERE validated_by = ? LIMIT 1", (user_id,)).fetchone()
    has_billing = db.execute(
        "SELECT 1 FROM billing_payments WHERE processed_by = ? OR cashier_id = ? LIMIT 1",
        (user_id, user_id)
    ).fetchone()

    if has_audit or has_results or has_reviews or has_releases or has_clearances or has_billing:
        # Soft delete / deactivate to protect relational integrity and audit compliance
        db.execute("UPDATE users SET is_active = 0 WHERE id = ?", (user_id,))
        db.commit()
        log_action('DEACTIVATE_USER', 'Admin Control', f"Deactivated user '{user['username']}' due to existing historical clinical/audit records.")
        flash(f"User '{user['username']}' has historical activity logs and was safely deactivated instead of deleted to protect audit trails.", "warning")
    else:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()
        log_action('DELETE_USER', 'Admin Control', f"Permanently deleted staff user '{user['username']}'.")
        flash(f"User '{user['username']}' has been permanently deleted.", "success")

    return redirect(url_for('admin.index', tab='users'))

# Agency Directory (Redirects back to unified Admin Control)
@admin_bp.route('/agencies', methods=['GET', 'POST'])
@login_required
@roles_required('Administrator')
def manage_agencies():
    if request.method == 'GET':
        return redirect(url_for('admin.index', tab='agencies'))

    db = get_db()
    agency_name = request.form.get('agency_name', '').strip()
    contact_person = request.form.get('contact_person', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()

    if not agency_name:
        flash('Agency name is required.', 'danger')
        return redirect(url_for('admin.index', tab='agencies'))

    try:
        db.execute(
            """INSERT INTO agencies (agency_name, contact_person, email, phone)
               VALUES (?, ?, ?, ?)""",
            (agency_name, contact_person, email, phone)
        )
        db.commit()
        log_action('CREATE_AGENCY', 'Admin Control', f"Registered agency '{agency_name}'.")
        flash(f"Agency '{agency_name}' registered successfully.", 'success')
    except Exception:
        flash('Error: Agency name already exists.', 'danger')

    return redirect(url_for('admin.index', tab='agencies'))

@admin_bp.route('/agencies/<int:agency_id>/delete', methods=['POST'])
@login_required
@roles_required('Administrator')
def delete_agency(agency_id):
    db = get_db()
    agency = db.execute("SELECT agency_name FROM agencies WHERE id = ?", (agency_id,)).fetchone()
    if not agency:
        flash("Agency record not found.", "danger")
        return redirect(url_for('admin.index', tab='agencies'))

    # Check if agency has registered patients
    has_patients = db.execute("SELECT 1 FROM patients WHERE agency_id = ? LIMIT 1", (agency_id,)).fetchone()
    if has_patients:
        # Soft delete / set inactive
        db.execute("UPDATE agencies SET is_active = 0 WHERE id = ?", (agency_id,))
        db.commit()
        log_action('DEACTIVATE_AGENCY', 'Admin Control', f"Deactivated agency '{agency['agency_name']}' due to associated patient records.")
        flash(f"Agency '{agency['agency_name']}' has registered patients and was deactivated instead of deleted to protect patient history.", "warning")
    else:
        db.execute("DELETE FROM agencies WHERE id = ?", (agency_id,))
        db.commit()
        log_action('DELETE_AGENCY', 'Admin Control', f"Permanently deleted agency '{agency['agency_name']}'.")
        flash(f"Agency '{agency['agency_name']}' has been permanently deleted.", "success")

    return redirect(url_for('admin.index', tab='agencies'))

# Package Configuration (Redirects back to unified Admin Control)
@admin_bp.route('/packages', methods=['GET', 'POST'])
@login_required
@roles_required('Administrator')
def manage_packages():
    if request.method == 'GET':
        return redirect(url_for('admin.index', tab='packages'))

    db = get_db()
    package_name = request.form.get('package_name', '').strip()
    description = request.form.get('description', '').strip()
    price = request.form.get('price', 0.0)

    if not package_name:
        flash('Package name is required.', 'danger')
        return redirect(url_for('admin.index', tab='packages'))

    try:
        parsed_price = float(price) if price else 0.0
        if not math.isfinite(parsed_price) or parsed_price < 0:
            raise ValueError("Invalid price")
    except (ValueError, TypeError):
        flash("Invalid price value entered. Please enter a valid non-negative number.", "danger")
        return redirect(url_for('admin.index', tab='packages'))

    with db:
        cursor = db.execute(
            "INSERT INTO medical_packages (package_name, description, price) VALUES (?, ?, ?)",
            (package_name, description, parsed_price)
        )
        new_pkg_id = cursor.lastrowid
        stations = db.execute("SELECT id FROM stations WHERE station_code != 'RECEPTION'").fetchall()
        for st in stations:
            db.execute(
                "INSERT OR IGNORE INTO package_stations (package_id, station_id, is_required) VALUES (?, ?, 1)",
                (new_pkg_id, st['id'])
            )
    log_action('CREATE_PACKAGE', 'Admin Control', f"Created package '{package_name}'.")
    flash(f"Medical package '{package_name}' added successfully.", 'success')

    return redirect(url_for('admin.index', tab='packages'))

@admin_bp.route('/packages/<int:package_id>/delete', methods=['POST'])
@login_required
@roles_required('Administrator')
def delete_package(package_id):
    db = get_db()
    pkg = db.execute("SELECT package_name FROM medical_packages WHERE id = ?", (package_id,)).fetchone()
    if not pkg:
        flash("Medical package not found.", "danger")
        return redirect(url_for('admin.index', tab='packages'))

    # Check if package is used in encounters
    has_encounters = db.execute("SELECT 1 FROM peme_encounters WHERE package_id = ? LIMIT 1", (package_id,)).fetchone()
    if has_encounters:
        # Soft delete / set inactive
        db.execute("UPDATE medical_packages SET is_active = 0 WHERE id = ?", (package_id,))
        db.commit()
        log_action('DEACTIVATE_PACKAGE', 'Admin Control', f"Deactivated package '{pkg['package_name']}' due to linked patient encounters.")
        flash(f"Package '{pkg['package_name']}' is linked to patient encounter records and was archived instead of deleted.", "warning")
    else:
        db.execute("DELETE FROM package_stations WHERE package_id = ?", (package_id,))
        db.execute("DELETE FROM medical_packages WHERE id = ?", (package_id,))
        db.commit()
        log_action('DELETE_PACKAGE', 'Admin Control', f"Permanently deleted package '{pkg['package_name']}'.")
        flash(f"Package '{pkg['package_name']}' has been permanently deleted.", "success")

    return redirect(url_for('admin.index', tab='packages'))

# Role-Filtered Reference Range Configurations para sa mga Staff
@admin_bp.route('/reference-ranges', methods=['GET', 'POST'])
@login_required
@roles_required('Lab Tech', 'Physician', 'Vital Signs Staff', 'Optical Staff', 'Audiometry Staff', 'Administrator')
def reference_ranges():
    db = get_db()
    user = get_current_user()
    # Safely obtain role_name from session or user object (handles dict, sqlite3.Row, or object)
    role_name = session.get('role_name')
    if not role_name and user:
        if isinstance(user, dict):
            role_name = user.get('role_name')
        elif hasattr(user, 'role_name'):
            role_name = user.role_name
        elif hasattr(user, '__getitem__'):
            try:
                role_name = user['role_name']
            except (KeyError, IndexError, TypeError):
                role_name = None

    assigned_station = ROLE_STATION_MAP.get(role_name) if role_name else None  # None kung Administrator

    if request.method == 'POST':
        station_code = (assigned_station if assigned_station else request.form.get('station_code', '')).strip().upper()
        parameter_name = request.form.get('parameter_name', '').strip()
        gender = request.form.get('gender', 'All').strip()
        min_val_str = request.form.get('min_value', '').strip()
        max_val_str = request.form.get('max_value', '').strip()
        unit = request.form.get('unit', '').strip()

        if not station_code or not parameter_name:
            flash("Station code and parameter name are required.", "danger")
            return redirect(url_for('admin.reference_ranges'))

        if gender not in ('Male', 'Female', 'All'):
            flash("Invalid gender selection. Must be Male, Female, or All.", "danger")
            return redirect(url_for('admin.reference_ranges'))

        parsed_min = None
        parsed_max = None
        try:
            if min_val_str:
                parsed_min = float(min_val_str)
                if not math.isfinite(parsed_min):
                    raise ValueError("Non-finite min")
            if max_val_str:
                parsed_max = float(max_val_str)
                if not math.isfinite(parsed_max):
                    raise ValueError("Non-finite max")
        except (ValueError, TypeError):
            flash("Invalid reference range values entered. Please enter valid numeric bounds.", "danger")
            return redirect(url_for('admin.reference_ranges'))

        if parsed_min is not None and parsed_max is not None and parsed_min > parsed_max:
            flash("Minimum value cannot be greater than maximum value.", "danger")
            return redirect(url_for('admin.reference_ranges'))

        db.execute(
            """INSERT INTO reference_ranges (station_code, parameter_name, gender, min_value, max_value, unit)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (station_code, parameter_name, gender, parsed_min, parsed_max, unit)
        )
        db.commit()
        log_action('ADD_REF_RANGE', station_code, f"Added range for '{parameter_name}' [{gender}].")
        flash(f"Reference range for '{parameter_name}' saved.", 'success')
        return redirect(url_for('admin.reference_ranges'))

    if assigned_station:
        ref_ranges = db.execute(
            "SELECT * FROM reference_ranges WHERE station_code = ? ORDER BY parameter_name ASC",
            (assigned_station,)
        ).fetchall()
    else:
        ref_ranges = db.execute("SELECT * FROM reference_ranges ORDER BY station_code, parameter_name ASC").fetchall()

    return render_template(
        'admin/reference_ranges.html',
        ref_ranges=ref_ranges,
        assigned_station=assigned_station
    )

# Delete Reference Range
@admin_bp.route('/reference-ranges/<int:range_id>/delete', methods=['POST'])
@login_required
@roles_required('Administrator', 'Lab Tech', 'Physician', 'Vital Signs Staff', 'Optical Staff', 'Audiometry Staff')
def delete_reference_range(range_id):
    db = get_db()
    row = db.execute("SELECT id, station_code, parameter_name FROM reference_ranges WHERE id = ?", (range_id,)).fetchone()
    if not row:
        flash("Reference range not found.", "danger")
        return redirect(url_for('admin.reference_ranges'))

    user = get_current_user()
    role_name = session.get('role_name')
    if not role_name and user:
        if isinstance(user, dict):
            role_name = user.get('role_name')
        elif hasattr(user, 'role_name'):
            role_name = user.role_name
        elif hasattr(user, '__getitem__'):
            try:
                role_name = user['role_name']
            except (KeyError, IndexError, TypeError):
                role_name = None

    assigned_station = ROLE_STATION_MAP.get(role_name) if role_name else None
    if assigned_station and row['station_code'] != assigned_station:
        flash("You are not authorized to delete reference ranges for other stations.", "danger")
        return redirect(url_for('admin.reference_ranges'))

    db.execute("DELETE FROM reference_ranges WHERE id = ?", (range_id,))
    db.commit()
    log_action('DELETE_REF_RANGE', row['station_code'], f"Deleted reference range for '{row['parameter_name']}' (ID: {range_id}).")
    flash(f"Reference range for '{row['parameter_name']}' was successfully deleted.", "success")
    return redirect(url_for('admin.reference_ranges'))

# System Logs
@admin_bp.route('/audit-logs')
@login_required
@roles_required('Administrator')
def audit_logs():
    db = get_db()
    logs = db.execute(
        """SELECT a.id, a.action_type, a.target_module, a.details, a.ip_address, a.timestamp, u.username
           FROM audit_logs a
           LEFT JOIN users u ON a.user_id = u.id
           ORDER BY a.timestamp DESC LIMIT 200"""
    ).fetchall()
    return render_template('admin/audit_logs.html', logs=logs)