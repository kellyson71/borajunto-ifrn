from datetime import timedelta
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from avaliacoes.models import Avaliacao
from caronas.models import Carona, Reserva

from .models import Perfil


class IconeTests(TestCase):
    def renderizar(self, trecho):
        from django.template import Context, Template
        return Template('{% load icones %}' + trecho).render(Context())

    def test_renderiza_svg_inline_decorativo(self):
        html = self.renderizar("{% icone 'busca' %}")
        self.assertIn('<svg class="ic" width="18" height="18" aria-hidden="true"', html)
        self.assertIn('stroke="currentColor"', html)
        self.assertIn('<circle cx="11" cy="11" r="8"/>', html)

    def test_aceita_tamanho(self):
        self.assertIn('width="22" height="22"', self.renderizar("{% icone 'mais' 22 %}"))

    def test_todos_os_icones_usados_existem(self):
        import re
        from pathlib import Path
        raiz = Path(__file__).resolve().parent.parent
        usados = {nome for arquivo in raiz.glob('*/templates/**/*.html')
                  for nome in re.findall(r"\{% icone '([\w-]+)'", arquivo.read_text())}
        self.assertTrue(usados)
        for nome in usados:
            self.renderizar("{% icone '" + nome + "' %}")


class PerfilPublicoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.ana = User.objects.create_user('ana', first_name='Ana', last_name='Souza')
        cls.lucas = User.objects.create_user('lucas', first_name='Lucas', last_name='Almeida',
                                             email='lucas@escolar.ifrn.edu.br')
        Perfil.objects.create(usuario=cls.lucas, matricula='20231014040002',
                              curso='Informática', campus='PF')
        outro = User.objects.create_user('outro')
        amanha = timezone.localtime() + timedelta(days=1)

        def carona(**campos):
            dados = {'motorista': cls.lucas, 'origem': 'Pau dos Ferros', 'destino': 'Campus Mossoró',
                     'ponto_encontro': 'Praça da Matriz', 'data_hora': amanha, 'vagas': 3,
                     **campos}
            return Carona.objects.create(**dados)

        carona(origem='Próxima')
        carona(origem='Cancelada', status=Carona.Status.CANCELADA)
        concluida = carona(origem='Antiga', status=Carona.Status.CONCLUIDA,
                           data_hora=amanha - timedelta(days=5))
        Avaliacao.objects.create(carona=concluida, avaliador=cls.ana, avaliado=cls.lucas, nota=4)
        Avaliacao.objects.create(carona=concluida, avaliador=outro, avaliado=cls.lucas, nota=1,
                                 removida=True)  # RN21

    def setUp(self):
        self.client.force_login(self.ana)

    def url(self, usuario):
        return reverse('contas:perfil_publico', args=[usuario.pk])

    def test_exige_login(self):
        self.client.logout()
        resposta = self.client.get(self.url(self.lucas))
        self.assertRedirects(resposta, reverse('contas:entrar') + '?next=' + self.url(self.lucas))

    def test_mostra_dados_reputacao_e_proximas_caronas(self):  # RF25
        resposta = self.client.get(self.url(self.lucas))
        self.assertContains(resposta, '<h1>Lucas Almeida</h1>', html=True)
        self.assertContains(resposta, 'Informática · Campus PF')
        self.assertEqual(resposta.context['caronas'], 1)
        self.assertEqual(resposta.context['como_motorista'], 1)
        self.assertEqual(resposta.context['como_passageiro'], 0)
        self.assertEqual(resposta.context['ultima_carona'].origem, 'Antiga')
        self.assertEqual(resposta.context['avaliacoes_feitas'], 0)
        self.assertEqual(resposta.context['reputacao'], {'media': 4, 'quantidade': 1})
        origens = [c.origem for c in resposta.context['proximas']]
        self.assertEqual(origens, ['Próxima'])
        self.assertContains(resposta, 'Denunciar usuário')
        self.assertContains(resposta, reverse('denuncias:usuario', args=[self.lucas.pk]))

    def test_nao_mostra_email_nem_matricula(self):
        resposta = self.client.get(self.url(self.lucas))
        self.assertNotContains(resposta, 'lucas@escolar.ifrn.edu.br')
        self.assertNotContains(resposta, '20231014040002')

    def test_sem_avaliacoes(self):  # RN21
        resposta = self.client.get(self.url(get_user_model().objects.get(username='outro')))
        self.assertContains(resposta, 'sem avaliações')
        self.assertContains(resposta, 'nenhuma ainda')
        self.assertNotContains(resposta, 'Próximas caronas')  # sem caronas, a seção some

    def test_foto_do_suap_nao_aparece_para_os_outros(self):
        perfil = self.lucas.perfil
        perfil.foto_url = 'https://suap/lucas.jpg'
        perfil.apresentacao = 'Saio sempre pontualmente.'
        perfil.save()
        resposta = self.client.get(self.url(self.lucas))
        self.assertNotContains(resposta, 'https://suap/lucas.jpg')
        self.assertContains(resposta, 'Saio sempre pontualmente.')

        perfil.foto = b'jpeg'
        perfil.foto_atualizada_em = timezone.now()
        perfil.save()
        self.assertContains(self.client.get(self.url(self.lucas)), perfil.foto_enviada_url)

    def test_o_proprio_perfil_redireciona(self):
        resposta = self.client.get(self.url(self.ana))
        self.assertRedirects(resposta, reverse('contas:perfil'))

    def test_usuario_inexistente_ou_inativo(self):
        self.assertEqual(self.client.get(reverse('contas:perfil_publico', args=[9999])).status_code, 404)
        self.lucas.is_active = False
        self.lucas.save()
        self.assertEqual(self.client.get(self.url(self.lucas)).status_code, 404)


class EditarPerfilTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.ana = User.objects.create_user('ana', first_name='Ana', last_name='Souza')
        cls.lucas = User.objects.create_user('lucas', first_name='Lucas', last_name='Almeida')
        Perfil.objects.create(usuario=cls.ana, matricula='ana', foto_url='https://suap/ana.jpg')
        Perfil.objects.create(usuario=cls.lucas, matricula='lucas')

    def setUp(self):
        self.client.force_login(self.ana)

    def imagem(self, formato='PNG', tamanho=(600, 400), modo='RGBA'):
        arquivo = BytesIO()
        Image.new(modo, tamanho, (200, 30, 30, 255) if modo == 'RGBA' else (200, 30, 30)).save(arquivo, formato)
        return SimpleUploadedFile(f'foto.{formato.lower()}', arquivo.getvalue(), f'image/{formato.lower()}')

    def salvar(self, **dados):
        dados = {'apresentacao': '', 'receber_lembretes': 'on', **dados}
        return self.client.post('/perfil/editar/', dados)

    def test_tela_abre(self):
        resposta = self.client.get('/perfil/editar/')
        self.assertContains(resposta, 'Editar perfil')
        self.assertContains(resposta, 'enctype="multipart/form-data"')

    def test_salva_apresentacao_e_lembretes(self):
        resposta = self.salvar(apresentacao='Curto conversar na viagem.', receber_lembretes='')
        self.assertRedirects(resposta, '/perfil/')
        self.ana.perfil.refresh_from_db()
        self.assertEqual(self.ana.perfil.apresentacao, 'Curto conversar na viagem.')
        self.assertFalse(self.ana.perfil.receber_lembretes)
        self.assertContains(self.client.get('/perfil/'), 'Curto conversar na viagem.')

    def test_apresentacao_tem_limite(self):
        resposta = self.salvar(apresentacao='a' * 281)
        self.assertEqual(resposta.status_code, 200)
        self.ana.perfil.refresh_from_db()
        self.assertEqual(self.ana.perfil.apresentacao, '')

    def test_envia_foto_redimensionada(self):
        self.salvar(foto=self.imagem())
        self.ana.perfil.refresh_from_db()
        url = self.ana.perfil.foto_enviada_url
        self.assertTrue(url.startswith(f'/perfil/foto/{self.ana.pk}/?v='))
        resposta = self.client.get(url)
        self.assertEqual(resposta['Content-Type'], 'image/jpeg')
        self.assertIn('max-age', resposta['Cache-Control'])
        imagem = Image.open(BytesIO(resposta.content))
        self.assertEqual(imagem.size, (256, 256))
        self.assertEqual(imagem.format, 'JPEG')
        self.assertContains(self.client.get('/perfil/'), url)

    def test_remove_foto_e_volta_para_a_do_suap(self):
        self.salvar(foto=self.imagem())
        self.salvar(remover_foto='on')
        self.ana.perfil.refresh_from_db()
        self.assertIsNone(self.ana.perfil.foto)
        self.assertEqual(self.ana.perfil.foto_exibida_url, 'https://suap/ana.jpg')
        self.assertEqual(self.client.get(f'/perfil/foto/{self.ana.pk}/').status_code, 404)

    def test_recusa_arquivo_que_nao_e_imagem(self):
        resposta = self.salvar(foto=SimpleUploadedFile('foto.png', b'nada disso', 'image/png'))
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.context['form'].errors['foto'])

    def test_recusa_foto_grande(self):
        with mock.patch('contas.forms.LIMITE_FOTO', 10):
            resposta = self.salvar(foto=self.imagem('JPEG', modo='RGB'))
        self.assertContains(resposta, 'A foto pode ter no máximo 5 MB.')

    def test_recusa_imagem_corrompida_sem_erro_500(self):
        inteira = self.imagem('JPEG', modo='RGB').read()
        cortada = SimpleUploadedFile('foto.jpeg', inteira[:len(inteira) // 2], 'image/jpeg')
        resposta = self.salvar(foto=cortada)
        self.assertContains(resposta, 'Não foi possível ler essa imagem.')
        self.ana.perfil.refresh_from_db()
        self.assertIsNone(self.ana.perfil.foto)

    def test_recusa_formato_fora_da_lista(self):
        resposta = self.salvar(foto=self.imagem('TIFF', modo='RGB'))
        self.assertContains(resposta, 'Envie a foto em JPG, PNG ou WebP.')

    def test_recusa_foto_com_dimensoes_grandes(self):
        with mock.patch('contas.forms.LADO_MAXIMO_FOTO', 500):
            resposta = self.salvar(foto=self.imagem())
        self.assertContains(resposta, 'no máximo 500 pixels')

    def test_avatar_mostra_so_a_foto_enviada(self):
        carona = Carona.objects.create(motorista=self.ana, origem='Natal', destino='Parnamirim',
                                       ponto_encontro='Portão', vagas=2,
                                       data_hora=timezone.now() + timedelta(days=1))
        self.client.force_login(self.lucas)
        detalhe = self.client.get(f'/caronas/{carona.pk}/')
        self.assertNotContains(detalhe, 'https://suap/ana.jpg')
        self.assertContains(detalhe, '>AS</span>')

        self.client.force_login(self.ana)
        self.salvar(foto=self.imagem(), apresentacao='Saio sempre pontualmente.')
        self.ana.perfil.refresh_from_db()
        self.client.force_login(self.lucas)
        for url in (f'/caronas/{carona.pk}/', '/'):
            self.assertContains(self.client.get(url), self.ana.perfil.foto_enviada_url)
        self.assertContains(self.client.get(f'/caronas/{carona.pk}/'), 'Saio sempre pontualmente.')

    def test_explica_que_a_foto_do_suap_so_aparece_para_a_pessoa(self):
        resposta = self.client.get('/perfil/editar/')
        self.assertContains(resposta, 'A foto do SUAP só aparece para você.')

        self.client.force_login(self.lucas)
        resposta = self.client.get('/perfil/editar/')
        self.assertNotContains(resposta, 'A foto do SUAP só aparece para você.')

    def test_foto_exige_login(self):
        self.salvar(foto=self.imagem())
        self.client.logout()
        resposta = self.client.get(f'/perfil/foto/{self.ana.pk}/')
        self.assertEqual(resposta.status_code, 302)


class DadosDaContaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.ana = User.objects.create_user('20260001', first_name='Ana', email='ana@example.org')
        Perfil.objects.create(usuario=cls.ana, matricula='20260001', curso='Informática', campus='PF')
        cls.lia = User.objects.create_user('20260002', email='lia@example.org')

    def test_paginas_exigem_login(self):
        for nome in ('dados_suap', 'privacidade'):
            url = reverse('contas:' + nome)
            self.assertRedirects(self.client.get(url), reverse('contas:entrar') + '?next=' + url)

    def test_perfil_abre_apenas_os_proprios_dados(self):
        self.client.force_login(self.ana)
        perfil = self.client.get(reverse('contas:perfil'))
        self.assertNotContains(perfil, 'Em breve')
        for nome in ('dados_suap', 'privacidade'):
            self.assertContains(perfil, reverse('contas:' + nome))
        resposta = self.client.get(reverse('contas:dados_suap'), {'pk': self.lia.pk})
        for valor in ('Ana', '20260001', 'Informática', 'PF', 'ana@example.org'):
            self.assertContains(resposta, valor)
        self.assertNotContains(resposta, 'lia@example.org')
        self.assertIn('no-store', resposta['Cache-Control'])

    def test_conta_sem_perfil_e_sem_nome(self):
        self.client.force_login(self.lia)
        self.assertContains(self.client.get(reverse('contas:dados_suap')), 'ainda não tem dados')
        self.client.force_login(self.ana)
        publico = self.client.get(reverse('contas:perfil_publico', args=[self.lia.pk]))
        self.assertNotContains(publico, self.lia.username)

    def test_contato_so_para_participantes_confirmados_de_carona_aberta(self):
        motorista = get_user_model().objects.create_user('motorista')
        carona = Carona.objects.create(motorista=motorista, origem='Rodoviária', destino='IFRN',
                                       ponto_encontro='Portão', vagas=3,
                                       data_hora=timezone.now() + timedelta(days=1))
        Reserva.objects.create(carona=carona, passageiro=self.lia, status=Reserva.Status.ACEITA)
        reserva = Reserva.objects.create(carona=carona, passageiro=self.ana)
        url = reverse('contas:privacidade')
        self.client.force_login(self.ana)
        self.assertNotContains(self.client.get(url), 'Rodoviária')
        reserva.status = Reserva.Status.ACEITA
        reserva.save()
        self.assertContains(self.client.get(url), 'Rodoviária')
        self.client.force_login(motorista)
        self.assertContains(self.client.get(url), 'Rodoviária', count=1)
        for status in (Carona.Status.CONCLUIDA, Carona.Status.CANCELADA):
            carona.status = status
            carona.save()
            self.assertNotContains(self.client.get(url), 'Rodoviária')
