from datetime import datetime, timedelta
from decimal import Decimal
from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import rotas
from contas.models import Perfil
from notificacoes.models import Notificacao

from .models import Carona, Reserva

AMANHA = timezone.localtime() + timedelta(days=1)

TRAJETO = {
    'origem': 'Centro, Pau dos Ferros - RN',
    'destino': 'IFRN Campus Pau dos Ferros',
    'ponto_encontro': 'Praça da Matriz',
    'data': AMANHA.strftime('%Y-%m-%d'),
    'horario': '07:30',
}

COORDENADAS = {
    'origem_lat': '-6.110000',
    'origem_lng': '-38.200000',
    'destino_lat': '-6.090000',
    'destino_lng': '-38.290000',
    'ponto_encontro_lat': '-6.112345',
    'ponto_encontro_lng': '-38.204567',
}

ROTA_DE_EXEMPLO = rotas.Rota(13039, 1282, 'abc123')


class PublicarCaronaTestCase(TestCase):
    def setUp(self):
        self.motorista = get_user_model().objects.create_user('20231014040001')
        self.client.force_login(self.motorista)

    def enviar_passo_1(self, dados):
        return self.client.post(reverse('caronas:oferecer'), {'vagas': 3, **dados})

    def enviar_passo_2(self):
        return self.client.post(reverse('caronas:oferecer_vagas'), {'vagas': 3, 'observacoes': ''})


