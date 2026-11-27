import os
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / '.env')
except ImportError:
    pass

SECRET_KEY = os.environ.get('SECRET_KEY', 'insecure-local-development-key')
DEBUG = os.environ.get('DEBUG', 'false').lower() == 'true'
ALLOWED_HOSTS = [host.strip() for host in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if host.strip()]
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()]

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'app.apps.QuestPlatformConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
]

ROOT_URLCONF = 'questplatform.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'app' / 'templates'],
        'APP_DIRS': False,
        'OPTIONS': {
            'loaders': [
                'django.template.loaders.filesystem.Loader',
                'django.template.loaders.app_directories.Loader',
            ],
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'app.context_processors.platform_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'questplatform.wsgi.application'

_database_url = os.environ.get('DATABASE_URL', '')
if _database_url.startswith(('postgres://', 'postgresql://', 'postgresql+psycopg://')):
    _parsed_database_url = urlparse(_database_url.replace('postgresql+psycopg://', 'postgresql://', 1))
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': unquote(_parsed_database_url.path.lstrip('/')),
            'USER': unquote(_parsed_database_url.username or ''),
            'PASSWORD': unquote(_parsed_database_url.password or ''),
            'HOST': _parsed_database_url.hostname or '',
            'PORT': _parsed_database_url.port or '',
            'OPTIONS': {'sslmode': 'require'} if _parsed_database_url.query and 'sslmode=require' in _parsed_database_url.query else {},
        }
    }
else:
    _database_name = _database_url.removeprefix('sqlite:///') if _database_url.startswith('sqlite:///') else ''
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': _database_name or BASE_DIR / 'instance' / 'quest_platform.db',
            'OPTIONS': {'timeout': 20},
        }
    }

AUTH_USER_MODEL = 'app.User'
AUTHENTICATION_BACKENDS = ['app.auth_backend.UserBackend']
LOGIN_URL = '/login'
LOGIN_REDIRECT_URL = '/dashboard'
LOGOUT_REDIRECT_URL = '/login'

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'app' / 'static']
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_ACCESS_CODE_PRICE = float(os.environ.get('DEFAULT_ACCESS_CODE_PRICE', '5000'))
DEFAULT_CURRENCY_SYMBOL = os.environ.get('DEFAULT_CURRENCY_SYMBOL', '₦')
DEFAULT_SITE_NAME = os.environ.get('DEFAULT_SITE_NAME', 'QuestPlatform')
MAX_UPLOAD_SIZE = 10 * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
