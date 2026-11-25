import os
from datetime import timedelta

class Config:
    # Environment Detection
    ENV = os.environ.get('FLASK_ENV', 'development')
    DEBUG = os.environ.get('FLASK_DEBUG', '1' if ENV == 'development' else '0') in ('1', 'true', 'True')
    
    # Secret Key Management (Loaded from environment with safe development fallback)
    SECRET_KEY = os.environ.get('SECRET_KEY')
    if not SECRET_KEY:
        if ENV == 'production':
            raise RuntimeError("CRITICAL CONFIGURATION ERROR: SECRET_KEY environment variable must be set in production mode.")
        SECRET_KEY = 'dev-clinic-secret-key-change-in-production-2026'

    # Application-layer field encryption key (Fernet base64 key) and proxy trust
    DATA_ENCRYPTION_KEY = os.environ.get('DATA_ENCRYPTION_KEY')
    TRUST_PROXY = os.environ.get('TRUST_PROXY', '0') in ('1', 'true', 'True')

    # Database Path
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATABASE = os.environ.get('DATABASE_PATH') or os.path.join(BASE_DIR, 'instance', 'clinic.db')
    
    # SQLite Performance & Locking Options
    SQLITE_TIMEOUT = float(os.environ.get('SQLITE_TIMEOUT', '30.0'))

    # Hardened Cookie & Session Security
    SESSION_COOKIE_HTTPONLY = True
    # Secure=True in production or when not in debug mode over HTTPS
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', '0') in ('1', 'true', 'True') or (ENV == 'production' and not DEBUG)
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = timedelta(hours=int(os.environ.get('SESSION_LIFETIME_HOURS', '8')))
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max payload

    # CSRF Protection Configuration
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600 * 8  # 8 hours matching session lifetime