@override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
class PublicarComRotaTests(PublicarCaronaTestCase):
    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_reutiliza_rascunho_so_com_as_mesmas_coordenadas(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)
        self.enviar_passo_1(TRAJETO | COORDENADAS | {'horario': '08:20'})
        self.assertEqual(calcular.call_count, 1)
        self.enviar_passo_1(TRAJETO | COORDENADAS | {'ponto_encontro_lat': '-6.113000'})
        self.assertEqual(calcular.call_count, 2)


    @mock.patch('caronas.rotas.calcular')
    def test_rejeita_coordenadas_fora_do_intervalo(self, calcular):
        resposta = self.enviar_passo_1(TRAJETO | COORDENADAS | {
            'origem_lat': '91', 'destino_lng': '-181',
        })
        self.assertTrue(resposta.context['form'].errors['origem_lat'])
        self.assertTrue(resposta.context['form'].errors['destino_lng'])
        calcular.assert_not_called()

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_publica_com_coordenadas_distancia_e_duracao(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)
        self.enviar_passo_2()

        carona = Carona.objects.get()
        self.assertEqual(carona.origem_lat, Decimal('-6.110000'))
        self.assertEqual(carona.destino_lng, Decimal('-38.290000'))
        self.assertEqual(carona.ponto_encontro_lat, Decimal('-6.112345'))
        self.assertEqual(carona.distancia_metros, 13039)
        self.assertEqual(carona.duracao_segundos, 1282)
        self.assertEqual(carona.rota_polyline, 'abc123')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_ponto_de_encontro_entra_como_parada(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        origem, destino, parada = calcular.call_args.args
        self.assertEqual(origem, (Decimal('-6.110000'), Decimal('-38.200000')))
        self.assertEqual(destino, (Decimal('-6.090000'), Decimal('-38.290000')))
        self.assertEqual(parada, (Decimal('-6.112345'), Decimal('-38.204567')))

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_passo_2_mostra_distancia_e_duracao_antes_de_publicar(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertContains(resposta, '13,0 km')
        self.assertContains(resposta, '21 min')
        self.assertContains(resposta, '07:30 → <strong>07:51</strong>')
        self.assertFalse(Carona.objects.exists())

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_passo_2_so_resume_as_vagas_escolhidas_no_passo_1(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertNotContains(resposta, 'Uma vaga a mais')
        self.assertContains(resposta, 'type="hidden" name="vagas"')
        self.assertContains(resposta, 'class="alterar"')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_passo_2_mostra_o_mapa_da_rota(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertContains(resposta, 'id="mapa-rota"')
        self.assertContains(resposta, 'caronas/js/mapa_rota.js')
        self.assertEqual(resposta.context['mapa']['polyline'], 'abc123')
        self.assertEqual(resposta.context['mapa']['ponto_encontro'], {'lat': -6.112345, 'lng': -38.204567})

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_alterar_os_locais_volta_com_tudo_preenchido(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertContains(resposta, 'value="Praça da Matriz"')
        self.assertContains(resposta, 'value="-6.112345"')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_arredonda_coordenadas_para_seis_casas(self, calcular):
        dados = TRAJETO | COORDENADAS
        dados['origem_lat'] = '-6.1100004999'

        self.enviar_passo_1(dados)
        self.enviar_passo_2()

        self.assertEqual(Carona.objects.get().origem_lat, Decimal('-6.110000'))

    @mock.patch('caronas.rotas.calcular')
    def test_exige_marcar_o_local_no_mapa(self, calcular):
        dados = TRAJETO | COORDENADAS
        dados['destino_lat'] = ''
        dados['destino_lng'] = ''

        resposta = self.enviar_passo_1(dados)

        self.assertFormError(resposta.context['form'], 'destino',
                             'Marque no mapa onde fica esse local (ícone ao lado).')
        calcular.assert_not_called()

    @mock.patch('caronas.rotas.calcular', side_effect=rotas.MapsIndisponivel('Maps fora do ar.'))
    def test_falha_do_maps_nao_avanca_e_mantem_os_dados(self, calcular):
        resposta = self.enviar_passo_1(TRAJETO | COORDENADAS)

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Maps fora do ar.')
        self.assertContains(resposta, 'value="Praça da Matriz"')
        self.assertContains(resposta, 'value="-6.112345"')
        self.assertNotIn('nova_carona', self.client.session)

    @mock.patch('caronas.rotas.calcular', side_effect=rotas.RotaNaoEncontrada('Sem caminho.'))
    def test_rota_nao_encontrada_pede_correcao(self, calcular):
        resposta = self.enviar_passo_1(TRAJETO | COORDENADAS)

        self.assertContains(resposta, 'Sem caminho.')
        self.assertNotIn('nova_carona', self.client.session)

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_revisao_preserva_vagas_e_observacoes(self, calcular):
        dados = TRAJETO | COORDENADAS | {'vagas': 5, 'observacoes': 'Sem bagagem'}
        resposta = self.enviar_passo_1(dados)
        self.assertRedirects(resposta, reverse('caronas:oferecer_vagas'))
        self.assertFalse(Carona.objects.exists())
        for tela in ('oferecer_vagas', 'oferecer'):
            pagina = self.client.get(reverse('caronas:' + tela))
            self.assertContains(pagina, 'value="5"')
            self.assertContains(pagina, 'Sem bagagem')

    def test_carrega_o_google_maps_com_a_chave(self):
        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertEqual(resposta.context['maps']['chave'], 'chave-de-teste')
        self.assertNotContains(resposta, 'maps.googleapis.com')
        self.assertContains(resposta, 'caronas/js/locais.js')
        self.assertContains(resposta, 'data-local="ponto_encontro"')
        self.assertContains(resposta, 'id="modal-mapa"')
        self.assertContains(resposta, 'IFRN Campus Pau dos Ferros')
        self.assertContains(resposta, 'data-abrir-mapa="destino"')

    def test_sugestoes_so_dos_estados_da_regiao(self):
        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertContains(resposta, 'js/regiao.js')
        self.assertEqual(resposta.context['maps']['estados'], ['RN', 'CE', 'PB'])

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_aceita_texto_livre_quando_o_local_foi_marcado_no_mapa(self, calcular):
        dados = TRAJETO | COORDENADAS
        dados['ponto_encontro'] = 'rodoviaria'

        self.enviar_passo_1(dados)
        self.enviar_passo_2()

        carona = Carona.objects.get()
        self.assertEqual(carona.ponto_encontro, 'rodoviaria')
        self.assertEqual(carona.ponto_encontro_lat, Decimal('-6.112345'))


@override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
class EditarRotaTests(PublicarCaronaTestCase):
    def setUp(self):
        super().setUp()
        with mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO):
            self.enviar_passo_1(TRAJETO | COORDENADAS)
        self.enviar_passo_2()
        self.carona = Carona.objects.get()
        self.url = reverse('caronas:editar', args=[self.carona.pk])
        self.dados = TRAJETO | COORDENADAS | {'vagas': 3}

    @mock.patch('caronas.rotas.calcular', return_value=rotas.Rota(15000, 1500, 'novo'))
    def test_recalcula_ao_alterar_ponto_de_encontro(self, calcular):
        pagina = self.client.get(self.url)
        self.assertContains(pagina, 'chave-de-teste')
        self.assertEqual(pagina.context['form']['data'].value(), AMANHA.date())
        self.assertContains(pagina, f'value="{AMANHA.date().isoformat()}"')
        self.assertNotContains(pagina, 'chave-do-servidor')

        dados = self.dados | {'ponto_encontro': 'Rodoviária', 'ponto_encontro_lat': '-6.123456'}
        resposta = self.client.post(self.url, dados)

        self.assertRedirects(resposta, reverse('caronas:viagens', query={'aba': 'ofereci'},
                                                fragment=f'carona-{self.carona.pk}'))
        self.carona.refresh_from_db()
        self.assertEqual(self.carona.ponto_encontro, 'Rodoviária')
        self.assertEqual(self.carona.ponto_encontro_lat, Decimal('-6.123456'))
        self.assertEqual(self.carona.rota_polyline, 'novo')
        self.assertEqual(self.carona.distancia_metros, 15000)
        self.assertEqual(self.carona.duracao_segundos, 1500)
        self.assertEqual(calcular.call_args.args[2][0], Decimal('-6.123456'))

    @mock.patch('caronas.rotas.calcular', return_value=rotas.Rota(15000, 1500, 'novo'))
    def test_mover_so_o_ponto_no_mapa_avisa_o_passageiro(self, calcular):
        from notificacoes.models import Notificacao

        passageiro = get_user_model().objects.create_user('20231014040002')
        Reserva.objects.create(carona=self.carona, passageiro=passageiro, status=Reserva.Status.ACEITA)

        self.client.post(self.url, self.dados | {'ponto_encontro_lat': '-6.123456'})

        aviso = Notificacao.objects.get(destinatario=passageiro, tipo=Notificacao.Tipo.ALTERACAO)
        self.assertEqual(aviso.alteracoes, [{'campo': 'Ponto de encontro', 'antes': 'Praça da Matriz',
                                             'depois': 'Praça da Matriz', 'mapa': True}])
        self.client.force_login(passageiro)
        resposta = self.client.get(reverse('notificacoes:alteracao_pendente'))
        self.assertContains(resposta, 'novo ponto no mapa')

    @mock.patch('caronas.rotas.calcular', side_effect=rotas.MapsIndisponivel('Maps indisponível.'))
    def test_falha_na_rota_preserva_carona(self, calcular):
        resposta = self.client.post(self.url, self.dados | {'destino': 'Outro destino'})
        self.assertContains(resposta, 'Maps indisponível.')
        self.carona.refresh_from_db()
        self.assertEqual(self.carona.destino, TRAJETO['destino'])
        self.assertEqual(self.carona.rota_polyline, ROTA_DE_EXEMPLO.polyline)

    @mock.patch('caronas.rotas.calcular')
    def test_exige_novo_pino_ao_digitar_outro_destino(self, calcular):
        dados = self.dados | {'destino': 'Nova escola', 'destino_lat': '', 'destino_lng': ''}
        resposta = self.client.post(self.url, dados)
        self.assertContains(resposta, 'Marque no mapa')
        calcular.assert_not_called()
        self.carona.refresh_from_db()
        self.assertEqual(self.carona.destino, TRAJETO['destino'])

    @mock.patch('caronas.rotas.calcular')
    def test_alterar_apenas_vagas_preserva_rota(self, calcular):
        resposta = self.client.post(self.url, self.dados | {'vagas': 4})
        self.assertRedirects(resposta, reverse('caronas:viagens', query={'aba': 'ofereci'},
                                                fragment=f'carona-{self.carona.pk}'))
        calcular.assert_not_called()
        self.carona.refresh_from_db()
        self.assertEqual(self.carona.vagas, 4)
        self.assertEqual(self.carona.rota_polyline, ROTA_DE_EXEMPLO.polyline)

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='', GOOGLE_MAPS_SERVER_KEY='')
    def test_edicao_sem_maps_limpa_rota_antiga(self):
        resposta = self.client.post(self.url, TRAJETO | {'origem': 'Nova origem', 'vagas': 3})
        self.assertRedirects(resposta, reverse('caronas:viagens', query={'aba': 'ofereci'},
                                                fragment=f'carona-{self.carona.pk}'))
        self.carona.refresh_from_db()
        self.assertEqual(self.carona.origem, 'Nova origem')
        self.assertIsNone(self.carona.origem_lat)
        self.assertIsNone(self.carona.distancia_metros)
        self.assertIsNone(self.carona.duracao_segundos)
        self.assertEqual(self.carona.rota_polyline, '')


@override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
class MudarCaminhoTests(PublicarCaronaTestCase):
    def setUp(self):
        super().setUp()
        with mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO):
            self.enviar_passo_1(TRAJETO | COORDENADAS)

    def mudar_caminho(self, dados):
        return self.client.post(reverse('caronas:mudar_caminho'), dados)

    @mock.patch('caronas.rotas.calcular')
    def test_rejeita_indice_invalido_sem_recalcular(self, calcular):
        resposta = self.mudar_caminho({'remover': 'inválido'})
        self.assertRedirects(resposta, reverse('caronas:oferecer_vagas'))
        calcular.assert_not_called()

    @mock.patch('caronas.rotas.calcular', return_value=rotas.Rota(15000, 1500, 'novo'))
    def test_vou_passar_por_aqui_recalcula_a_rota(self, calcular):
        self.mudar_caminho({'acao': 'passagem', 'ponto_lat': '-6.2', 'ponto_lng': '-38.3', 'ponto_nome': 'BR-226'})

        pontos = calcular.call_args.args[3]
        self.assertEqual(pontos, [{'tipo': 'passagem', 'nome': 'BR-226', 'lat': -6.2, 'lng': -38.3}])

        trajeto = self.client.session['nova_carona']
        self.assertEqual(trajeto['distancia_metros'], 15000)
        self.assertEqual(trajeto['rota_polyline'], 'novo')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_parada_sem_nome_recebe_um_nome_padrao(self, calcular):
        self.mudar_caminho({'acao': 'parada', 'ponto_lat': '-6.2', 'ponto_lng': '-38.3', 'ponto_nome': ''})

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertContains(resposta, 'Ponto no mapa<small>parada</small>')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_remover_tira_o_ponto_do_caminho(self, calcular):
        self.mudar_caminho({'acao': 'parada', 'ponto_lat': '-6.2', 'ponto_lng': '-38.3'})
        self.mudar_caminho({'remover': '0'})

        self.assertEqual(self.client.session['nova_carona']['pontos_no_caminho'], [])

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_aceita_no_maximo_cinco_pontos(self, calcular):
        for _ in range(6):
            self.mudar_caminho({'acao': 'parada', 'ponto_lat': '-6.2', 'ponto_lng': '-38.3'})

        self.assertEqual(len(self.client.session['nova_carona']['pontos_no_caminho']), 5)

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_guarda_as_vagas_digitadas_antes_de_mudar_o_caminho(self, calcular):
        self.mudar_caminho({'acao': 'parada', 'ponto_lat': '-6.2', 'ponto_lng': '-38.3', 'vagas': '5', 'observacoes': 'Sem bagagem grande'})

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertContains(resposta, 'Sem bagagem grande')
        self.assertContains(resposta, 'value="5"')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_publica_com_os_pontos_e_a_observacao_do_caminho(self, calcular):
        self.mudar_caminho({'acao': 'parada', 'ponto_lat': '-6.2', 'ponto_lng': '-38.3', 'ponto_nome': 'Posto'})
        self.client.post(reverse('caronas:oferecer_vagas'), {'vagas': 3, 'observacoes': '', 'observacao_caminho': 'Vou pela BR-226'})

        carona = Carona.objects.get()
        self.assertEqual(carona.pontos_no_caminho[0]['nome'], 'Posto')
        self.assertEqual(carona.observacao_caminho, 'Vou pela BR-226')

    def test_ponto_de_passagem_vira_intermediario_via(self):
        intermediarios = rotas.montar_intermediarios(
            (-6.11, -38.2),
            [{'tipo': 'passagem', 'nome': 'BR-226', 'lat': -6.2, 'lng': -38.3},
             {'tipo': 'parada', 'nome': 'Posto', 'lat': -6.3, 'lng': -38.4}],
        )

        self.assertNotIn('via', intermediarios[0])
        self.assertTrue(intermediarios[1]['via'])
        self.assertNotIn('via', intermediarios[2])


class RepetirUltimaCaronaTests(PublicarCaronaTestCase):
    def criar_carona_antiga(self):
        return Carona.objects.create(
            motorista=self.motorista,
            origem='Praça da Matriz',
            destino='IFRN Campus Pau dos Ferros',
            ponto_encontro='Rodoviária',
            data_hora=timezone.now() - timedelta(days=2),
            vagas=3,
            destino_lat=Decimal('-6.146258'),
            destino_lng=Decimal('-38.204578'),
        )

    def test_mostra_o_atalho_quando_ja_ofereceu_carona(self):
        self.criar_carona_antiga()

        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertContains(resposta, 'Repetir última carona')
        self.assertContains(resposta, 'Praça da Matriz → IFRN Campus Pau dos Ferros')

    def test_sem_carona_anterior_nao_mostra_o_atalho(self):
        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertNotContains(resposta, 'Repetir última carona')

    def test_repetir_preenche_os_locais_e_as_coordenadas(self):
        self.criar_carona_antiga()

        resposta = self.client.get(reverse('caronas:oferecer') + '?repetir=1')

        self.assertContains(resposta, 'value="Rodoviária"')
        self.assertContains(resposta, 'value="-6.146258"')
        self.assertNotContains(resposta, 'Repetir última carona')


class OrigemEDestinoDiferentesTests(PublicarCaronaTestCase):
    @override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
    def test_recusa_destino_marcado_no_mesmo_lugar_da_origem(self):
        dados = TRAJETO | COORDENADAS
        dados['destino_lat'] = '-6.110500'
        dados['destino_lng'] = '-38.200500'

        resposta = self.enviar_passo_1(dados)

        self.assertContains(resposta, 'O destino não pode ser o mesmo lugar da origem.')
        self.assertNotIn('nova_carona', self.client.session)

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='', GOOGLE_MAPS_SERVER_KEY='')
    def test_recusa_destino_com_o_mesmo_texto_da_origem(self):
        dados = dict(TRAJETO)
        dados['destino'] = '  centro, pau dos ferros - rn '

        resposta = self.enviar_passo_1(dados)

        self.assertContains(resposta, 'O destino não pode ser o mesmo lugar da origem.')


@override_settings(GOOGLE_MAPS_BROWSER_KEY='', GOOGLE_MAPS_SERVER_KEY='')
class PublicarSemChaveTests(PublicarCaronaTestCase):
    @mock.patch('caronas.rotas.calcular')
    def test_sem_chave_publica_sem_rota(self, calcular):
        resposta = self.enviar_passo_1(TRAJETO)
        self.assertRedirects(resposta, reverse('caronas:viagens', query={'aba': 'ofereci'},
                                                fragment=f'carona-{Carona.objects.get().pk}'))

        carona = Carona.objects.get()
        self.assertIsNone(carona.origem_lat)
        self.assertIsNone(carona.distancia_metros)
        calcular.assert_not_called()

    def test_sem_chave_publica_em_uma_tela(self):
        resposta = self.client.get(reverse('caronas:oferecer'))
        self.assertContains(resposta, 'Publicar carona')

        self.assertNotContains(resposta, 'id="mapa-rota"')

    def test_sem_chave_nao_carrega_o_google_maps(self):
        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertNotContains(resposta, 'maps.googleapis.com')


def resposta_do_google(dados):
    resposta = mock.Mock()
    resposta.json.return_value = dados
    return resposta


@override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
class CalcularRotaTests(TestCase):
    @mock.patch('caronas.rotas.requests.post')
    def test_erro_de_chave_ou_cota_e_indisponibilidade(self, post):
        for status in (403, 429):
            with self.subTest(status=status):
                resposta = requests.Response()
                resposta.status_code = status
                post.return_value = resposta
                with self.assertRaises(rotas.MapsIndisponivel):
                    rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))

    @mock.patch('caronas.rotas.requests.post')
    def test_rota_incompleta_e_indisponibilidade(self, post):
        rota = {'distanceMeters': 123, 'duration': '40s',
                'polyline': {'encodedPolyline': 'abc'}}
        for campo in ('distanceMeters', 'duration'):
            with self.subTest(campo=campo):
                post.return_value = resposta_do_google({
                    'routes': [{chave: valor for chave, valor in rota.items() if chave != campo}],
                })
                with self.assertRaises(rotas.MapsIndisponivel):
                    rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))

    @mock.patch('caronas.rotas.requests.post')
    def test_le_distancia_duracao_e_tracado(self, post):
        post.return_value = resposta_do_google({
            'routes': [{
                'distanceMeters': 13039,
                'duration': '1282s',
                'polyline': {'encodedPolyline': 'abc123'},
                'legs': [{'polyline': {'encodedPolyline': trecho}} for trecho in ('privado', 'ida', 'fim')],
            }]
        })

        rota = rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))

        self.assertEqual(rota.distancia_metros, 13039)
        self.assertEqual(rota.duracao_segundos, 1282)
        self.assertEqual(rota.polyline, 'abc123')
        self.assertEqual(rota.trechos_publicos, ['ida', 'fim'])

        corpo = post.call_args.kwargs['json']
        cabecalhos = post.call_args.kwargs['headers']
        self.assertEqual(cabecalhos['X-Goog-Api-Key'], 'chave-do-servidor')
        self.assertEqual(corpo['intermediates'][0]['location']['latLng'],
                         {'latitude': -6.1123, 'longitude': -38.2045})

    @mock.patch('caronas.rotas.requests.post', return_value=resposta_do_google({}))
    def test_sem_rotas_e_rota_nao_encontrada(self, post):
        with self.assertRaises(rotas.RotaNaoEncontrada):
            rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))

    @mock.patch('caronas.rotas.requests.post', side_effect=requests.ConnectionError('sem rede'))
    def test_falha_de_rede_e_maps_indisponivel(self, post):
        with self.assertRaises(rotas.MapsIndisponivel):
            rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))


