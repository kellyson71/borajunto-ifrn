from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from caronas.models import Carona, Reserva

from .models import Mensagem


@login_required
@require_http_methods(['GET', 'POST'])
def conversa(request, pk):
    carona = get_object_or_404(Carona, pk=pk)
    motorista = request.user.pk == carona.motorista_id
    passageiros = carona.reservas.filter(status=Reserva.Status.ACEITA)
    reserva = None if motorista else passageiros.filter(passageiro=request.user).first()
    if not motorista and not reserva:
        return HttpResponseForbidden('Apenas participantes confirmados.')
    if carona.status in (Carona.Status.CANCELADA, Carona.Status.CONCLUIDA):
        if 'aviso' in request.GET:
            return HttpResponse()
        return HttpResponse('Chat encerrado.', headers={'HX-Redirect': reverse('caronas:viagens')})

    if request.method == 'POST':
        texto = request.POST.get('texto', '').strip()
        if not texto or len(texto) > 500 or '\x00' in texto or request.FILES:
            return HttpResponseBadRequest('Envie apenas texto de até 500 caracteres.')
        Mensagem.objects.create(carona=carona, autor=request.user, texto=texto)
        return HttpResponse(status=204, headers={'HX-Trigger': 'enviada'})

    mensagens = Mensagem.objects.filter(carona=carona).select_related('autor__perfil')
    chave = f'chat_{pk}'
    if 'aviso' in request.GET:
        novas = mensagens.exclude(autor=request.user).filter(pk__gt=request.session.get(chave, 0))
        return render(request, 'chat/avisos.html', {'novas': novas.exists()})

    parcial = 'apos' in request.GET
    if parcial:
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
    contexto.update(motorista=motorista, reserva=reserva, total=passageiros.count() + 1)
    return render(request, 'chat/chat.html', contexto)
