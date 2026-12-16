from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from suapy import SuapAuthError, SuapError

from avaliacoes.models import Avaliacao
from caronas.models import Carona, Reserva
from notificacoes.models import Notificacao

from .backends import SuapBackend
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

    def test_foto_do_suap_segue_a_preferencia(self):
        perfil = self.lucas.perfil
        perfil.foto_url = 'https://suap/lucas.jpg'
        perfil.apresentacao = 'Saio sempre pontualmente.'
        perfil.save()
        resposta = self.client.get(self.url(self.lucas))
        self.assertContains(resposta, 'https://suap/lucas.jpg')
        self.assertContains(resposta, 'Saio sempre pontualmente.')

        perfil.mostrar_foto_suap = False
        perfil.save()
        self.assertNotContains(self.client.get(self.url(self.lucas)), 'https://suap/lucas.jpg')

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
        dados = {'apresentacao': '', 'receber_lembretes': 'on', 'mostrar_foto_suap': 'on', **dados}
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

    def test_foto_do_suap_aparece_por_padrao_e_pode_ser_desligada(self):
        self.assertTrue(self.ana.perfil.mostrar_foto_suap)
        self.assertContains(self.client.get('/perfil/'), 'https://suap/ana.jpg')
        self.salvar(mostrar_foto_suap='')
        self.ana.perfil.refresh_from_db()
        self.assertFalse(self.ana.perfil.mostrar_foto_suap)
        self.assertEqual(self.ana.perfil.foto_exibida_url, '')
        self.assertNotContains(self.client.get('/perfil/'), 'https://suap/ana.jpg')

    def test_foto_enviada_continua_mesmo_sem_a_do_suap(self):
        self.salvar(foto=self.imagem(), mostrar_foto_suap='')
        self.ana.perfil.refresh_from_db()
        self.assertIn(reverse('contas:foto', args=[self.ana.pk]), self.ana.perfil.foto_exibida_url)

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

    def test_aceita_jpg_do_iphone_com_imagens_extras(self):
        arquivo = BytesIO()
        foto = Image.new('RGB', (800, 600), (200, 30, 30))
        foto.save(arquivo, 'MPO', save_all=True, append_images=[foto.resize((200, 150))])
        resposta = self.salvar(foto=SimpleUploadedFile('IMG_1234.JPG', arquivo.getvalue(), 'image/jpeg'))
        self.assertRedirects(resposta, '/perfil/')
        self.ana.perfil.refresh_from_db()
        imagem = Image.open(BytesIO(bytes(self.ana.perfil.foto)))
        self.assertEqual((imagem.format, imagem.size), ('JPEG', (256, 256)))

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

    def test_avatar_usa_a_foto_do_suap_ate_ser_desligada(self):
        carona = Carona.objects.create(motorista=self.ana, origem='Natal', destino='Parnamirim',
                                       ponto_encontro='Portão', vagas=2,
                                       data_hora=timezone.now() + timedelta(days=1))
        self.client.force_login(self.lucas)
        detalhe = self.client.get(f'/caronas/{carona.pk}/')
        self.assertContains(detalhe, 'https://suap/ana.jpg')

        Perfil.objects.filter(usuario=self.ana).update(mostrar_foto_suap=False)
        detalhe = self.client.get(f'/caronas/{carona.pk}/')
        self.assertNotContains(detalhe, 'https://suap/ana.jpg')
        self.assertContains(detalhe, '>AS</span>')
        Perfil.objects.filter(usuario=self.ana).update(mostrar_foto_suap=True)

        self.client.force_login(self.ana)
        self.salvar(foto=self.imagem(), apresentacao='Saio sempre pontualmente.')
        self.ana.perfil.refresh_from_db()
        self.client.force_login(self.lucas)
        for url in (f'/caronas/{carona.pk}/', '/'):
            self.assertContains(self.client.get(url), self.ana.perfil.foto_enviada_url)
        self.assertContains(self.client.get(f'/caronas/{carona.pk}/'), 'Saio sempre pontualmente.')

    def test_previa_da_edicao_respeita_a_preferencia_do_suap(self):
        resposta = self.client.get('/perfil/editar/')
        self.assertContains(resposta, 'src="https://suap/ana.jpg"')
        self.assertNotContains(resposta, 'Remover foto personalizada')
        self.salvar(mostrar_foto_suap='')
        self.assertNotContains(self.client.get('/perfil/editar/'), 'src="https://suap/ana.jpg"')

    def test_edicao_prioriza_foto_enviada_e_oferece_remocao(self):
        self.salvar(foto=self.imagem())
        self.ana.perfil.refresh_from_db()
        resposta = self.client.get('/perfil/editar/')
        self.assertContains(resposta, f'src="{self.ana.perfil.foto_enviada_url}"')
        self.assertContains(resposta, 'Remover foto personalizada')
        self.assertNotContains(resposta, 'type="checkbox" name="remover_foto"')

    def test_foto_exige_login(self):
        self.salvar(foto=self.imagem())
        self.client.logout()
        resposta = self.client.get(f'/perfil/foto/{self.ana.pk}/')
        self.assertEqual(resposta.status_code, 302)