class FormatarTests(TestCase):
    def test_distancia(self):
        self.assertEqual(rotas.formatar_distancia(850), '850 m')
        self.assertEqual(rotas.formatar_distancia(13039), '13,0 km')
        self.assertEqual(rotas.formatar_distancia(None), '')

    def test_duracao(self):
        self.assertEqual(rotas.formatar_duracao(20), '1 min')
        self.assertEqual(rotas.formatar_duracao(1282), '21 min')
        self.assertEqual(rotas.formatar_duracao(3900), '1 h 05 min')
        self.assertEqual(rotas.formatar_duracao(7200), '2 h')


def criar_carona(motorista, saida, duracao_segundos=None, **extra):
    dados = {
        'origem': 'Centro, Pau dos Ferros - RN',
        'destino': 'IFRN Campus Pau dos Ferros',
        'ponto_encontro': 'Praça da Matriz',
        'vagas': 3,
        **extra,
    }
    return Carona.objects.create(motorista=motorista, data_hora=saida,
                                 duracao_segundos=duracao_segundos, **dados)


class DetalheComRotaTests(TestCase):
    def setUp(self):
        usuarios = get_user_model().objects
        self.motorista = usuarios.create_user('20231014040001')
        self.passageiro = usuarios.create_user('20231014040002')
        self.client.force_login(self.passageiro)

    def carona_com_rota(self):
        return criar_carona(
            self.motorista, timezone.now() + timedelta(days=1), duracao_segundos=1282,
            distancia_metros=13039, rota_polyline='abc123',
            pontos_no_caminho=[{'tipo': 'parada', 'nome': 'Posto', 'lat': -6.1, 'lng': -38.2}],
            observacao_caminho='Volto pela RN-177',
            **{campo: Decimal(valor) for campo, valor in COORDENADAS.items()},
        )

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
    def test_mostra_mapa_distancia_e_chegada(self):
        carona = self.carona_com_rota()
        Reserva.objects.create(carona=carona, passageiro=self.passageiro, status=Reserva.Status.ACEITA)

        resposta = self.client.get(reverse('caronas:detalhe', args=[carona.pk]))

        chegada = timezone.localtime(carona.data_hora + timedelta(seconds=1282))
        self.assertContains(resposta, 'id="mapa-rota"')
        self.assertContains(resposta, 'caronas/js/mapa_rota.js')
        self.assertContains(resposta, 'key=chave-de-teste')
        self.assertContains(resposta, '13,0 km')
        self.assertContains(resposta, '21 min')
        self.assertContains(resposta, f'chegada prevista {chegada:%H:%M}')
        self.assertContains(resposta, 'Para em Posto')
        self.assertContains(resposta, 'Volto pela RN-177')

    def test_sem_chave_mostra_numeros_mas_nao_carrega_o_maps(self):
        carona = self.carona_com_rota()
        Reserva.objects.create(carona=carona, passageiro=self.passageiro, status=Reserva.Status.ACEITA)

        resposta = self.client.get(reverse('caronas:detalhe', args=[carona.pk]))

        self.assertContains(resposta, '13,0 km')
        self.assertNotContains(resposta, 'id="mapa-rota"')
        self.assertNotContains(resposta, 'maps.googleapis.com')

    def test_quem_nao_esta_confirmado_nao_ve_distancia_nem_chegada(self):
        carona = self.carona_com_rota()

        resposta = self.client.get(reverse('caronas:detalhe', args=[carona.pk]))

        self.assertNotContains(resposta, '13,0 km')
        self.assertNotContains(resposta, '21 min')
        self.assertNotContains(resposta, 'chegada prevista')

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
    def test_carona_sem_rota_nao_mostra_mapa(self):
        carona = criar_carona(self.motorista, timezone.now() + timedelta(days=1))

        resposta = self.client.get(reverse('caronas:detalhe', args=[carona.pk]))

        self.assertNotContains(resposta, 'id="mapa-rota"')
        self.assertNotContains(resposta, 'chegada prevista')


