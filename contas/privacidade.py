from django.apps import apps
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from caronas.models import Carona, Reserva


@login_required
@never_cache
@require_GET
def dados_suap(request):
    return render(request, 'contas/dados_suap.html')


@login_required
@never_cache
@require_GET
def privacidade(request):
    confirmadas = Carona.objects.filter(
        Q(motorista=request.user) | Q(reservas__passageiro=request.user),
        reservas__status=Reserva.Status.ACEITA,
        status__in=[Carona.Status.PUBLICADA, Carona.Status.LOTADA, Carona.Status.EM_ANDAMENTO],
    ).distinct().order_by('data_hora')
    return render(request, 'contas/privacidade.html', {
        'confirmadas': confirmadas,
        'chat_disponivel': apps.is_installed('chat'),
    })


@login_required
@require_GET
def acessibilidade(request):
    return render(request, 'contas/acessibilidade.html')
