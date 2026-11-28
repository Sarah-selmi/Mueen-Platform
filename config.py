import os
import warnings
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _normalize_sqlite_uri(uri: str | None) -> str | None:
    """Ensure sqlite URIs use absolute paths so SqlAlchemy can open them."""
    if not uri:
        return uri
    prefix = 'sqlite:///'
    if uri.startswith(prefix):
        db_path = uri[len(prefix):]
        if db_path and not os.path.isabs(db_path):
            full_path = os.path.abspath(os.path.join(BASE_DIR, db_path))
            return prefix + full_path.replace('\\', '/')
    return uri


class Config:
    """Base configuration class"""
    _raw_secret_key = os.environ.get('SECRET_KEY')
    if not _raw_secret_key:
        warnings.warn('SECRET_KEY is not set. Falling back to an insecure default.', RuntimeWarning)
        SECRET_KEY = 'fallback-secret-key'
    else:
        SECRET_KEY = _raw_secret_key

    _raw_jwt_secret = os.environ.get('JWT_SECRET_KEY')
    if not _raw_jwt_secret:
        warnings.warn('JWT_SECRET_KEY is not set. Falling back to an insecure default.', RuntimeWarning)
        JWT_SECRET_KEY = 'fallback-jwt-secret'
    else:
        JWT_SECRET_KEY = _raw_jwt_secret
    SQLALCHEMY_DATABASE_URI = _normalize_sqlite_uri(os.environ.get('DATABASE_URL')) or _normalize_sqlite_uri('sqlite:///mueen.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_ACCESS_TOKEN_EXPIRES = 86400  # 24 hours
    ASSET_VERSION = os.environ.get('STATIC_ASSET_VERSION', '20251018')

    # Mail configuration
    MAIL_SERVER = os.environ.get('MAIL_SERVER')
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'True').lower() == 'true'
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_SUPPRESS_SEND = os.environ.get('MAIL_SUPPRESS_SEND', 'False').lower() == 'true'
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER') or MAIL_USERNAME

    # Authentication overrides for development
    DISABLE_JWT_AUTH = os.environ.get('DISABLE_JWT_AUTH', 'False').lower() == 'true'
    _fallback_user_id = os.environ.get('JWT_FALLBACK_USER_ID')
    if _fallback_user_id is not None:
        try:
            JWT_FALLBACK_USER_ID = int(_fallback_user_id)
        except ValueError:
            JWT_FALLBACK_USER_ID = None
    else:
        JWT_FALLBACK_USER_ID = None
    JWT_FALLBACK_ROLE = os.environ.get('JWT_FALLBACK_ROLE', 'user')
    del _fallback_user_id

    # AI configuration
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

    # Assessment attempt limits (monthly/yearly)
    _default_monthly_limit = int(os.environ.get('ASSESSMENT_DEFAULT_MONTHLY_LIMIT', 4))
    _default_yearly_limit = int(os.environ.get('ASSESSMENT_DEFAULT_YEARLY_LIMIT', 12))

    ASSESSMENT_LIMITS = {
        'defaults': {
            'monthly': _default_monthly_limit,
            'yearly': _default_yearly_limit
        },
        'learning_style': {
            'monthly': int(os.environ.get('ASSESSMENT_LEARNING_MONTHLY_LIMIT', _default_monthly_limit)),
            'yearly': int(os.environ.get('ASSESSMENT_LEARNING_YEARLY_LIMIT', _default_yearly_limit))
        },
        'personality': {
            'monthly': int(os.environ.get('ASSESSMENT_PERSONALITY_MONTHLY_LIMIT', _default_monthly_limit)),
            'yearly': int(os.environ.get('ASSESSMENT_PERSONALITY_YEARLY_LIMIT', _default_yearly_limit))
        },
        'skills': {
            'monthly': int(os.environ.get('ASSESSMENT_SKILLS_MONTHLY_LIMIT', _default_monthly_limit)),
            'yearly': int(os.environ.get('ASSESSMENT_SKILLS_YEARLY_LIMIT', _default_yearly_limit))
        },
        'interests': {
            'monthly': int(os.environ.get('ASSESSMENT_INTERESTS_MONTHLY_LIMIT', _default_monthly_limit)),
            'yearly': int(os.environ.get('ASSESSMENT_INTERESTS_YEARLY_LIMIT', _default_yearly_limit))
        }
    }

class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    FLASK_ENV = 'development'
    DISABLE_JWT_AUTH = True

class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    FLASK_ENV = 'production'
    # Add production-specific settings here

class TestingConfig(Config):
    """Testing configuration"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False

# Configuration dictionary
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