class HorariosSobrepostosTests(PublicarCaronaTestCase):
    def setUp(self):
        super().setUp()
        self.outro = get_user_model().objects.create_user('20231014040002')
        self.saida = timezone.make_aware(
            datetime.strptime(TRAJETO['data'] + ' ' + TRAJETO['horario'], '%Y-%m-%d %H:%M'))

    def test_bloqueia_oferecer_durante_outra_carona_que_ofereco(self):
        criar_carona(self.motorista, self.saida - timedelta(minutes=30), duracao_segundos=3600)

        resposta = self.enviar_passo_1(TRAJETO)

        self.assertContains(resposta, 'nesse horário')
        self.assertNotIn('nova_carona', self.client.session)

    def test_bloqueia_oferecer_durante_carona_que_reservei(self):
        carona = criar_carona(self.outro, self.saida + timedelta(minutes=20))
        carona.reservas.create(passageiro=self.motorista)

        resposta = self.enviar_passo_1(TRAJETO)

        self.assertContains(resposta, 'nesse horário')

    def test_permite_oferecer_depois_da_chegada_da_anterior(self):
        criar_carona(self.motorista, self.saida - timedelta(minutes=30), duracao_segundos=1800)

        self.enviar_passo_1(TRAJETO)

        self.assertEqual(Carona.objects.filter(motorista=self.motorista).count(), 2)

    def test_ignora_caronas_canceladas_e_reservas_recusadas(self):
        criar_carona(self.motorista, self.saida, status=Carona.Status.CANCELADA)
        carona = criar_carona(self.outro, self.saida)
        carona.reservas.create(passageiro=self.motorista, status='recusada')

        self.enviar_passo_1(TRAJETO)

        self.assertEqual(Carona.objects.filter(motorista=self.motorista).count(), 2)

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_confere_de_novo_ao_publicar(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)
        criar_carona(self.motorista, self.saida)

        resposta = self.enviar_passo_2()

        self.assertRedirects(resposta, reverse('caronas:oferecer'))
        self.assertEqual(Carona.objects.filter(motorista=self.motorista).count(), 1)

    def test_bloqueia_editar_para_horario_sobreposto(self):
        criar_carona(self.motorista, self.saida, duracao_segundos=3600)
        outra = criar_carona(self.motorista, self.saida + timedelta(hours=3))
        local = timezone.localtime(self.saida + timedelta(minutes=30))

        resposta = self.client.post(reverse('caronas:editar', args=[outra.pk]), {
            **TRAJETO, 'data': local.strftime('%Y-%m-%d'), 'horario': local.strftime('%H:%M'),
            'vagas': 3, 'observacoes': '',
        })

        self.assertContains(resposta, 'nesse horário')
        outra.refresh_from_db()
        self.assertEqual(outra.data_hora, self.saida + timedelta(hours=3))

    def test_mudar_horario_apaga_o_lembrete_antigo(self):
        carona = criar_carona(self.motorista, self.saida)
        Notificacao.objects.create(destinatario=self.motorista, carona=carona,
                                   tipo=Notificacao.Tipo.LEMBRETE, mensagem='Sua carona sai às 07:00.')
        local = timezone.localtime(self.saida + timedelta(hours=2))

        self.client.post(reverse('caronas:editar', args=[carona.pk]), {
            **TRAJETO, 'data': local.strftime('%Y-%m-%d'), 'horario': local.strftime('%H:%M'),
            'vagas': 3, 'observacoes': '',
        })

        self.assertFalse(carona.notificacoes.filter(tipo=Notificacao.Tipo.LEMBRETE).exists())

    def test_editar_sem_mudar_horario_nao_compara_com_ela_mesma(self):
        carona = criar_carona(self.motorista, self.saida)

        resposta = self.client.post(reverse('caronas:editar', args=[carona.pk]), {
            **TRAJETO, 'vagas': 4, 'observacoes': ''})

        self.assertNotContains(resposta, 'nesse horário', status_code=302)

    def test_bloqueia_editar_horario_que_conflita_com_passageiro(self):
        carona = criar_carona(self.motorista, self.saida)
        carona.reservas.create(passageiro=self.outro, status='aceita')
        terceiro = get_user_model().objects.create_user('20231014040003')
        criar_carona(terceiro, self.saida + timedelta(hours=3)).reservas.create(passageiro=self.outro)
        local = timezone.localtime(self.saida + timedelta(hours=3))

        resposta = self.client.post(reverse('caronas:editar', args=[carona.pk]), {
            **TRAJETO, 'data': local.strftime('%Y-%m-%d'), 'horario': local.strftime('%H:%M'),
            'vagas': 3, 'observacoes': '',
        })

        self.assertContains(resposta, 'tem outra viagem nesse horário')
        carona.refresh_from_db()
        self.assertEqual(carona.data_hora, self.saida)

    def test_edita_horario_sem_conflito_para_o_passageiro(self):
        carona = criar_carona(self.motorista, self.saida)
        carona.reservas.create(passageiro=self.outro, status='aceita')
        local = timezone.localtime(self.saida + timedelta(hours=3))

        resposta = self.client.post(reverse('caronas:editar', args=[carona.pk]), {
            **TRAJETO, 'data': local.strftime('%Y-%m-%d'), 'horario': local.strftime('%H:%M'),
            'vagas': 3, 'observacoes': '',
        })

        self.assertEqual(resposta.status_code, 302)
        carona.refresh_from_db()
        self.assertEqual(carona.data_hora, self.saida + timedelta(hours=3))

    def test_passageiro_nao_reserva_durante_a_propria_carona(self):
        criar_carona(self.motorista, self.saida, duracao_segundos=3600)
        alheia = criar_carona(self.outro, self.saida + timedelta(minutes=45))

        self.client.post(reverse('caronas:solicitar', args=[alheia.pk]))

        self.assertFalse(alheia.reservas.exists())

    def test_passageiro_nao_reserva_carona_que_sai_antes_da_chegada_de_outra(self):
        terceiro = get_user_model().objects.create_user('20231014040003')
        longa = criar_carona(terceiro, self.saida, duracao_segundos=2 * 3600)
        longa.reservas.create(passageiro=self.motorista, status='aceita')
        depois = criar_carona(self.outro, self.saida + timedelta(minutes=90))

        self.client.post(reverse('caronas:solicitar', args=[depois.pk]))

        self.assertFalse(depois.reservas.exists())

    def test_passageiro_reserva_apos_chegada_e_intervalo_de_60_minutos(self):
        terceiro = get_user_model().objects.create_user('20231014040003')
        curta = criar_carona(terceiro, self.saida, duracao_segundos=1200)
        curta.reservas.create(passageiro=self.motorista, status='aceita')
        depois = criar_carona(self.outro, self.saida + timedelta(minutes=60))

        self.client.post(reverse('caronas:solicitar', args=[depois.pk]))

        self.assertTrue(depois.reservas.exists())


