import os
import yaml
from .utils import skip_unreadable_post, find_module
import terrafab.djangopatch  # noqa

# Path to here is something like
# .../<repo>/<project_name>/settings.py
PROJECT_DIR = os.path.abspath(os.path.dirname(__file__))
BASE_DIR = os.path.dirname(PROJECT_DIR)
PARENT_DIR = os.path.dirname(BASE_DIR)

# The mySociety deployment system works by having a conf directory at the root
# of the repo, containing a general.yml file of options. Use that file if
# present. Obviously you can just edit any part of this file, it is a normal
# Django settings.py file.
try:
    with open(os.path.join(BASE_DIR, 'conf', 'general.yml'), 'r') as fp:
        config = yaml.load(fp, Loader=yaml.SafeLoader)
except:
    config = {}


def config_value(name, default=None):
    return os.environ.get(name, config.get(name, default))


def config_bool(name, default=False):
    value = config_value(name, default)
    if isinstance(value, str):
        return value.lower() in ('1', 'true', 'yes', 'on')
    return bool(value)

def config_list(name, default=None):
    value = config.get(name, default or [])
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [item.strip() for item in str(value).split(',') if item.strip()]


def build_socialaccount_providers():
    providers = {}
    google_client_id = config_value('GOOGLE_CLIENT_ID', '')
    google_client_secret = config_value('GOOGLE_CLIENT_SECRET', '')
    if google_client_id and google_client_secret:
        providers['google'] = {
            'APP': {
                'client_id': google_client_id,
                'secret': google_client_secret,
                'key': '',
            },
            'SCOPE': ['profile', 'email'],
            'AUTH_PARAMS': {'access_type': 'online'},
        }
    github_client_id = config_value('GITHUB_CLIENT_ID', '')
    github_client_secret = config_value('GITHUB_CLIENT_SECRET', '')
    if github_client_id and github_client_secret:
        providers['github'] = {
            'APP': {
                'client_id': github_client_id,
                'secret': github_client_secret,
                'key': '',
            },
            'SCOPE': ['user:email'],
        }
    return providers


def build_socialaccount_apps():
    apps = []
    if config_value('GITHUB_CLIENT_ID', '') and config_value('GITHUB_CLIENT_SECRET', ''):
        apps.append('allauth.socialaccount.providers.github')
    if config_value('GOOGLE_CLIENT_ID', '') and config_value('GOOGLE_CLIENT_SECRET', ''):
        apps.append('allauth.socialaccount.providers.google')
    return apps

# An EPSG code for what the areas are stored as, e.g. 27700 is OSGB, 4326 for
# WGS84. Optional, defaults to 4326.
MAPIT_AREA_SRID = int(config_value('AREA_SRID', 4326))

# Set this to the maximum distance (in AREA_SRID units) allowed for the within
# parameter to the point call. Optional, defaults to 0 (off).
MAPIT_WITHIN_MAXIMUM = float(config_value('WITHIN_MAXIMUM', 0))
if MAPIT_WITHIN_MAXIMUM.is_integer():
    MAPIT_WITHIN_MAXIMUM = int(MAPIT_WITHIN_MAXIMUM)

# Country is currently one of GB, NO, IT, KE, SA, or ZA.
# Optional; country specific things won't happen if not set.
MAPIT_COUNTRY = config_value('COUNTRY', 'GB')

# A dictionary of IP addresses, User Agents, or functions that should be
# excluded from rate limiting. Optional.
MAPIT_RATE_LIMIT = config.get('RATE_LIMIT', {})

# A GA code for analytics
GOOGLE_ANALYTICS = config_value('GOOGLE_ANALYTICS', '')

CELERY_BROKER_URL = config.get('CELERY_BROKER_URL', 'redis://redis:6379/0')
CELERY_RESULT_BACKEND = config.get(
    'CELERY_RESULT_BACKEND',
    CELERY_BROKER_URL,
)
CELERY_TASK_ALWAYS_EAGER = config_bool('CELERY_TASK_ALWAYS_EAGER', False)
CELERY_TASK_EAGER_PROPAGATES = config_bool(
    'CELERY_TASK_EAGER_PROPAGATES',
    config_bool('DEBUG', False),
)
CELERY_TASK_TIME_LIMIT = int(config.get('CELERY_TASK_TIME_LIMIT', 60 * 60 * 6))
CELERY_TASK_SOFT_TIME_LIMIT = int(
    config.get('CELERY_TASK_SOFT_TIME_LIMIT', 60 * 60 * 5)
)
CELERY_WORKER_PREFETCH_MULTIPLIER = int(
    config.get('CELERY_WORKER_PREFETCH_MULTIPLIER', 1)
)
CELERY_TASK_TRACK_STARTED = True








