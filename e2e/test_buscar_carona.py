"""Passageiro busca caronas na tela inicial por origem, destino e data."""
from datetime import timedelta

from playwright.sync_api import expect

from conftest import MOTORISTA, PASSAGEIRO, amanha_as, criar_carona


def cards(page):
    return page.locator('.lista .card')


def buscar(page, origem='', destino='', data=None):
    page.get_by_role('textbox', name='Origem').fill(origem)
    page.get_by_role('textbox', name='Destino').fill(destino)
    if data:
        page.get_by_label('Data').fill(data.strftime('%Y-%m-%d'))
    page.get_by_role('button', name='Buscar caronas').click()


def test_passageiro_ve_as_caronas_disponiveis_na_tela_inicial(entrar_como):
    criar_carona(MOTORISTA, 'Rua Particular, 10', 'IFRN Central', ponto='Zona Norte')
    criar_carona(MOTORISTA, 'Parnamirim', 'IFRN Central')

    page = entrar_como(PASSAGEIRO)

    expect(page.get_by_role('heading', name='2 caronas encontradas')).to_be_visible()
    expect(cards(page).filter(has_text='Zona Norte')).to_contain_text('Ana Motorista')
    expect(cards(page).filter(has_text='Zona Norte')).to_contain_text('3 vagas')


def test_busca_por_origem_destino_e_data_encontra_so_a_carona_certa(entrar_como):
    amanha = amanha_as('08:00')
    criar_carona(MOTORISTA, 'Rua Particular, 10', 'IFRN Central', ponto='Zona Norte', quando=amanha)
    criar_carona(MOTORISTA, 'Rua Particular, 10', 'IFRN Central', ponto='Zona Norte', quando=amanha + timedelta(days=1))
    criar_carona(MOTORISTA, 'Parnamirim', 'UFRN', quando=amanha)
    page = entrar_como(PASSAGEIRO)

    buscar(page, origem='zona norte', destino='ifrn', data=amanha.date())

    expect(page.get_by_role('heading', name='1 carona encontrada')).to_be_visible()
    expect(cards(page)).to_have_count(1)
    expect(cards(page).first).to_contain_text('Zona Norte')


def test_busca_sem_resultado_oferece_limpar_filtros(entrar_como):
    criar_carona(MOTORISTA, 'Rua Particular, 10', 'IFRN Central', ponto='Zona Norte')
    page = entrar_como(PASSAGEIRO)

    buscar(page, origem='Macaíba')

    expect(page.get_by_role('heading', name='Nenhuma carona encontrada')).to_be_visible()
    page.get_by_role('link', name='Limpar filtros').click()
    expect(cards(page)).to_have_count(1)


def test_motorista_nao_ve_a_propria_carona_na_busca(entrar_como):
    criar_carona(MOTORISTA, 'Rua Particular, 10', 'IFRN Central', ponto='Zona Norte')

    page = entrar_como(MOTORISTA)

    expect(page.get_by_role('heading', name='Nenhuma carona encontrada')).to_be_visible()


def test_carona_que_ja_saiu_nao_aparece_na_busca(entrar_como):
    criar_carona(MOTORISTA, 'Rua Particular, 10', 'IFRN Central', ponto='Zona Norte', quando=amanha_as() - timedelta(days=2))

    page = entrar_como(PASSAGEIRO)

    expect(page.get_by_role('heading', name='Nenhuma carona encontrada')).to_be_visible()


def test_sugestao_local_e_google_so_quando_necessario(entrar_como, settings):
    from caronas.models import PontoDeReferencia

    settings.GOOGLE_MAPS_BROWSER_KEY = settings.GOOGLE_MAPS_SERVER_KEY = 'teste'
    PontoDeReferencia.objects.update_or_create(
        nome='Estação Central', defaults={'apelidos': 'terminal', 'lat': '-6.112000', 'lng': '-38.201000'})
    page = entrar_como(MOTORISTA)
    chamadas = []

    def bloquear_google(rota):
        chamadas.append(rota.request.url)
        rota.abort()

    page.route('https://maps.googleapis.com/**', bloquear_google)
    for url in ('/', '/caronas/oferecer/'):
        page.goto(url)
        page.locator('#id_origem').fill('terminal')
        page.get_by_role('button', name='Estação Central').click()
        expect(page.locator('#id_origem_lat')).to_have_value('-6.112000')
    assert not chamadas
    with page.expect_request('https://maps.googleapis.com/**'):
        page.locator('#id_origem').fill('Lugar inexistente')
