from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from caronas.models import Carona, Reserva

from .models import Avaliacao

NOTAS = range(1, 6)


@login_required
def avaliar(request, pk):
    """Nota de 1 a 5 estrelas ao motorista de uma carona concluída (RF24)."""
    carona = get_object_or_404(Carona.objects.select_related('motorista'), pk=pk,
                               status=Carona.Status.CONCLUIDA)
    motorista = carona.motorista
    # Só os passageiros confirmados avaliam, e apenas o motorista.
    if request.user == motorista or not carona.reservas.filter(
            passageiro=request.user, status=Reserva.Status.ACEITA).exists():
        raise Http404
    anterior = Avaliacao.objects.filter(
        carona=carona, avaliador=request.user, avaliado=motorista
    ).values_list('nota', flat=True).first()

    if request.method == 'POST':
        nota = request.POST.get('nota', '')
        if nota in ('1', '2', '3', '4', '5'):
            # Na mesma carona, a nova nota substitui a anterior (RN20).
            Avaliacao.objects.update_or_create(
                carona=carona, avaliador=request.user, avaliado=motorista,
                defaults={'nota': int(nota)})
            messages.success(request, 'Avaliação registrada. Obrigado!')
            return redirect(reverse('caronas:viagens') + '?aba=solicitei')
        messages.error(request, 'Escolha de 1 a 5 estrelas para o motorista.')

    return render(request, 'avaliacoes/avaliar.html', {
        'carona': carona, 'motorista': motorista, 'anterior': anterior, 'notas': NOTAS})