# Django settings for terrafab project.

DEBUG = config_bool('DEBUG', True)

# (Note that even if DEBUG is true, output_json still sets a
# Cache-Control header with max-age of 28 days.)
if DEBUG:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
        }
    }
    CACHE_MIDDLEWARE_SECONDS = 0
else:
    try:
        import pylibmc  # noqa
        CACHES = {
            'default': {
                'BACKEND': 'django.core.cache.backends.memcached.PyLibMCCache',
                'LOCATION': '127.0.0.1:11211',
                'TIMEOUT': 86400,
            }
        }
    except ImportError:
        pass
    CACHE_MIDDLEWARE_SECONDS = 86400
    CACHE_MIDDLEWARE_KEY_PREFIX = config_value('MAPIT_DB_NAME')

if config_value('BUGS_EMAIL'):
    SERVER_EMAIL = config_value('BUGS_EMAIL')
    ADMINS = (
        ('TerraFab bugs', config_value('BUGS_EMAIL')),
    )

if config_value('EMAIL_SUBJECT_PREFIX'):
    EMAIL_SUBJECT_PREFIX = config_value('EMAIL_SUBJECT_PREFIX')

EMAIL_HOST = config.get('EMAIL_HOST', 'mail.sigsen.ai')
EMAIL_PORT = int(config.get('EMAIL_PORT', 587))
EMAIL_HOST_USER = config.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = config.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = config_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = config_bool('EMAIL_USE_SSL', False)
EMAIL_TIMEOUT = int(config.get('EMAIL_TIMEOUT', 10))
DEFAULT_FROM_EMAIL = config.get('DEFAULT_FROM_EMAIL', 'noreply@sigsen.ai')
SERVER_EMAIL = config.get('SERVER_EMAIL', config.get('BUGS_EMAIL', DEFAULT_FROM_EMAIL))
PRODUCT_NAME = config.get('PRODUCT_NAME', 'SIGSEN Geo')
COMPANY_NAME = config.get('COMPANY_NAME', 'SIGSEN Systems')
COMPANY_ADDRESS = config.get('COMPANY_ADDRESS', '')
SUPPORT_EMAIL = config.get('SUPPORT_EMAIL', DEFAULT_FROM_EMAIL)


SITE_URL = config.get('SITE_URL', '')


MAPIT_MARTIN_ENABLED = config_bool('MAPIT_MARTIN_ENABLED', False)
MAPIT_MARTIN_PUBLIC_PREFIX = config.get('MAPIT_MARTIN_PUBLIC_PREFIX', '/martin')
MAPIT_MARTIN_TILE_SOURCE = config.get(
    'MAPIT_MARTIN_TILE_SOURCE',
    'public.planet_osm_polygon.way',
)
MAPIT_MARTIN_MAX_ZOOM = int(config.get('MAPIT_MARTIN_MAX_ZOOM', 18))

DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': config_value('MAPIT_DB_NAME', 'terrafab'),
        'USER': config_value('MAPIT_DB_USER', 'terrafab'),
        'PASSWORD': config_value('MAPIT_DB_PASS', ''),
        'HOST': config_value('MAPIT_DB_HOST', ''),
        'PORT': config_value('MAPIT_DB_PORT', ''),
    }
}

GDAL_LIBRARY_PATH = config_value('GDAL_LIBRARY_PATH', '/opt/homebrew/lib/libgdal.dylib' if os.path.exists('/opt/homebrew/lib/libgdal.dylib') else None)
GEOS_LIBRARY_PATH = config_value('GEOS_LIBRARY_PATH', '/opt/homebrew/lib/libgeos_c.dylib' if os.path.exists('/opt/homebrew/lib/libgeos_c.dylib') else None)

# Make this unique, and don't share it with anybody.
SECRET_KEY = config_value('DJANGO_SECRET_KEY', '')

ALLOWED_HOSTS = config_list(
    'ALLOWED_HOSTS',
    ['localhost', '127.0.0.1', '[::1]'],
)
CSRF_TRUSTED_ORIGINS = config_list('CSRF_TRUSTED_ORIGINS')