@override_settings(SUAP_CLIENT_ID='teste', SUAP_CLIENT_SECRET='teste', SUAP_REDIRECT_URI='https://testserver/entrar/suap/retorno/')
class OAuthTests(TestCase):
    def setUp(self):
        self.entrada = reverse('contas:entrar')
        self.retorno = reverse('contas:retorno')
        self.destino = reverse('contas:perfil')
        self.aluno = SimpleNamespace(
            aluno_ativo=True, matricula='20260001', nome='Ana Silva', email='ana@example.org',
            campus='PF', foto='', maior_de_idade=True, meses_ate_18=None,
            vinculo_aluno_ativo=SimpleNamespace(curso='Informática'),
        )
        self.login = self.enterContext(mock.patch('suapy.Suap.login_oauth'))
        self.enterContext(mock.patch('suapy.Suap.obter_perfil', return_value=self.aluno))

    def iniciar(self, destino=None):
        resposta = self.client.post(self.entrada, {'next': destino or self.destino, 'aceite': 'sim'})
        url = urlsplit(resposta.url)
        self.assertEqual(url.path, '/o/authorize/')
        parametros = parse_qs(url.query)
        self.assertEqual(parametros['code_challenge_method'], ['S256'])
        return parametros['state'][0]

    def retornar(self, state, **params):
        return self.client.get(self.retorno, {'state': state, **params})

    def test_retorno_sem_tentativa(self):
        self.assertRedirects(self.client.get(self.retorno), self.entrada)
        self.login.assert_not_called()

    def test_sucesso_respeita_destino_e_consumo_da_tentativa(self):
        estado = self.iniciar()
        resposta = self.retornar(estado, code='teste')
        self.retornar(estado, code='teste')
        self.login.assert_called_once()
        self.assertRedirects(resposta, self.destino)
        self.assertNotIn('oauth', self.client.session)
        self.assertEqual(self.client.session['_auth_user_id'], str(Perfil.objects.get().usuario_id))
        self.assertIn('no-store', resposta['Cache-Control'])

    def test_nao_redireciona_para_dominio_externo(self):
        estado = self.iniciar('https://example.org/')
        self.assertRedirects(self.retornar(estado, code='ok'), reverse('contas:inicio'))

    def test_cancelamento_libera_formulario_e_preserva_destino(self):
        url = self.retornar(self.iniciar(), error='access_denied').url
        self.assertContains(self.client.get(url), 'id="id_password"')
        self.assertNotIn('oauth', self.client.session)
        with mock.patch('contas.backends.suapy.autenticar', return_value=self.aluno):
            resposta = self.client.post(url, {
                'aceite': 'sim',
                'username': self.aluno.matricula, 'password': 'teste', 'next': self.destino,
            })
        self.assertRedirects(resposta, self.destino)
        self.assertNotIn('falha_oauth', self.client.session)

    @override_settings(SUAP_REDIRECT_URI='invalido')
    def test_falha_ao_iniciar_libera_formulario(self):
        resposta = self.client.post(self.entrada, {'aceite': 'sim'}, follow=True)
        self.assertContains(resposta, 'id="id_password"')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_menor_nao_cria_conta_por_oauth_nem_por_senha(self):
        self.aluno.maior_de_idade = False
        self.aluno.meses_ate_18 = 14
        resposta = self.retornar(self.iniciar(), code='ok')
        self.assertTemplateUsed(resposta, 'contas/idade.html')
        self.assertContains(resposta, '1 ano e 2 meses')
        self.assertEqual(resposta['Referrer-Policy'], 'no-referrer')
        self.assertIn('no-store', resposta['Cache-Control'])
        self.assertNotIn('meses_ate_18', self.client.session)
        self.assertNotIn('falha_oauth', self.client.session)
        self.aluno.meses_ate_18 = 0
        with self.settings(SUAP_CLIENT_ID=''), mock.patch('contas.backends.suapy.autenticar', return_value=self.aluno):
            resposta = self.client.post(self.entrada, {
                'username': self.aluno.matricula, 'password': 'teste', 'aceite': 'sim',
            }, follow=True)
        self.assertContains(resposta, 'Falta menos de um mês')
        self.assertIn('no-store', resposta['Cache-Control'])
        self.assertNotIn('meses_ate_18', self.client.session)
        self.assertNotContains(resposta, 'name="password"')
        self.assertFalse(get_user_model().objects.exists())
        self.assertFalse(Perfil.objects.exists())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_idade_desconhecida_nao_bloqueia(self):
        self.aluno.maior_de_idade = None
        self.assertRedirects(self.retornar(self.iniciar(), code='ok'), self.destino)
        self.assertIsNone(Perfil.objects.get().maior_de_idade)

    def test_novo_login_atualiza_maioridade_e_bloqueia_sessao_anterior(self):
        self.retornar(self.iniciar(), code='ok')
        self.assertIs(Perfil.objects.get().maior_de_idade, True)
        anterior = self.client
        self.client = self.client_class()
        self.aluno.maior_de_idade = False
        self.assertTemplateUsed(self.retornar(self.iniciar(), code='ok'), 'contas/idade.html')
        self.assertIs(Perfil.objects.get().maior_de_idade, False)
        self.assertEqual(anterior.get(self.destino).status_code, 302)
        self.aluno.maior_de_idade = True
        self.assertRedirects(self.retornar(self.iniciar(), code='ok'), self.destino)
        self.assertIs(Perfil.objects.get().maior_de_idade, True)

    def test_sem_vinculo(self):
        self.aluno.aluno_ativo = False
        resposta = self.client.get(self.retornar(self.iniciar(), code='ok').url)
        self.assertContains(resposta, 'não tem vínculo de aluno ativo')
        self.assertFalse(Perfil.objects.exists())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_bloqueios_nos_dois_fluxos(self):
        for campos, motivo in [
            ({'is_active': False}, 'Procure a administração'),
            ({'is_staff': True}, 'Use o painel de administração'),
            ({'is_superuser': True}, 'Use o painel de administração'),
            ({}, 'Sua conta está suspensa até'),
        ]:
            with self.subTest(campos=campos):
                self.aluno.matricula += '1'
                usuario = get_user_model().objects.create_user(self.aluno.matricula, **campos)
                if not campos:
                    Perfil.objects.create(usuario=usuario, matricula=self.aluno.matricula,
                                          suspensa_ate=timezone.now() + timedelta(days=1))
                resposta = self.client.get(self.retornar(self.iniciar(), code='ok').url)
                self.assertContains(resposta, motivo)
                self.assertNotIn('_auth_user_id', self.client.session)
                with self.settings(SUAP_CLIENT_ID=''), mock.patch(
                    'contas.backends.suapy.autenticar', return_value=self.aluno
                ):
                    resposta = self.client.post(self.entrada, {
                        'aceite': 'sim',
                        'username': usuario.username, 'password': 'teste',
                    })
                self.assertContains(resposta, motivo)
                self.assertNotIn('_auth_user_id', self.client.session)
                usuario.refresh_from_db()
                self.assertEqual(usuario.email, '')

    def test_falha_tecnica(self):
        self.login.side_effect = SuapError()
        resposta = self.retornar(self.iniciar(), code='ok')
        self.assertContains(self.client.get(resposta.url), 'name="password"')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_estado_invalido_ou_substituido(self):
        antigo = self.iniciar()
        for estado in ('outro', antigo):
            self.iniciar()
            resposta = self.retornar(estado, code='ok')
            self.assertContains(self.client.get(resposta.url), 'name="password"')
        self.login.assert_not_called()

    def test_tentativa_expirada(self):
        estado = self.iniciar()
        with mock.patch('suapy.web.time') as relogio:
            relogio.time.return_value = 10**12
            resposta = self.retornar(estado, code='ok')
        self.assertContains(self.client.get(resposta.url), 'name="password"')
        self.login.assert_not_called()

    @override_settings(SUAP_REDIRECT_URI=None)
    def test_retorno_https_do_proprio_site(self):
        resposta = self.client.post(self.entrada, {'aceite': 'sim'}, secure=True)
        params = parse_qs(urlsplit(resposta.url).query)
        self.assertEqual(params['redirect_uri'], ['https://testserver/entrar/suap/retorno/'])
        self.assertNotIn('client_secret', params)
        self.assertNotIn('code_verifier', params)

    def test_entrada_principal_e_termos(self):
        resposta = self.client.get(self.entrada)
        self.assertNotContains(resposta, 'name="password"')
        self.assertContains(resposta, 'Entrar com o SUAP')
        self.assertContains(self.client.get(reverse('contas:termos')), 'Entrar com o SUAP')

    def test_falha_do_provedor_preserva_destino(self):
        resposta = self.retornar(self.iniciar(), error='temporarily_unavailable')
        self.assertEqual(parse_qs(urlsplit(resposta.url).query),
                         {'next': [self.destino], 'matricula': ['1']})