class BuscaPeloMapsTests(TestCase):
    ENCANTO = {'destino': 'Encanto', 'destino_lat': '-6.112171', 'destino_lng': '-38.306715'}

    def setUp(self):
        usuarios = get_user_model().objects
        self.motorista = usuarios.create_user('20231014040001')
        self.client.force_login(usuarios.create_user('20231014040002'))
        self.amanha = timezone.now() + timedelta(days=1)

    def buscar(self, **filtros):
        resposta = self.client.get(reverse('contas:inicio'), filtros)
        return {carona.pk for carona in resposta.context['caronas']}

    def carona(self, destino, lat, lng, **extra):
        return criar_carona(self.motorista, self.amanha, destino=destino,
                            destino_lat=Decimal(lat), destino_lng=Decimal(lng), **extra)

    def test_paginacao_mantem_filtros_e_desempata_por_id(self):
        ids = [criar_carona(self.motorista, self.amanha, destino='IFRN').pk for _ in range(11)]
        criar_carona(self.motorista, self.amanha, destino='Centro')
        resposta = self.client.get('/', {'destino': 'IFRN', 'pagina': 2})
        self.assertContains(resposta, '11 caronas encontradas')
        self.assertContains(resposta, 'destino=IFRN&amp;pagina=1#resultados')
        self.assertEqual([c.pk for c in resposta.context['caronas']], ids[10:])

    def test_acha_destino_perto_mesmo_com_outro_nome(self):
        perto = self.carona('Praça de Encanto', '-6.110000', '-38.300000')
        longe = self.carona('Portalegre', '-6.023000', '-37.987000')

        achadas = self.buscar(**self.ENCANTO)

        self.assertIn(perto.pk, achadas)
        self.assertNotIn(longe.pk, achadas)

    def test_nao_acha_no_canto_do_quadrado_fora_do_raio(self):
        # ~2,9 km ao norte e ~2,9 km a leste: dentro do quadrado de 3 km, mas a ~4 km em linha reta
        canto = self.carona('Sítio', '-6.086171', '-38.280715')

        self.assertNotIn(canto.pk, self.buscar(**self.ENCANTO))

    def test_carona_sem_coordenadas_ainda_aparece_pelo_nome(self):
        antiga = criar_carona(self.motorista, self.amanha, destino='Encanto - RN')

        self.assertIn(antiga.pk, self.buscar(**self.ENCANTO))

    def test_sem_coordenadas_busca_pelo_texto(self):
        carona = self.carona('Encanto', '-6.112171', '-38.306715')

        self.assertIn(carona.pk, self.buscar(destino='encan'))
        self.assertNotIn(carona.pk, self.buscar(destino='Portalegre'))

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='chave-de-teste', GOOGLE_MAPS_SERVER_KEY='chave-do-servidor')
    def test_carrega_as_sugestoes_do_maps_na_busca(self):
        resposta = self.client.get(reverse('contas:inicio'))

        self.assertContains(resposta, 'js/regiao.js')
        self.assertContains(resposta, 'contas/js/busca.js')
        self.assertContains(resposta, '"estados": ["RN", "CE", "PB"]')
        self.assertContains(resposta, 'name="destino_lat"')

    def test_sem_chave_nao_carrega_o_maps_na_busca(self):
        resposta = self.client.get(reverse('contas:inicio'))

        self.assertNotContains(resposta, 'maps.googleapis.com')