# When running behind Coolify/nginx, Django must trust the X-Forwarded-* headers
# so that CSRF origin verification uses the correct scheme (https).
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = config_bool('SECURE_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = int(config.get('SECURE_HSTS_SECONDS', 0))
SECURE_HSTS_INCLUDE_SUBDOMAINS = config_bool(
    'SECURE_HSTS_INCLUDE_SUBDOMAINS',
    False,
)
SECURE_HSTS_PRELOAD = config_bool('SECURE_HSTS_PRELOAD', False)
SECURE_CONTENT_TYPE_NOSNIFF = config_bool('SECURE_CONTENT_TYPE_NOSNIFF', True)
SECURE_REFERRER_POLICY = config.get('SECURE_REFERRER_POLICY', 'same-origin')
SESSION_COOKIE_SECURE = config_bool('SESSION_COOKIE_SECURE', False)
SESSION_COOKIE_HTTPONLY = config_bool('SESSION_COOKIE_HTTPONLY', True)
SESSION_COOKIE_SAMESITE = config.get('SESSION_COOKIE_SAMESITE', 'Lax')
CSRF_COOKIE_SECURE = config_bool('CSRF_COOKIE_SECURE', False)
CSRF_COOKIE_HTTPONLY = config_bool('CSRF_COOKIE_HTTPONLY', False)
CSRF_COOKIE_SAMESITE = config.get('CSRF_COOKIE_SAMESITE', 'Lax')
X_FRAME_OPTIONS = config.get('X_FRAME_OPTIONS', 'DENY')

# Local time zone for this installation. Choices can be found here:
# http://en.wikipedia.org/wiki/List_of_tz_zones_by_name
# although not all choices may be available on all operating systems.
# If running in a Windows environment this must be set to the same as your
# system time zone.
# Language code for this installation. All choices can be found here:
# http://www.i18nguy.com/unicode/language-identifiers.html
TIME_ZONE = 'Africa/Nairobi'
LANGUAGE_CODE = 'en'
POSTCODES_AVAILABLE = PARTIAL_POSTCODES_AVAILABLE = True
MAPIT_COUNTRY_POSTCODE_VALIDATION = config_bool('MAPIT_COUNTRY_POSTCODE_VALIDATION', False)

# If you set this to False, Django will make some optimizations so as not
# to load the internationalization machinery.
USE_I18N = True

# If you set this to False, Django will not use timezone-aware datetimes.
USE_TZ = False

# Absolute filesystem path to the directory that will hold user-uploaded files.
# Example: "/var/www/example.com/media/"
MEDIA_ROOT = ''

# URL that handles the media served from MEDIA_ROOT. Make sure to use a
# trailing slash.
# Examples: "http://example.com/media/", "http://media.example.com/"
MEDIA_URL = ''

# Absolute path to the directory static files should be collected to.
# Don't put anything in this directory yourself; store your static files
# in apps' "static/" subdirectories and in STATICFILES_DIRS.
# Example: "/var/www/example.com/static/"
STATIC_ROOT = os.path.join(PARENT_DIR, 'collected_static')

# URL prefix for static files.
# Example: "http://example.com/static/", "http://static.example.com/"
STATIC_URL = '/static/'

# Additional locations of static files
STATICFILES_DIRS = (
    # Put strings here, like "/home/html/static" or "C:/www/django/static".
    # Always use forward slashes, even on Windows.
    # Don't forget to use absolute paths, not relative paths.
)

# List of finder classes that know how to find static files in
# various locations.
STATICFILES_FINDERS = (
    'django.contrib.staticfiles.finders.FileSystemFinder',
    'django.contrib.staticfiles.finders.AppDirectoriesFinder',
    # 'django.contrib.staticfiles.finders.DefaultStorageFinder',
)

# UpdateCacheMiddleware does ETag setting, and
# ConditionalGetMiddleware does ETag checking.
# So we don't want this flag, which runs very
# similar ETag code in CommonMiddleware.
USE_ETAGS = False

MIDDLEWARE = [
    'project.middleware.RequestIDMiddleware',
    'django.middleware.http.ConditionalGetMiddleware',
    'django.middleware.cache.UpdateCacheMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'reversion.middleware.RevisionMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'accounts.login_security.LoginRateLimitMiddleware',
    'accounts.login_security.StaffMFARequiredMiddleware',
    'accounts.middleware.GeoApiAccessMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.cache.FetchFromCacheMiddleware',
    'terrafab.middleware.JSONPMiddleware',
    'terrafab.middleware.ViewExceptionMiddleware',
    'terrafab.middleware.HtmlFrameOptionsMiddleware',
]

ROOT_URLCONF = 'project.urls'

# Python dotted path to the WSGI application used by Django's runserver.
WSGI_APPLICATION = 'project.wsgi.application'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [
        os.path.join(BASE_DIR, 'templates'),
    ],
    'APP_DIRS': True,
    'OPTIONS': {
        'context_processors': (
            'django.template.context_processors.request',
            'django.contrib.auth.context_processors.auth',
            'django.contrib.messages.context_processors.messages',
            'terrafab.context_processors.country',
            'terrafab.context_processors.api_docs',
            'terrafab.context_processors.analytics',
        ),
    },
}]

