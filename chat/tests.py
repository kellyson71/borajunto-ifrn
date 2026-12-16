from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from caronas.models import Carona, Reserva

from .models import Mensagem

HTMX = {'HTTP_HX_REQUEST': 'true'}


class ChatTestCase(TestCase):
    def setUp(self):
        User = get_user_model()
        self.motorista = User.objects.create_user('20231014040001', first_name='Ana')
        self.confirmado = User.objects.create_user('20231014040002', first_name='Lara')
        self.pendente = User.objects.create_user('20231014040003', first_name='Rui')
        self.estranho = User.objects.create_user('20231014040004', first_name='Bia')
        self.carona = Carona.objects.create(
            motorista=self.motorista,
            origem='Centro, Pau dos Ferros - RN',
            destino='IFRN Campus Pau dos Ferros',
            ponto_encontro='Praça da Matriz',
            data_hora=timezone.now() + timedelta(days=1),
            vagas=3,
        )
        self.reserva = Reserva.objects.create(
            carona=self.carona, passageiro=self.confirmado, status=Reserva.Status.ACEITA)
        Reserva.objects.create(
            carona=self.carona, passageiro=self.pendente, status=Reserva.Status.PENDENTE)
        self.url = reverse('chat', args=[self.carona.pk])

    def enviar(self, usuario, **dados):
        self.client.force_login(usuario)
        return self.client.post(self.url, dados, **HTMX)


class AcessoTests(ChatTestCase):
    def test_motorista_e_passageiro_confirmado_leem_e_enviam(self):
        for usuario in (self.motorista, self.confirmado):
            with self.subTest(usuario=usuario.first_name):
                self.assertEqual(self.enviar(usuario, texto=f'Oi, sou {usuario.first_name}').status_code, 204)
                resposta = self.client.get(self.url)
                self.assertEqual(resposta.status_code, 200)
                self.assertContains(resposta, 'Oi, sou Ana')
        self.assertEqual(Mensagem.objects.count(), 2)

    def test_quem_nao_esta_confirmado_volta_para_minhas_viagens(self):
        for usuario in (self.estranho, self.pendente):
            with self.subTest(usuario=usuario.first_name):
                self.client.force_login(usuario)
                resposta = self.client.get(self.url, follow=True)
                self.assertRedirects(resposta, reverse('caronas:viagens'))
                self.assertContains(resposta, 'motorista e os passageiros confirmados')
                self.assertEqual(self.enviar(usuario, texto='Oi').headers['HX-Redirect'],
                                 reverse('caronas:viagens'))
        self.assertFalse(Mensagem.objects.exists())

    def test_sem_login_vai_para_a_entrada(self):
        resposta = self.client.get(self.url)
        self.assertEqual(resposta.status_code, 302)
        self.assertIn(reverse('contas:entrar'), resposta.url)


class EncerramentoTests(ChatTestCase):
    def test_cancelada_bloqueia_leitura_e_envio(self):
        self.carona.status = Carona.Status.CANCELADA
        self.carona.save()
        self.client.force_login(self.motorista)
        resposta = self.client.get(self.url, follow=True)
        self.assertRedirects(resposta, reverse('caronas:viagens'))
        self.assertContains(resposta, 'O chat desta carona foi encerrado')
        self.assertEqual(self.enviar(self.motorista, texto='Oi').headers['HX-Redirect'], reverse('caronas:viagens'))
        self.assertFalse(Mensagem.objects.exists())

    def test_concluida_preserva_historico_inteiro_e_bloqueia_envio(self):
        Mensagem.objects.bulk_create([Mensagem(carona=self.carona, autor=self.motorista, texto=f'Mensagem {i}')
                                      for i in range(51)])
        self.carona.status = Carona.Status.CONCLUIDA
        self.carona.save()
        for pessoa in (self.motorista, self.confirmado):
            self.client.force_login(pessoa)
            resposta = self.client.get(self.url)
            self.assertContains(resposta, 'Somente leitura')
            self.assertContains(resposta, 'class="fala ', count=51)
            self.assertNotContains(resposta, 'hx-post')
            self.assertNotContains(resposta, 'every 2s')
            self.assertContains(self.client.get(reverse('caronas:viagens')), 'Ver conversa')
            self.assertEqual(self.client.post(self.url, {'texto': 'Oi'}).status_code, 405)
            self.assertEqual(self.client.get(self.url, {'apos': 1}, **HTMX).headers['HX-Redirect'], self.url)
            self.assertEqual(self.client.post(self.url, {'texto': 'Oi'}, **HTMX).headers['HX-Redirect'], self.url)
        self.assertEqual(Mensagem.objects.count(), 51)
        self.client.force_login(self.pendente)
        self.assertRedirects(self.client.get(self.url), reverse('caronas:viagens'), fetch_redirect_response=False)

    def test_passageiro_que_cancela_a_reserva_perde_o_acesso(self):
        self.reserva.status = Reserva.Status.CANCELADA
        self.reserva.save()
        self.client.force_login(self.confirmado)
        self.assertRedirects(self.client.get(self.url), reverse('caronas:viagens'),
                             fetch_redirect_response=False)
        self.assertEqual(self.enviar(self.confirmado, texto='Oi').headers['HX-Redirect'],
                         reverse('caronas:viagens'))


