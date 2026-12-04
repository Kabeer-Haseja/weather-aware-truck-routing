"""Settings for a stateless JSON API that also serves the built React app.

There is no database, login or session, so none of Django's stateful apps are installed.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DEBUG", "0") == "1"
# Nothing is signed with this key (no sessions, no CSRF cookies); Django only requires one to exist.
SECRET_KEY = os.environ.get("SECRET_KEY", "unused-stateless-app")
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
if render_host := os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(render_host)

INSTALLED_APPS = ["planner"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}
USE_TZ = True
TIME_ZONE = "UTC"

# WhiteNoise serves the Vite build at the site root.
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
STATIC_URL = "/static/"
WHITENOISE_INDEX_FILE = True
if FRONTEND_DIST.exists():
    WHITENOISE_ROOT = FRONTEND_DIST

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

# Optional: a paid Open-Meteo key lifts the free tier's per-minute limit.
OPEN_METEO_API_KEY = os.environ.get("OPEN_METEO_API_KEY", "")