@override_settings(SUAP_CLIENT_ID='teste', SUAP_CLIENT_SECRET='teste',
                   SUAP_REDIRECT_URI='https://testserver/entrar/suap/retorno/')
class IntegracaoSuapyTests(TestCase):
    @mock.patch('requests.Session.request')
    def test_integracao_http_suapy(self, enviar):
        from base64 import urlsafe_b64encode
        from hashlib import sha256
        from unittest.mock import Mock

        def resposta(dados):
            return Mock(status_code=200, json=Mock(return_value=dados))

        enviar.side_effect = [
            resposta({'token_type': 'Bearer', 'access_token': 'token-teste',
                      'refresh_token': 'refresh-teste'}),
            resposta({'identificacao': '123', 'nome_usual': 'Ana Silva', 'campus': 'Natal'}),
            resposta([{'tipo': 'Aluno', 'detalhamento': {
                'ativo': True, 'curso': 'Informática'}}]),
        ]
        inicio = self.client.post('/entrar/', {'next': '/perfil/', 'aceite': 'sim'})
        params = parse_qs(urlsplit(inicio.url).query)
        retorno = self.client.get(reverse('contas:retorno'), {'state': params['state'][0], 'code': 'codigo'})
        self.assertEqual(retorno.url, '/perfil/')
        troca, identificacao, vinculos = enviar.call_args_list
        self.assertEqual(urlsplit(troca.args[1]).path, '/o/token/')
        self.assertEqual(urlsplit(identificacao.args[1]).path, '/api/rh/eu/')
        self.assertEqual(urlsplit(vinculos.args[1]).path, '/api/rh/meus-vinculos/')
        dados = troca.kwargs['data']
        self.assertEqual(dados['redirect_uri'], params['redirect_uri'][0])
        digest = sha256(dados['code_verifier'].encode()).digest()
        self.assertEqual(urlsafe_b64encode(digest).decode().rstrip('='),
                         params['code_challenge'][0])
        self.assertEqual(Perfil.objects.get().curso, 'Informática')
        self.assertIn('_auth_user_id', self.client.session)
        for segredo in ('token-teste', 'refresh-teste', dados['code_verifier']):
            self.assertNotIn(segredo, str(dict(self.client.session)))


