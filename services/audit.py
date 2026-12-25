from flask import current_app, request, session
from database.db import get_db


def get_client_ip():
    """Extracts client IP safely, trusting X-Forwarded-For only when TRUST_PROXY is enabled."""
    if current_app and current_app.config.get('TRUST_PROXY'):
        forwarded_for = request.headers.get('X-Forwarded-For')
        if forwarded_for:
            # Take the first IP before any proxies
            return forwarded_for.split(',')[0].strip()
    return request.remote_addr or '127.0.0.1'


def log_action(action_type, target_module, details, *, commit=True):
    """Writes an audit log entry without prematurely committing an outer transaction."""
    try:
        user_id = session.get('user_id')
        ip_address = get_client_ip()
        db = get_db()
        in_outer_tx = bool(getattr(db.raw_conn, 'in_transaction', False))
        db.execute(
            """INSERT INTO audit_logs (user_id, action_type, target_module, details, ip_address)
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, str(action_type), str(target_module), str(details), ip_address)
        )
        if commit and not in_outer_tx:
            db.commit()
    except Exception as exc:
        # Never crash main clinical transactions if audit logging encounters a transient issue
        current_app.logger.error(f"Audit log failure ({action_type} / {target_module}): {exc}")
