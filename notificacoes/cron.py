from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .lembretes import enviar_lembretes


@never_cache
@require_GET
def lembretes(request):
    token = settings.CRON_SECRET
    if not token or not constant_time_compare(request.headers.get('Authorization', ''), f'Bearer {token}'):
        return HttpResponseForbidden()
    return JsonResponse({'criados': enviar_lembretes()})
