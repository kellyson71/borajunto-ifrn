import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'borajunto.settings_vercel')

app = get_wsgi_application()
