"""Configuração da Vercel com PostgreSQL da Neon."""

import os
from urllib.parse import unquote, urlsplit

import certifi
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR


def obrigatoria(nome):
    valor = os.environ.get(nome)
    if not valor or not valor.strip():
        raise ImproperlyConfigured(f'Defina {nome} na Vercel.')
    return valor


SECRET_KEY = obrigatoria('DJANGO_SECRET_KEY')
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith('django-insecure-'):
    raise ImproperlyConfigured('Use uma chave aleatória com pelo menos 50 caracteres.')

DEBUG = PWA_APP_DEBUG_MODE = False
if os.environ.get('DJANGO_DEBUG', '0').lower() not in ('0', 'false', 'no', 'off'):
    raise ImproperlyConfigured('Desative DJANGO_DEBUG na Vercel.')

ALLOWED_HOSTS = obrigatoria('DJANGO_ALLOWED_HOSTS').split()
if os.getenv('VERCEL_URL'):
    ALLOWED_HOSTS.append(os.environ['VERCEL_URL'])
if any('*' in h or h.startswith('.') or '/' in h for h in ALLOWED_HOSTS):
    raise ImproperlyConfigured('Informe hosts exatos, separados por espaço.')
CSRF_TRUSTED_ORIGINS = [f'https://{host}' for host in ALLOWED_HOSTS]
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
STATIC_ROOT = BASE_DIR / 'staticfiles'

url = urlsplit(obrigatoria('DATABASE_URL'))
if url.scheme not in ('postgresql', 'postgres') or not all(
    [url.hostname, url.username, url.password, url.path.strip('/')]
):
    raise ImproperlyConfigured('DATABASE_URL precisa apontar para PostgreSQL.')

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': unquote(url.path.lstrip('/')),
        'USER': unquote(url.username),
        'PASSWORD': unquote(url.password),
        'HOST': url.hostname,
        'PORT': url.port or 5432,
        'OPTIONS': {
            'sslmode': 'verify-full',
            'sslrootcert': certifi.where(),
            'connect_timeout': 10,
            'prepare_threshold': None,
        },
        'DISABLE_SERVER_SIDE_CURSORS': True,
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
    }
}
