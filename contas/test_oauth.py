from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import suapy
from django.test import TestCase, override_settings

from .models import Perfil


@override_settings(SUAP_CLIENT_ID='app', SUAP_CLIENT_SECRET='teste',
                   SUAP_REDIRECT_URI='https://testserver/entrar/suap/retorno/')
class LoginTests(TestCase):
    def setUp(self):
        self.perfil = SimpleNamespace(
            nome='Ana Silva', matricula='123', campus='Natal', foto='', email='',
            aluno_ativo=True, vinculo_aluno_ativo=SimpleNamespace(curso='Informática'))

    def iniciar(self, destino='/perfil/'):
        resposta = self.client.post('/entrar/', {'aceite': 'sim', 'next': destino})
        url = urlsplit(resposta.url)
        self.assertEqual(url.path, '/o/authorize/')
        params = parse_qs(url.query)
        self.assertEqual(params['code_challenge_method'], ['S256'])
        return params['state'][0]

    def retornar(self, state, **params):
        return self.client.get('/entrar/suap/retorno/', {'state': state, **params})

    @patch('suapy.Suap.obter_perfil')
    @patch('suapy.Suap.login_oauth')
    def test_login_e_retorno_unico(self, login, obter):
        obter.return_value = self.perfil
        state = self.iniciar()
        self.assertEqual(self.retornar(state, code='ok').url, '/perfil/')
        self.assertIsNotNone(Perfil.objects.get().termos_aceitos_em)
        self.assertNotIn('oauth', self.client.session)
        self.retornar(state, code='ok')
        login.assert_called_once()

    @patch('suapy.Suap.login_oauth')
    def test_estado_invalido_e_cancelamento(self, login):
        self.iniciar()
        self.retornar('outro', code='ok')
        resposta = self.retornar(self.iniciar(), error='access_denied')
        self.assertNotIn('alternativa', resposta.url)
        login.assert_not_called()

    @patch('suapy.Suap.login_oauth', side_effect=suapy.SuapError())
    def test_falha_tecnica(self, login):
        resposta = self.retornar(self.iniciar(), code='ok')
        self.assertIn('alternativa=1', resposta.url)
        self.assertNotIn('_auth_user_id', self.client.session)

    @patch('suapy.autenticar')
    def test_aceite_obrigatorio(self, autenticar):
        for metodo in ['jwt', 'oauth']:
            resposta = self.client.post('/entrar/', {
                'metodo': metodo, 'username': '123', 'password': 'teste'})
            self.assertContains(resposta, 'Aceite os termos')
        autenticar.assert_not_called()
        self.assertNotIn('oauth', self.client.session)

    @override_settings(SUAP_CLIENT_SECRET='')
    @patch('suapy.autenticar')
    def test_alternativa(self, autenticar):
        autenticar.return_value = self.perfil
        self.assertContains(self.client.get('/entrar/'), 'Entrada alternativa')
        resposta = self.client.post('/entrar/', {
            'metodo': 'jwt', 'username': '123', 'password': 'teste',
            'aceite': 'sim', 'next': 'https://example.org/'})
        self.assertEqual(resposta.url, '/')
        self.assertIsNotNone(Perfil.objects.get().termos_aceitos_em)

    @patch('suapy.Suap.obter_perfil')
    @patch('suapy.Suap.login_oauth')
    def test_vinculo_inativo(self, login, obter):
        self.perfil.aluno_ativo = False
        obter.return_value = self.perfil
        self.retornar(self.iniciar(), code='ok')
        self.assertFalse(Perfil.objects.exists())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_entrada_principal_e_termos(self):
        resposta = self.client.get('/entrar/')
        self.assertContains(resposta, 'Continuar no SUAP')
        self.assertNotContains(resposta, 'name="password"')
        self.assertContains(resposta, 'href="/termos/"')
        self.assertContains(self.client.get('/termos/'), 'Quem vê seus dados')

    @patch('suapy.Suap.login_oauth')
    def test_tentativa_expirada(self, login):
        state = self.iniciar()
        with patch('suapy.web.time') as relogio:
            relogio.time.return_value = 10**12
            resposta = self.retornar(state, code='ok')
        self.assertRedirects(resposta, '/entrar/')
        login.assert_not_called()
        self.assertNotIn('oauth', self.client.session)

    @override_settings(SUAP_REDIRECT_URI=None)
    def test_retorno_https_do_proprio_site(self):
        resposta = self.client.post('/entrar/', {'aceite': 'sim'}, secure=True)
        params = parse_qs(urlsplit(resposta.url).query)
        self.assertEqual(params['redirect_uri'], ['https://testserver/entrar/suap/retorno/'])
        self.assertNotIn('client_secret', params)
        self.assertNotIn('code_verifier', params)

    @patch('suapy.Suap.login_oauth')
    def test_nova_tentativa_invalida_anterior(self, login):
        antigo = self.iniciar()
        self.iniciar()
        resposta = self.retornar(antigo, code='ok')
        self.assertRedirects(resposta, '/entrar/')
        login.assert_not_called()

    @patch('suapy.Suap.obter_perfil')
    @patch('suapy.Suap.login_oauth')
    def test_destino_externo_e_credenciais(self, login, obter):
        obter.return_value = self.perfil
        resposta = self.retornar(self.iniciar('https://example.org/'), code='ok')
        self.assertEqual(resposta.url, '/')
        self.assertEqual(login.call_args.kwargs['redirect_uri'],
                         'https://testserver/entrar/suap/retorno/')
        self.assertTrue(login.call_args.kwargs['code_verifier'])
        self.assertNotIn('oauth', self.client.session)

    def test_falha_do_provedor_preserva_destino(self):
        resposta = self.retornar(self.iniciar(), error='temporarily_unavailable')
        params = parse_qs(urlsplit(resposta.url).query)
        self.assertEqual(params, {'next': ['/perfil/'], 'alternativa': ['1']})

    @patch('requests.Session.request')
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
        inicio = self.client.post('/entrar/', {'aceite': 'sim', 'next': '/perfil/'})
        params = parse_qs(urlsplit(inicio.url).query)
        retorno = self.retornar(params['state'][0], code='codigo')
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
