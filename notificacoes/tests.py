from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from caronas.models import Carona, Reserva
from contas.models import Perfil

from .lembretes import enviar_lembretes
from .models import Notificacao


class LembreteTests(TestCase):
    def test_respeita_quem_desligou_os_lembretes(self):
        User = get_user_model()
        lucas = User.objects.create_user('lucas')
        ana = User.objects.create_user('ana')
        bruno = User.objects.create_user('bruno')
        Perfil.objects.create(usuario=lucas, matricula='lucas')
        Perfil.objects.create(usuario=ana, matricula='ana', receber_lembretes=False)
        carona = Carona.objects.create(motorista=lucas, origem='Natal', destino='Parnamirim',
                                       ponto_encontro='Portão', vagas=2,
                                       data_hora=timezone.now() + timedelta(minutes=30))
        for passageiro in (ana, bruno):
            Reserva.objects.create(carona=carona, passageiro=passageiro, status=Reserva.Status.ACEITA)

        self.assertEqual(enviar_lembretes(), 2)
        self.assertEqual(enviar_lembretes(), 0)
        avisados = set(Notificacao.objects.filter(tipo=Notificacao.Tipo.LEMBRETE)
                       .values_list('destinatario__username', flat=True))
        self.assertEqual(avisados, {'lucas', 'bruno'})

    def test_agendamento_exige_token_e_get(self):
        url = '/interno/lembretes/'
        with self.settings(CRON_SECRET=None):
            self.assertEqual(self.client.get(url).status_code, 403)
        with self.settings(CRON_SECRET='teste'):
            self.assertEqual(self.client.post(url).status_code, 405)
            self.assertEqual(self.client.get(url, HTTP_AUTHORIZATION='Bearer outro').status_code, 403)
            resposta = self.client.get(url, HTTP_AUTHORIZATION='Bearer teste')
            self.assertEqual(resposta.json(), {'criados': 0})

    def test_acesso_ao_inicio_so_verifica_viagens_do_usuario(self):
        pessoa = get_user_model().objects.create_user('ana')
        outro = get_user_model().objects.create_user('bruno')
        for motorista in (pessoa, outro):
            Carona.objects.create(motorista=motorista, origem='A' * 255, destino='B' * 255,
                                  vagas=1, data_hora=timezone.now() + timedelta(minutes=30))
        self.client.force_login(pessoa)
        self.client.get('/')
        aviso = Notificacao.objects.get()
        self.assertEqual(aviso.destinatario, pessoa)
        self.assertLessEqual(len(aviso.mensagem), 255)

    def test_cron_cobre_ate_seis_da_manha_seguinte_sem_duplicar(self):
        motorista = get_user_model().objects.create_user('motorista')
        agora = timezone.localtime().replace(hour=5, minute=15, second=0, microsecond=0)
        for minutos in (-1, 800, 1484, 1486):
            Carona.objects.create(motorista=motorista, origem='Casa', ponto_encontro='Praça',
                                  destino='IFRN', vagas=2, data_hora=agora + timedelta(minutes=minutos))
        self.assertEqual(enviar_lembretes(agora, usuario=motorista), 0)
        self.assertEqual(enviar_lembretes(agora), 2)
        self.assertEqual(enviar_lembretes(agora + timedelta(days=1)), 1)


@override_settings(WEBPUSH_SETTINGS={'VAPID_PUBLIC_KEY': 'a', 'VAPID_PRIVATE_KEY': 'b', 'VAPID_ADMIN_EMAIL': ''})
class PushTests(TestCase):
    @patch('notificacoes.models.send_user_notification')
    def test_envia_push_ao_criar_notificacoes(self, enviar):
        ana = get_user_model().objects.create_user('ana')
        with self.captureOnCommitCallbacks(execute=True):
            Notificacao.objects.create(destinatario=ana, tipo=Notificacao.Tipo.MODERACAO, mensagem='Aviso')
            Notificacao.objects.bulk_create([
                Notificacao(destinatario=ana, tipo=Notificacao.Tipo.MODERACAO, mensagem='Outro aviso'),
            ])

        self.assertEqual([chamada.args[1]['body'] for chamada in enviar.call_args_list], ['Aviso', 'Outro aviso'])
        self.assertEqual(enviar.call_args.args[1]['url'], '/notificacoes/')
