from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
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


class AvisoDeAlteracaoTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.motorista = User.objects.create_user('ana', first_name='Ana')
        self.passageiro = User.objects.create_user('bruno')
        saida = timezone.localtime(timezone.now() + timedelta(days=2)).replace(
            hour=7, minute=30, second=0, microsecond=0)
        self.carona = Carona.objects.create(
            motorista=self.motorista, origem='Centro', destino='IFRN', ponto_encontro='Praça',
            vagas=3, data_hora=saida)
        self.reserva = Reserva.objects.create(carona=self.carona, passageiro=self.passageiro,
                                              status=Reserva.Status.ACEITA)
        self.dia = saida.strftime('%Y-%m-%d')

    def editar(self, horario, ponto='Praça'):
        self.client.force_login(self.motorista)
        self.client.post(reverse('caronas:editar', args=[self.carona.pk]), {
            'origem': 'Centro', 'destino': 'IFRN', 'ponto_encontro': ponto,
            'data': self.dia, 'horario': horario, 'vagas': 3, 'observacoes': ''})
        self.client.force_login(self.passageiro)

    def test_edicao_guarda_o_que_mudou(self):
        self.editar('08:15', ponto='Portão')

        aviso = Notificacao.objects.get(tipo=Notificacao.Tipo.ALTERACAO)
        self.assertEqual(aviso.destinatario, self.passageiro)
        self.assertEqual(aviso.alteracoes, [
            {'campo': 'Ponto de encontro', 'antes': 'Praça', 'depois': 'Portão'},
            {'campo': 'Horário', 'antes': '07:30', 'depois': '08:15'},
        ])

    def test_passageiro_ve_o_aviso_ate_continuar(self):
        self.editar('08:15')
        url = reverse('notificacoes:alteracao_pendente')

        resposta = self.client.get(url)
        self.assertContains(resposta, 'Sua carona mudou')
        self.assertContains(resposta, '07:30')
        self.assertContains(resposta, reverse('caronas:cancelar', args=[self.reserva.pk]))

        self.assertContains(resposta, f'data-detalhe="{reverse("caronas:detalhe", args=[self.carona.pk])}"')

        self.continuar()
        self.assertEqual(self.client.get(url).status_code, 204)

    def continuar(self, *avisos):
        avisos = avisos or Notificacao.objects.filter(destinatario=self.passageiro)
        return self.client.post(reverse('notificacoes:ciente', args=[self.carona.pk]),
                                {'aviso': [aviso.pk for aviso in avisos]})

    def test_continuar_nao_confirma_alteracao_que_chegou_depois(self):
        self.editar('08:15')
        exibido = Notificacao.objects.get(destinatario=self.passageiro)
        self.editar('09:00')

        self.continuar(exibido)

        resposta = self.client.get(reverse('notificacoes:alteracao_pendente'))
        self.assertContains(resposta, '08:15')
        self.assertContains(resposta, '09:00')

    def test_abrir_a_central_nao_descarta_o_popup(self):
        self.editar('08:15')

        self.client.get(reverse('notificacoes:lista'))

        self.assertContains(self.client.get(reverse('notificacoes:alteracao_pendente')), 'Sua carona mudou')

    def test_duas_edicoes_mostram_do_horario_original_ao_atual(self):
        self.editar('08:15')
        self.editar('09:00')

        resposta = self.client.get(reverse('notificacoes:alteracao_pendente'))

        self.assertContains(resposta, '07:30')
        self.assertContains(resposta, '09:00')
        self.assertNotContains(resposta, '08:15')

    def test_cancelar_a_reserva_encerra_o_aviso(self):
        self.editar('08:15')

        self.client.post(reverse('caronas:cancelar', args=[self.reserva.pk]))

        self.assertEqual(self.client.get(reverse('notificacoes:alteracao_pendente')).status_code, 204)

    def test_aviso_sem_alteracoes_nao_abre_o_popup(self):
        Notificacao.objects.create(destinatario=self.passageiro, carona=self.carona,
                                   tipo=Notificacao.Tipo.ALTERACAO, mensagem='Concluída.')
        self.client.force_login(self.passageiro)

        self.assertEqual(self.client.get(reverse('notificacoes:alteracao_pendente')).status_code, 204)

    def test_motorista_nao_recebe_o_aviso(self):
        self.editar('08:15')
        self.client.force_login(self.motorista)

        self.assertEqual(self.client.get(reverse('notificacoes:alteracao_pendente')).status_code, 204)


class TempoDaNotificacaoTests(TestCase):
    def test_mostra_agora_no_primeiro_minuto(self):
        usuario = get_user_model().objects.create_user('ana')
        aviso = Notificacao.objects.create(destinatario=usuario, tipo=Notificacao.Tipo.LEMBRETE, mensagem='Oi')
        self.client.force_login(usuario)

        self.assertContains(self.client.get(reverse('notificacoes:lista')), '>agora<')

        Notificacao.objects.filter(pk=aviso.pk).update(criada_em=timezone.now() - timedelta(minutes=5))
        self.assertContains(self.client.get(reverse('notificacoes:lista')), '5\xa0minutos atrás')