class VagasNoDetalheTests(TestCase):
    def setUp(self):
        usuarios = get_user_model().objects
        self.motorista = usuarios.create_user('20231014040001', first_name='Ana', last_name='Souza')
        self.lara = usuarios.create_user('20231014040002', first_name='Lara', last_name='Dias')
        self.rui = usuarios.create_user('20231014040003', first_name='Rui', last_name='Lima')
        Perfil.objects.create(usuario=self.motorista, matricula='1', foto_url='https://suap/ana.jpg')
        Perfil.objects.create(usuario=self.lara, matricula='2', foto_url='https://suap/lara.jpg')
        Perfil.objects.create(usuario=self.rui, matricula='3', foto_url='https://suap/rui.jpg',
                              mostrar_foto_suap=False)
        self.carona = criar_carona(self.motorista, timezone.now() + timedelta(days=1))
        self.client.force_login(self.rui)

    def detalhe(self):
        return self.client.get(reverse('caronas:detalhe', args=[self.carona.pk]))

    def test_mostra_vagas_livres_e_foto_de_quem_foi_aceito(self):
        Reserva.objects.create(carona=self.carona, passageiro=self.lara, status=Reserva.Status.ACEITA)
        Reserva.objects.create(carona=self.carona, passageiro=self.rui, status=Reserva.Status.PENDENTE)
        resposta = self.detalhe()
        self.assertContains(resposta, '2 de 3 livres')
        self.assertContains(resposta, 'class="livre"', count=2)
        self.assertContains(resposta, 'class="ocupado"', count=1)
        self.assertContains(resposta, 'Vaga ocupada por Lara')
        self.assertContains(resposta, 'https://suap/lara.jpg')
        self.assertContains(resposta, 'https://suap/ana.jpg')
        self.assertNotContains(resposta, 'Vaga ocupada por Rui')

    def test_carona_lotada_e_quem_desligou_a_foto_do_suap(self):
        self.carona.vagas = 1
        self.carona.save()
        Reserva.objects.create(carona=self.carona, passageiro=self.rui, status=Reserva.Status.ACEITA)
        resposta = self.detalhe()
        self.assertContains(resposta, 'Lotada')
        self.assertNotContains(resposta, 'class="livre"')
        self.assertContains(resposta, 'Vaga ocupada por Rui')
        self.assertNotContains(resposta, 'https://suap/rui.jpg')

    def test_aviso_de_contato_so_para_quem_ainda_nao_foi_confirmado(self):
        aviso = 'O contato do motorista é liberado só depois'
        self.assertContains(self.detalhe(), aviso)

        reserva = Reserva.objects.create(carona=self.carona, passageiro=self.rui, status=Reserva.Status.PENDENTE)
        self.assertContains(self.detalhe(), aviso)

        reserva.status = Reserva.Status.ACEITA
        reserva.save()
        self.assertNotContains(self.detalhe(), aviso)
        self.assertContains(self.detalhe(), 'não é responsável pelo transporte')

        self.client.force_login(self.motorista)
        self.assertNotContains(self.detalhe(), aviso)