@override_settings(
    SUAP_CLIENT_ID='', SUAP_CLIENT_SECRET='',
    AUTHENTICATION_BACKENDS=['django.contrib.auth.backends.ModelBackend'],
)
class AcessoPorIdadeTests(TestCase):
    def test_login_com_conta_temporaria_do_django(self):
        from secrets import token_hex

        senha = token_hex(16)
        usuario = get_user_model().objects.create_user(username=token_hex(6), password=senha)
        perfil = Perfil.objects.create(usuario=usuario, matricula=usuario.username, maior_de_idade=False)
        dados = {'username': usuario.username, 'password': senha, 'aceite': 'sim'}
        entrada = reverse('contas:entrar')
        resposta = self.client.post(entrada, dados, follow=True)
        self.assertTemplateUsed(resposta, 'contas/idade.html')
        self.assertContains(resposta, 'Volte quando fizer 18.')
        self.assertNotIn('_auth_user_id', self.client.session)
        for pagina in ('contas:inicio', 'caronas:oferecer', 'caronas:viagens'):
            self.assertEqual(self.client.get(reverse(pagina)).status_code, 302)

        perfil.maior_de_idade = True
        perfil.save(update_fields=['maior_de_idade'])
        self.assertRedirects(self.client.post(entrada, dados), reverse('contas:inicio'))
        self.assertEqual(self.client.session['_auth_user_id'], str(usuario.pk))


class LoginPorSenhaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.aluno = User.objects.create_user('20231014040009', password='senha-local')
        cls.admin = User.objects.create_superuser('admin', password='senha-admin')

    @override_settings(SUAP_CLIENT_ID='', SUAP_CLIENT_SECRET='')
    def test_tela_de_estudantes_nao_aceita_senha_local(self):
        with mock.patch('contas.backends.suapy.autenticar', side_effect=SuapAuthError('recusado')):
            for usuario, senha in ((self.aluno.username, 'senha-local'), ('admin', 'senha-admin')):
                with self.subTest(usuario=usuario):
                    self.client.post(reverse('contas:entrar'), {'username': usuario, 'password': senha, 'aceite': 'sim'})
                    self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_continua_entrando_com_senha(self):
        resposta = self.client.post(reverse('admin:login'), {
            'username': 'admin', 'password': 'senha-admin', 'next': reverse('admin:index'),
        })
        self.assertRedirects(resposta, reverse('admin:index'))
        self.assertEqual(self.client.session['_auth_user_id'], str(self.admin.pk))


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


class AcessibilidadeTests(TestCase):
    def test_exige_login(self):
        url = reverse('contas:acessibilidade')
        self.assertRedirects(self.client.get(url), reverse('contas:entrar') + '?next=' + url)

    def test_perfil_leva_para_as_opcoes_de_acessibilidade(self):
        usuario = get_user_model().objects.create_user('20260009')
        self.client.force_login(usuario)
        self.assertContains(self.client.get(reverse('contas:perfil')), reverse('contas:acessibilidade'))
        resposta = self.client.get(reverse('contas:acessibilidade'))
        for opcao in ('name="texto"', 'name="contraste"', 'name="movimento"', 'name="links"',
                      'name="foco"', 'name="espacamento"', 'name="fonte"'):
            self.assertContains(resposta, opcao)

    def test_todas_as_telas_carregam_as_preferencias(self):
        resposta = self.client.get(reverse('contas:entrar'))
        self.assertContains(resposta, 'contas/js/acessibilidade.js')
        self.assertContains(resposta, 'contas/css/acessibilidade.css')


class AceiteDosTermosTests(TestCase):
    def test_login_exige_aceitar_os_termos(self):
        with mock.patch('contas.backends.suapy.autenticar') as autenticar:
            resposta = self.client.post(reverse('contas:entrar'), {'username': '20260001', 'password': 'x'})
        autenticar.assert_not_called()
        self.assertContains(resposta, 'Aceite os termos para entrar.')
        self.assertContains(resposta, 'value="20260001"')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_tela_de_entrar_tem_a_caixa_e_o_link_dos_termos(self):
        resposta = self.client.get(reverse('contas:entrar'))
        self.assertContains(resposta, 'name="aceite"')
        self.assertContains(resposta, reverse('contas:termos'))


class MenorPerdeAsCaronasTests(TestCase):
    def test_caronas_e_reservas_abertas_sao_canceladas(self):
        usuarios = get_user_model().objects
        menor, motorista, passageiro = [usuarios.create_user(f'2023101404000{i}') for i in range(3)]
        Perfil.objects.create(usuario=menor)
        amanha = timezone.now() + timedelta(days=1)
        oferecida = Carona.objects.create(motorista=menor, origem='Rua A', destino='Campus',
                                          ponto_encontro='Praça', data_hora=amanha, vagas=3)
        oferecida.reservas.create(passageiro=passageiro, status=Reserva.Status.ACEITA)
        pedida = Carona.objects.create(motorista=motorista, origem='Rua B', destino='Campus',
                                       ponto_encontro='Praça', data_hora=amanha, vagas=3)
        reserva = pedida.reservas.create(passageiro=menor, status=Reserva.Status.ACEITA)

        SuapBackend().validar_perfil(None, SimpleNamespace(
            matricula=menor.username, maior_de_idade=False, meses_ate_18=5))

        oferecida.refresh_from_db()
        reserva.refresh_from_db()
        self.assertEqual(oferecida.status, Carona.Status.CANCELADA)
        self.assertEqual(reserva.status, Reserva.Status.CANCELADA)
        self.assertTrue(passageiro.notificacoes.filter(tipo='cancelamento').exists())
        self.assertTrue(motorista.notificacoes.filter(tipo='cancelamento').exists())
        self.assertNotIn('idade', ''.join(Notificacao.objects.values_list('mensagem', flat=True)))
