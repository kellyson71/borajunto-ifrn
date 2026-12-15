from django.conf import settings


def push(request):
    return {'chave_push': settings.WEBPUSH_SETTINGS['VAPID_PUBLIC_KEY']}