class PaginacaoDoHistoricoTests(TestCase):
    def setUp(self):
        self.motorista = get_user_model().objects.create_user('motorista')
        inicio = timezone.now() - timedelta(days=40)
        for dia in range(13):
            criar_carona(self.motorista, inicio + timedelta(days=dia), destino=f'Destino {dia:02d}',
                         status=Carona.Status.CONCLUIDA)
        self.client.force_login(self.motorista)
        self.url = reverse('caronas:viagens')

    def test_historico_mostra_dez_por_pagina_e_conta_todas(self):
        resposta = self.client.get(self.url, {'aba': 'ofereci'})
        self.assertContains(resposta, 'Destino 12')
        self.assertNotContains(resposta, 'Destino 02')
        self.assertContains(resposta, 'Histórico <span>13</span>')
        self.assertContains(resposta, 'Página 1 de 2')
        self.assertContains(resposta, '?aba=ofereci&amp;pagina=2')

    def test_segunda_pagina_tem_as_mais_antigas(self):
        resposta = self.client.get(self.url, {'aba': 'ofereci', 'pagina': 2})
        self.assertContains(resposta, 'Destino 00')
        self.assertNotContains(resposta, 'Destino 12')
        self.assertContains(resposta, 'Página 2 de 2')

    def test_pagina_invalida_volta_para_a_ultima_existente(self):
        resposta = self.client.get(self.url, {'aba': 'ofereci', 'pagina': 99})
        self.assertContains(resposta, 'Página 2 de 2')


