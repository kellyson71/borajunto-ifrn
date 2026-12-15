from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

import requests
from django.conf import settings
from haversine import Unit, haversine

URL_DA_ROUTES_API = 'https://routes.googleapis.com/directions/v2:computeRoutes'
CAMPOS_QUE_QUEREMOS = 'routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline,routes.legs.polyline.encodedPolyline'


class ErroRota(Exception):
    pass


class RotaNaoEncontrada(ErroRota):
    pass


class MapsIndisponivel(ErroRota):
    pass


class Rota:
    def __init__(self, distancia_metros, duracao_segundos, polyline, trechos_publicos=None):
        self.distancia_metros = distancia_metros
        self.duracao_segundos = duracao_segundos
        self.polyline = polyline
        self.trechos_publicos = trechos_publicos or []


def maps_configurado():
    return bool(settings.GOOGLE_MAPS_BROWSER_KEY and settings.GOOGLE_MAPS_SERVER_KEY)


def montar_ponto(coordenadas):
    lat, lng = coordenadas
    return {
        'location': {
            'latLng': {
                'latitude': float(lat),
                'longitude': float(lng),
            }
        }
    }


def montar_intermediarios(parada, pontos_no_caminho):
    intermediarios = [montar_ponto(parada)]

    for ponto in pontos_no_caminho:
        intermediario = montar_ponto((ponto['lat'], ponto['lng']))
        if ponto['tipo'] == 'passagem':
            intermediario['via'] = True
        intermediarios.append(intermediario)

    return intermediarios


def calcular(origem, destino, parada, pontos_no_caminho=()):
    corpo = {
        'origin': montar_ponto(origem),
        'destination': montar_ponto(destino),
        'intermediates': montar_intermediarios(parada, pontos_no_caminho),
        'travelMode': 'DRIVE',
        'languageCode': 'pt-BR',
        'units': 'METRIC',
    }

    cabecalhos = {
        'X-Goog-Api-Key': settings.GOOGLE_MAPS_SERVER_KEY,
        'X-Goog-FieldMask': CAMPOS_QUE_QUEREMOS,
    }

    indisponivel = (
        'Não conseguimos calcular a rota no Google Maps agora. '
        'Seus dados foram mantidos, tente de novo em instantes.'
    )
    try:
        resposta = requests.post(URL_DA_ROUTES_API, json=corpo, headers=cabecalhos, timeout=10)
        resposta.raise_for_status()
        dados = resposta.json()
        if not isinstance(dados, dict) or 'error' in dados:
            raise ValueError('Resposta inválida da Routes API.')
        rotas = dados.get('routes', [])
        if not isinstance(rotas, list):
            raise ValueError('Lista de rotas inválida.')
        if not rotas:
            raise RotaNaoEncontrada(
                'Não encontramos um caminho de carro entre esses locais. Confira os endereços.'
            )

        primeira_rota = rotas[0]
        distancia_metros = primeira_rota['distanceMeters']
        duracao_texto = primeira_rota['duration']
        polyline = primeira_rota['polyline']['encodedPolyline']
        if (type(distancia_metros) is not int or distancia_metros < 0
                or not isinstance(duracao_texto, str) or not duracao_texto.endswith('s')
                or not isinstance(polyline, str) or not polyline):
            raise ValueError('Campos de rota inválidos.')
        duracao = Decimal(duracao_texto[:-1])
        if not duracao.is_finite() or duracao < 0 or duracao > 2147483647:
            raise ValueError('Duração inválida.')
        duracao_segundos = int(duracao)
        # O primeiro trecho liga a origem privada ao ponto de encontro.
        trechos = [leg['polyline']['encodedPolyline'] for leg in primeira_rota.get('legs', [])[1:]]
    except (requests.RequestException, InvalidOperation, ValueError, KeyError, TypeError) as erro:
        raise MapsIndisponivel(indisponivel) from erro

    return Rota(distancia_metros, duracao_segundos, polyline, trechos)


def link_publico(carona):
    def local(nome):
        lat, lng = getattr(carona, nome + '_lat'), getattr(carona, nome + '_lng')
        return f'{lat},{lng}' if None not in (lat, lng) else getattr(carona, nome)

    dados = {'api': 1, 'origin': local('ponto_encontro'), 'destination': local('destino'), 'travelmode': 'driving'}
    if carona.pontos_no_caminho:
        dados['waypoints'] = '|'.join(f"{p['lat']},{p['lng']}" for p in carona.pontos_no_caminho)
    return 'https://www.google.com/maps/dir/?' + urlencode(dados)


def distancia_em_metros(ponto_a, ponto_b):
    return haversine(ponto_a, ponto_b, unit=Unit.METERS)


def formatar_distancia(metros):
    if metros is None:
        return ''

    if metros < 1000:
        return f'{metros} m'

    quilometros = metros / 1000
    texto = f'{quilometros:.1f} km'
    return texto.replace('.', ',')


def formatar_duracao(segundos):
    if segundos is None:
        return ''

    minutos = round(segundos / 60)
    if minutos < 1:
        minutos = 1

    if minutos < 60:
        return f'{minutos} min'

    horas = minutos // 60
    minutos_que_sobram = minutos % 60

    if minutos_que_sobram == 0:
        return f'{horas} h'

    return f'{horas} h {minutos_que_sobram:02d} min'