INSTALLED_APPS = [
    'accounts',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.messages',
    'django.contrib.sessions',
    'django.contrib.gis',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
] + build_socialaccount_apps() + [
    'allauth.mfa',
    'reversion',
    'project.apps.AdminConfig',
    'terrafab',
    'apps.geo_core',
    'apps.geo_access',
    'apps.geo_search',
    'apps.geo_tiles',
    'apps.geo_quality',
    'apps.geo_ops',
]

DJSTRIPE_ENABLED = config_bool('DJSTRIPE_ENABLED', False)
STRIPE_LIVE_MODE = config_bool('STRIPE_LIVE_MODE', False)
STRIPE_SECRET_KEY = config.get('STRIPE_SECRET_KEY', '')
STRIPE_PUBLISHABLE_KEY = config.get('STRIPE_PUBLISHABLE_KEY', '')
STRIPE_API_VERSION = config.get('STRIPE_API_VERSION', '2026-02-25.clover')
DJSTRIPE_WEBHOOK_SECRET = config.get('DJSTRIPE_WEBHOOK_SECRET', '')
DJSTRIPE_FOREIGN_KEY_TO_FIELD = config.get(
    'DJSTRIPE_FOREIGN_KEY_TO_FIELD',
    'id',
)

if DJSTRIPE_ENABLED:
    INSTALLED_APPS.insert(INSTALLED_APPS.index('project.apps.AdminConfig'), 'djstripe')

AUTH_USER_MODEL = 'accounts.User'
SITE_ID = int(config.get('SITE_ID', 1))

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

ACCOUNT_LOGIN_METHODS = {'email'}
ACCOUNT_SIGNUP_FIELDS = ['email*', 'password1*', 'password2*']
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_EMAIL_VERIFICATION = config.get('ACCOUNT_EMAIL_VERIFICATION', 'optional')
LOGIN_REDIRECT_URL = config.get('LOGIN_REDIRECT_URL', '/dashboard/')
LOGOUT_REDIRECT_URL = config.get('LOGOUT_REDIRECT_URL', '/')
LOGIN_URL = config.get('LOGIN_URL', '/login/')
SIGNUP_VERIFICATION_CODE_LENGTH = int(config.get('SIGNUP_VERIFICATION_CODE_LENGTH', 6))
SIGNUP_VERIFICATION_CODE_TTL_SECONDS = int(config.get('SIGNUP_VERIFICATION_CODE_TTL_SECONDS', 900))
SIGNUP_VERIFICATION_SEND_LIMIT_PER_EMAIL = int(config.get('SIGNUP_VERIFICATION_SEND_LIMIT_PER_EMAIL', 3))
SIGNUP_VERIFICATION_SEND_LIMIT_PER_IP = int(config.get('SIGNUP_VERIFICATION_SEND_LIMIT_PER_IP', 10))
SIGNUP_VERIFICATION_RESEND_COOLDOWN_SECONDS = int(config.get('SIGNUP_VERIFICATION_RESEND_COOLDOWN_SECONDS', 60))
SIGNUP_VERIFICATION_MAX_ATTEMPTS = int(config.get('SIGNUP_VERIFICATION_MAX_ATTEMPTS', 5))
SIGNUP_VERIFICATION_SEND_WINDOW_SECONDS = int(config.get('SIGNUP_VERIFICATION_SEND_WINDOW_SECONDS', 3600))
SIGNUP_VERIFICATION_EMAIL_SUBJECT = config.get(
    'SIGNUP_VERIFICATION_EMAIL_SUBJECT',
    'Your Terrafab verification code',
)
DEFAULT_PLAN_RATE_LIMIT_WINDOW_SECONDS = int(
    config.get('DEFAULT_PLAN_RATE_LIMIT_WINDOW_SECONDS', 180)
)
DEFAULT_PLAN_RATE_LIMIT_PER_WINDOW = int(
    config.get('DEFAULT_PLAN_RATE_LIMIT_PER_WINDOW', 180)
)
PASSWORD_RESET_VERIFICATION_EMAIL_SUBJECT = config.get(
    'PASSWORD_RESET_VERIFICATION_EMAIL_SUBJECT',
    'Your Terrafab password reset code',
)
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_LOGIN_ON_GET = False
SOCIALACCOUNT_PROVIDERS = build_socialaccount_providers()
ACCOUNT_LOGIN_RATE_LIMIT_ENABLED = config_bool(
    'ACCOUNT_LOGIN_RATE_LIMIT_ENABLED',
    True,
)
ACCOUNT_LOGIN_RATE_LIMIT_FAILURE_LIMIT = int(
    config.get('ACCOUNT_LOGIN_RATE_LIMIT_FAILURE_LIMIT', 5)
)
ACCOUNT_LOGIN_RATE_LIMIT_WINDOW_SECONDS = int(
    config.get('ACCOUNT_LOGIN_RATE_LIMIT_WINDOW_SECONDS', 900)
)
ACCOUNT_LOGIN_RATE_LIMIT_BLOCK_SECONDS = int(
    config.get('ACCOUNT_LOGIN_RATE_LIMIT_BLOCK_SECONDS', 900)
)
STAFF_MFA_REQUIRED = config_bool('STAFF_MFA_REQUIRED', False)
MFA_SUPPORTED_TYPES = config_list(
    'MFA_SUPPORTED_TYPES',
    ['recovery_codes', 'totp'],
)
MFA_TOTP_ISSUER = config.get('MFA_TOTP_ISSUER', 'MapIt')