class AgendaEPrivacidadeTests(TestCase):
    def setUp(self):
        usuarios = get_user_model().objects
        self.motorista, self.outro, self.pessoa = [usuarios.create_user(str(i)) for i in range(3)]
        self.client.force_login(self.pessoa)
        self.agora = timezone.now()

    def viagem(self, motorista, minutos, **dados):
        return Carona.objects.create(
            motorista=motorista, origem='Rua Particular, 123', destino='Campus', ponto_encontro='Praça',
            data_hora=self.agora + timedelta(minutes=minutos), duracao_segundos=600, vagas=3, **dados)

    def test_link_sem_tracado_usa_apenas_encontro_paradas_e_destino(self):
        carona = self.viagem(self.motorista, 120, pontos_no_caminho=[{'lat': -6.12, 'lng': -38.22}])
        resposta = self.client.get(reverse('caronas:detalhe', args=[carona.pk]))
        link = resposta.context['link_mapa']
        self.assertIn('origin=Pra%C3%A7a', link)
        self.assertIn('waypoints=-6.12%2C-38.22', link)
        self.assertNotIn('Particular', link)

    def test_nao_inicia_duas_mesmo_se_a_previsao_passou(self):
        self.client.force_login(self.motorista)
        for minutos in (-40, 5):
            carona = self.viagem(self.motorista, minutos)
            self.client.post(reverse('caronas:iniciar', args=[carona.pk]))
        self.assertEqual(Carona.objects.get(status='em_andamento').data_hora, self.agora - timedelta(minutes=40))

    def test_carona_esquecida_em_andamento_nao_trava_o_passageiro(self):
        esquecida = self.viagem(self.motorista, -20 * 60, status=Carona.Status.EM_ANDAMENTO)
        esquecida.reservas.create(passageiro=self.pessoa, status=Reserva.Status.ACEITA)
        proxima = self.viagem(self.outro, 10)
        proxima.reservas.create(passageiro=self.pessoa, status=Reserva.Status.ACEITA)
        self.client.force_login(self.outro)

        self.client.post(reverse('caronas:iniciar', args=[proxima.pk]))

        proxima.refresh_from_db()
        self.assertEqual(proxima.status, Carona.Status.EM_ANDAMENTO)

    def test_intervalo_minimo_entre_reservas_curtas(self):
        self.viagem(self.motorista, 120).reservas.create(passageiro=self.pessoa)
        outra = self.viagem(self.outro, 145)
        self.client.post(reverse('caronas:solicitar', args=[outra.pk]))
        self.assertFalse(outra.reservas.exists())

    def test_apenas_um_aceite_em_pedidos_antigos_conflitantes(self):
        pedidos = [self.viagem(m, 150).reservas.create(passageiro=self.pessoa)
                   for m in (self.motorista, self.outro)]
        for pedido in pedidos:
            self.client.force_login(pedido.carona.motorista)
            self.client.post(reverse('caronas:aceitar', args=[pedido.pk]))
        self.assertEqual(Reserva.objects.get(status='aceita'), pedidos[0])

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='teste', GOOGLE_MAPS_SERVER_KEY='teste')
    def test_origem_e_rota_so_apos_confirmacao(self):
        carona = self.viagem(self.motorista, 120, origem_lat=-6.12, origem_lng=-38.22,
                             destino_lat=-6.23, destino_lng=-38.29, ponto_encontro_lat=-6.10,
                             ponto_encontro_lng=-38.20, rota_polyline='rota-privada', trechos_publicos=['encontro-parada', 'parada-destino'])
        detalhe = reverse('caronas:detalhe', args=[carona.pk])
        self.assertNotContains(self.client.get(detalhe), carona.origem)
        pedido = carona.reservas.create(passageiro=self.pessoa)
        for url in ('/', detalhe, reverse('caronas:viagens'), reverse('contas:perfil_publico', args=[self.motorista.pk])):
            resposta = self.client.get(url)
            self.assertNotContains(resposta, carona.origem)
            self.assertNotContains(resposta, carona.rota_polyline)
            self.assertNotContains(resposta, '-38.220000')
        mapa = self.client.get(detalhe).context['mapa']
        self.assertIsNone(mapa['origem'])
        self.assertEqual(mapa['trechos'], ['encontro-parada', 'parada-destino'])
        self.assertFalse(self.client.get('/', {'origem': 'Particular'}).context['caronas'].exists())
        pedido.status = Reserva.Status.ACEITA
        pedido.save()
        self.assertContains(self.client.get(detalhe), carona.rota_polyline)
        self.assertContains(self.client.get(detalhe), carona.origem)