class ValidacaoTests(ChatTestCase):
    def test_recusa_mensagem_vazia_longa_ou_com_anexo(self):
        casos = {
            'vazia': {'texto': '   '},
            'longa': {'texto': 'a' * 501},
            'anexo': {'texto': 'Oi', 'arquivo': SimpleUploadedFile('foto.png', b'x')},
        }
        for nome, dados in casos.items():
            with self.subTest(nome):
                self.assertEqual(self.enviar(self.motorista, **dados).status_code, 400)
        self.assertFalse(Mensagem.objects.exists())

    def test_aceita_500_caracteres(self):
        self.assertEqual(self.enviar(self.motorista, texto='a' * 500).status_code, 204)

    def test_apos_invalido_devolve_400(self):
        self.client.force_login(self.motorista)
        for valor in ('abc', '-1', str(2**63)):
            with self.subTest(valor):
                self.assertEqual(self.client.get(self.url, {'apos': valor}).status_code, 400)

    def test_apos_devolve_so_as_novas(self):
        self.enviar(self.motorista, texto='Primeira')
        primeira = Mensagem.objects.get()
        self.enviar(self.confirmado, texto='Segunda')
        resposta = self.client.get(self.url, {'apos': primeira.pk})
        self.assertContains(resposta, 'Segunda')
        self.assertNotContains(resposta, 'Primeira')
        ultima = Mensagem.objects.latest('pk').pk
        self.assertEqual(self.client.get(self.url, {'apos': ultima}).status_code, 204)


class AvisosTests(ChatTestCase):
    def avisos(self, usuario):
        self.client.force_login(usuario)
        return self.client.get(reverse('chat_avisos'), **HTMX)

    def test_indica_mensagem_nova_ate_abrir_o_chat(self):
        self.enviar(self.confirmado, texto='Já estou na praça')
        resposta = self.avisos(self.motorista)
        self.assertContains(resposta, f'id="aviso-chat-{self.carona.pk}"')
        self.assertContains(resposta, 'Novas mensagens')
        self.client.get(self.url)
        self.assertNotContains(self.avisos(self.motorista), 'Novas mensagens')

    def test_a_propria_mensagem_nao_conta_como_nova(self):
        self.enviar(self.motorista, texto='Saio às 7h')
        self.assertNotContains(self.avisos(self.motorista), 'Novas mensagens')
        self.assertContains(self.avisos(self.confirmado), 'Novas mensagens')

    def test_nao_mostra_caronas_de_quem_nao_esta_confirmado_nem_encerradas(self):
        self.enviar(self.motorista, texto='Saio às 7h')
        for usuario in (self.pendente, self.estranho):
            self.assertNotContains(self.avisos(usuario), 'aviso-chat-')
        Carona.objects.filter(pk=self.carona.pk).update(status=Carona.Status.CANCELADA)
        self.assertNotContains(self.avisos(self.confirmado), 'aviso-chat-')

    def test_minhas_viagens_faz_uma_requisicao_so_para_os_avisos(self):
        self.client.force_login(self.motorista)
        resposta = self.client.get(reverse('caronas:viagens'), {'aba': 'ofereci'})
        self.assertContains(resposta, f'id="aviso-chat-{self.carona.pk}"')
        self.assertContains(resposta, reverse('chat_avisos'), count=1)
        self.assertNotContains(resposta, '?aviso=1')


class TelaTests(ChatTestCase):
    def test_titulo_botao_e_avatar(self):
        self.enviar(self.confirmado, texto='Oi')
        self.client.force_login(self.motorista)
        resposta = self.client.get(self.url)
        self.assertContains(resposta, '<title>Chat da carona · BoraJunto')
        self.assertContains(resposta, 'aria-label="Enviar mensagem"')
        self.assertContains(resposta, 'chat/css/style.css')