MAPIT_API_ACCESS_ENABLED = config.get('API_ACCESS_ENABLED', True)
MAPIT_ANONYMOUS_API_ACCESS_ENABLED = config_bool('MAPIT_ANONYMOUS_API_ACCESS_ENABLED', True)
# Django admin OpenLayers map: west, south, east, north in WGS84 (EPSG:4326).
GIS_ADMIN_MAP_EXTENT = (
    float(config.get('GIS_ADMIN_MAP_EXTENT_WEST', -25.0)),
    float(config.get('GIS_ADMIN_MAP_EXTENT_SOUTH', -35.0)),
    float(config.get('GIS_ADMIN_MAP_EXTENT_EAST', 55.0)),
    float(config.get('GIS_ADMIN_MAP_EXTENT_NORTH', 38.0)),
)
GIS_ADMIN_DEFAULT_LON = float(config.get('GIS_ADMIN_DEFAULT_LON', 20.0))
GIS_ADMIN_DEFAULT_LAT = float(config.get('GIS_ADMIN_DEFAULT_LAT', 2.0))
GIS_ADMIN_DEFAULT_ZOOM = int(config.get('GIS_ADMIN_DEFAULT_ZOOM', 4))
MAPIT_PUBLIC_API_VERSION = config.get('PUBLIC_API_VERSION', 'v1')
MAPIT_REQUIRE_STRIPE_SUBSCRIPTION = config_bool(
    'MAPIT_REQUIRE_STRIPE_SUBSCRIPTION',
    False,
)



LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'request_id': {
            '()': 'project.middleware.RequestIDFilter',
        },
        'require_debug_false': {
            '()': 'django.utils.log.RequireDebugFalse',
        },
        'skip_unreadable_posts': {
            '()': 'django.utils.log.CallbackFilter',
            'callback': skip_unreadable_post,
        },
    },
    'formatters': {
        'request': {
            'format': (
                '%(levelname)s %(asctime)s %(name)s '
                'request_id=%(request_id)s %(message)s'
            ),
        },
    },
    'handlers': {
        'console': {
            'filters': ['request_id'],
            'class': 'logging.StreamHandler',
            'formatter': 'request',
        },
        'mail_admins': {
            'filters': ['require_debug_false', 'skip_unreadable_posts'],
            'level': 'ERROR',
            'class': 'django.utils.log.AdminEmailHandler'
        },
    },
    'loggers': {
        'django.request': {
            'handlers': ['console', 'mail_admins'],
            'level': 'WARNING',
            'propagate': False,
        },
        'mapit.api_access': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'mapit.billing': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

if MAPIT_COUNTRY:
    c = 'terrafab_%s' % MAPIT_COUNTRY.lower()
    c_spec = find_module(c)
    if c_spec is not None:
        # Put before 'terrafab', so country templates take precedence
        INSTALLED_APPS.insert(INSTALLED_APPS.index('terrafab'), c)

DATE_FORMAT = 'j F Y'

DEFAULT_AUTO_FIELD = config_value('DEFAULT_AUTO_FIELD', 'django.db.models.AutoField')

FILE_UPLOAD_HANDLERS = [
    "django.core.files.uploadhandler.TemporaryFileUploadHandler"
]
