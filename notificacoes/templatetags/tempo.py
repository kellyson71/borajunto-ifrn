from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.timesince import timesince

register = template.Library()


@register.filter
def ha_quanto(momento):
    if timezone.now() - momento < timedelta(minutes=1):
        return 'agora'
    return f'{timesince(momento)} atrás'
