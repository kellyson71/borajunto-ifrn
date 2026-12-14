from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from caronas.models import Carona, Reserva

from .models import Avaliacao


class AvaliarMotoristaTests(TestCase):
    def setUp(self):
        self.motorista, self.ana, self.bruno = [
            get_user_model().objects.create_user(nome) for nome in ('motorista', 'ana', 'bruno')
        ]
        self.carona = Carona.objects.create(
            motorista=self.motorista, data_hora=timezone.now(), vagas=2, status=Carona.Status.CONCLUIDA)
        for pessoa in (self.ana, self.bruno):
            self.carona.reservas.create(passageiro=pessoa, status=Reserva.Status.ACEITA)
        self.url = reverse('avaliacoes:avaliar', args=[self.carona.pk])

    def test_so_avalia_motorista_e_pode_atualizar_nota(self):
        self.client.force_login(self.ana)
        self.client.post(self.url, {'nota': '4', f'nota_{self.bruno.pk}': '1'})
        self.client.post(self.url, {'nota': '5'})
        nota = Avaliacao.objects.get()
        self.assertEqual((nota.avaliador, nota.avaliado, nota.nota), (self.ana, self.motorista, 5))

    def test_motorista_e_passageiro_sem_confirmacao_nao_avaliam(self):
        self.carona.reservas.filter(passageiro=self.ana).update(status=Reserva.Status.CANCELADA)
        for pessoa in (self.motorista, self.ana):
            self.client.force_login(pessoa)
            self.assertEqual(self.client.post(self.url, {'nota': '4'}).status_code, 404)
        self.assertFalse(Avaliacao.objects.exists())
