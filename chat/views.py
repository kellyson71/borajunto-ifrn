from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Max, Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from caronas.models import Carona, Reserva

from .models import Mensagem

ENCERRADAS = (Carona.Status.CANCELADA, Carona.Status.CONCLUIDA)


def voltar_para_viagens(request, texto):
    """Leva para Minhas viagens com um aviso, pelo htmx ou direto no navegador."""
    messages.info(request, texto)
    destino = reverse('caronas:viagens')
    if request.headers.get('HX-Request'):
        return HttpResponse(headers={'HX-Redirect': destino})
    return redirect(destino)


@login_required
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def conversa(request, pk):
    caronas = Carona.objects.select_for_update() if request.method == 'POST' else Carona.objects
    carona = get_object_or_404(caronas, pk=pk)
    motorista = request.user.pk == carona.motorista_id
    passageiros = carona.reservas.filter(status=Reserva.Status.ACEITA)
    reserva = None if motorista else passageiros.filter(passageiro=request.user).first()
    if not motorista and not reserva:
        return voltar_para_viagens(
            request, 'O chat é só para o motorista e os passageiros confirmados desta carona.')
    if carona.status == Carona.Status.CANCELADA:
        return voltar_para_viagens(request, 'O chat desta carona foi encerrado porque ela foi cancelada.')

    somente_leitura = carona.status == Carona.Status.CONCLUIDA
    if somente_leitura and request.headers.get('HX-Request'):
        return HttpResponse(headers={'HX-Redirect': request.path})
    if somente_leitura and request.method == 'POST':
        return HttpResponse(status=405, headers={'Allow': 'GET'})

    if request.method == 'POST':
        texto = request.POST.get('texto', '').strip()
        if not texto or len(texto) > 500 or '\x00' in texto or request.FILES:
            return HttpResponseBadRequest('Envie apenas texto de até 500 caracteres.')
        Mensagem.objects.create(carona=carona, autor=request.user, texto=texto)
        return HttpResponse(status=204, headers={'HX-Trigger': 'enviada'})

    mensagens = Mensagem.objects.filter(carona=carona).select_related('autor__perfil')
    chave = f'chat_{pk}'
    parcial = 'apos' in request.GET and not somente_leitura
    if somente_leitura:
        falas = list(mensagens.order_by('pk'))
    elif parcial:
        try:
            apos = int(request.GET['apos'])
        except ValueError:
            return HttpResponseBadRequest()
        if not 0 <= apos <= 2**63 - 1:
            return HttpResponseBadRequest()
        falas = list(mensagens.filter(pk__gt=apos)[:50])
        if not falas:
            return HttpResponse(status=204)
    else:
        falas = list(mensagens.order_by('-pk')[:50])[::-1]

    if falas and falas[-1].pk > request.session.get(chave, 0):
        request.session[chave] = falas[-1].pk
    contexto = {'c': carona, 'falas': falas, 'user': request.user}
    if parcial:
        return render(request, 'chat/falas.html', contexto)
    contexto.update(motorista=motorista, reserva=reserva, total=passageiros.count() + 1,
                    somente_leitura=somente_leitura)
    return render(request, 'chat/chat.html', contexto)


@login_required
@require_GET
def avisos(request):
    """Uma requisição só para os indicadores de mensagem nova de todas as caronas ativas."""
    aceita = Reserva.Status.ACEITA
    caronas = list(Carona.objects
                   .filter(Q(motorista=request.user, reservas__status=aceita)
                           | Q(reservas__passageiro=request.user, reservas__status=aceita))
                   .exclude(status__in=ENCERRADAS)
                   .values_list('pk', flat=True)
                   .distinct())
    ultimas = dict(Mensagem.objects
                   .filter(carona__in=caronas)
                   .exclude(autor=request.user)
                   .values('carona')
                   .annotate(ultima=Max('pk'))
                   .values_list('carona', 'ultima'))
    indicadores = [(pk, ultimas.get(pk, 0) > request.session.get(f'chat_{pk}', 0))
                   for pk in caronas]
    return render(request, 'chat/avisos.html', {'indicadores': indicadores})
