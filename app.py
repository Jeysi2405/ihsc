import os
from flask import Flask, render_template, session, request, redirect, url_for, flash
from flask_wtf.csrf import CSRFProtect, CSRFError
from config import Config
from database.db import close_db, init_db, get_db
from routes.auth import auth_bp, login_required, get_role_landing_url
from routes.admin import admin_bp
from routes.portal import portal_bp
from routes.station import station_bp
from routes.physician import physician_bp
from routes.records import records_bp
from routes.reports import reports_bp
from routes.billing import billing_bp
from routes.stream import stream_bp
from services.dashboard import get_dashboard_metrics

csrf = CSRFProtect()

def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    # Initialize CSRF Protection globally
    csrf.init_app(app)

    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    app.teardown_appcontext(close_db)

    # Initialize tables & seed reference data
    init_db(app)

    # Register Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(portal_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(station_bp)
    app.register_blueprint(physician_bp)
    app.register_blueprint(records_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(stream_bp)

    @app.before_request
    def check_password_change_requirement():
        endpoint = request.endpoint or ''
        path = request.path
        if endpoint == 'static' or path.startswith('/static'):
            return None

        if 'user_id' in session:
            db = get_db()
            row = db.execute(
                """SELECT u.is_active, u.must_change_password, r.role_name
                   FROM users u
                   JOIN roles r ON u.role_id = r.id
                   WHERE u.id = ?""",
                (session['user_id'],)
            ).fetchone()

            if row is None or not row['is_active']:
                session.clear()
                if (request.is_json or
                        request.headers.get('X-Requested-With') == 'XMLHttpRequest' or
                        request.accept_mimetypes.best == 'application/json' or
                        path.startswith('/stream/')):
                    return {
                        "error": "Account deactivated or unavailable",
                        "redirect": url_for('auth.login'),
                        "status": 401
                    }, 401
                flash('Your account has been deactivated. Contact System Administrator.', 'danger')
                return redirect(url_for('auth.login'))

            must_change = int(row['must_change_password'] or 0)
            session['must_change_password'] = must_change
            session['role_name'] = row['role_name']

            if must_change:
                if not (path == '/auth/change-password' or
                        path == '/auth/logout' or
                        endpoint in ['auth.change_password', 'auth.logout']):
                    if (request.is_json or
                            request.headers.get('X-Requested-With') == 'XMLHttpRequest' or
                            request.accept_mimetypes.best == 'application/json' or
                            path.startswith('/stream/')):
                        return {
                            "error": "Password change required",
                            "redirect": url_for('auth.change_password'),
                            "status": 403
                        }, 403
                    return redirect(url_for('auth.change_password'))

    @app.context_processor
    def inject_user():
        from routes.auth import get_role_landing_url
        return dict(
            current_user={
                'user_id': session.get('user_id'),
                'username': session.get('username'),
                'full_name': session.get('full_name'),
                'role_name': session.get('role_name')
            } if 'user_id' in session else None,
            get_role_landing_url=get_role_landing_url
        )

    @app.route('/')
    @login_required
    def dashboard():
        role_name = session.get('role_name')
        if role_name not in ('Administrator', 'General Manager'):
            return redirect(get_role_landing_url(role_name))

        db = get_db()
        stats, kpi_data = get_dashboard_metrics(db)

        active_view = request.args.get('view', 'patient_today')
        if active_view not in kpi_data:
            active_view = 'patient_today'

        return render_template(
            'dashboard.html',
            stats=stats,
            kpi_data=kpi_data,
            active_view=active_view
        )

    @app.route('/health')
    def health_check():
        """Production liveness and readiness probe checking connectivity."""
        try:
            db = get_db()
            db.execute("SELECT 1").fetchone()
            return {"status": "healthy", "service": "ihsc-clinic-system"}, 200
        except Exception as ex:
            app.logger.error(f"Health check failed: {ex}")
            return {"status": "unhealthy", "service": "ihsc-clinic-system"}, 500

    def _wants_json_response():
        return (
            request.is_json or
            request.headers.get('X-Requested-With') == 'XMLHttpRequest' or
            request.accept_mimetypes.best == 'application/json'
        )

    @app.errorhandler(CSRFError)
    def handle_csrf_error(e):
        reason = getattr(e, 'description', 'Invalid or expired CSRF token.')
        if _wants_json_response():
            return {
                "error": "CSRF validation failed",
                "message": reason,
                "status": 400
            }, 400
        return render_template('errors/csrf_error.html', reason=reason), 400

    @app.errorhandler(403)
    def forbidden(e):
        if _wants_json_response():
            return {"error": "Forbidden", "status": 403}, 403
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def page_not_found(e):
        if _wants_json_response():
            return {"error": "Not found", "status": 404}, 404
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        app.logger.error(f"Internal 500 exception occurred at {request.path}: {e}")
        if _wants_json_response():
            return {"error": "Internal server error", "status": 500}, 500
        return render_template('errors/500.html'), 500

    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='127.0.0.1', port=5000, debug=app.config['DEBUG'])
