from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect

from avaliacoes.models import Avaliacao
from caronas.models import Carona, Reserva
from conftest import MOTORISTA, PASSAGEIRO, criar_carona, pedir_vaga


def test_passageiro_avalia_motorista_apos_conclusao(entrar_como):
    carona = criar_carona(MOTORISTA, 'Centro', 'Campus', quando=timezone.now() - timedelta(hours=1))
    reserva = pedir_vaga(carona, PASSAGEIRO)
    reserva.status = Reserva.Status.ACEITA
    reserva.save()
    carona.status = Carona.Status.CONCLUIDA
    carona.save()

    page = entrar_como(PASSAGEIRO)
    page.goto(reverse('avaliacoes:avaliar', args=[carona.pk]))
    expect(page.locator('legend')).to_contain_text(MOTORISTA.nome)
    page.get_by_title('5 estrelas').click()
    page.get_by_role('button', name='Enviar avaliação').click()
    expect(page.get_by_role('heading', name='Minhas viagens')).to_be_visible()
    nota = Avaliacao.objects.get(carona=carona, avaliador=reserva.passageiro)
    assert nota.avaliado == carona.motorista
    assert nota.nota == 5
