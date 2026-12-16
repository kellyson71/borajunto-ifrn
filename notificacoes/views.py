from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .lembretes import enviar_lembretes
from .models import Notificacao, marcar_ciente


@login_required
def lista(request):
    """Central de notificações (UC07): mostra as não lidas destacadas e as marca como lidas."""
    enviar_lembretes(usuario=request.user)
    notificacoes = request.user.notificacoes.select_related('carona')
    resposta = render(request, 'notificacoes/lista.html', {'notificacoes': list(notificacoes)})
    notificacoes.filter(lida=False).update(lida=True)
    return resposta


def alteracoes_pendentes(usuario):
    from caronas.models import Carona, Reserva

    return usuario.notificacoes.filter(
        tipo=Notificacao.Tipo.ALTERACAO, ciente_em__isnull=True,
        carona__status__in=(Carona.Status.PUBLICADA, Carona.Status.LOTADA),
        carona__data_hora__gt=timezone.now(),
        carona__reservas__passageiro=usuario, carona__reservas__status=Reserva.Status.ACEITA,
    ).exclude(alteracoes=[]).select_related('carona__motorista').order_by('criada_em')


def juntar_alteracoes(avisos):
    campos = {}
    for aviso in avisos:
        for item in aviso.alteracoes:
            anterior = campos.get(item['campo'], item)
            campos[item['campo']] = {**item, 'antes': anterior['antes'],
                                     'mapa': bool(anterior.get('mapa') or item.get('mapa'))}
    return [item for item in campos.values() if item['antes'] != item['depois'] or item['mapa']]


@never_cache
@login_required
@require_GET
def alteracao_pendente(request):
    pendentes = alteracoes_pendentes(request.user)
    ignorar = request.GET.get('ignorar', '')
    if ignorar.isdigit():
        pendentes = pendentes.exclude(carona_id=ignorar)
    primeiro = pendentes.first()
    if primeiro is None:
        return HttpResponse(status=204)
    carona = primeiro.carona
    avisos = list(alteracoes_pendentes(request.user).filter(carona=carona))
    alteracoes = juntar_alteracoes(avisos)
    if not alteracoes:
        marcar_ciente(request.user.notificacoes.filter(pk__in=[a.pk for a in avisos]))
        return HttpResponse(status=204)
    reserva = carona.reservas.get(passageiro=request.user, status='aceita')
    return render(request, 'notificacoes/_aviso_alteracao.html', {
        'carona': carona, 'reserva': reserva, 'alteracoes': alteracoes, 'avisos': avisos})


@login_required
@require_POST
def ciente(request, carona):
    """Marca como ciente só os avisos que o popup mostrou; os que chegaram depois continuam pendentes."""
    ids = [valor for valor in request.POST.getlist('aviso') if valor.isdigit()]
    marcar_ciente(request.user.notificacoes.filter(
        pk__in=ids, carona_id=carona, tipo=Notificacao.Tipo.ALTERACAO))
    return HttpResponse(status=204)
