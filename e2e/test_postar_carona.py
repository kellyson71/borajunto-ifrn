"""Motorista publica uma carona com ou sem revisão da rota."""
from datetime import timedelta

from django.utils import timezone
from playwright.sync_api import expect

from conftest import MOTORISTA, mensagem


def preencher_trajeto(page, origem, destino, data, horario='08:00'):
    page.get_by_label('De onde você sai?').fill(origem)
    page.get_by_label('Para onde vai?').fill(destino)
    page.get_by_label('Ponto de encontro', exact=True).fill('Portão principal')
    page.get_by_label('Data').fill(data.strftime('%Y-%m-%d'))
    page.get_by_label('Horário').fill(horario)


def test_motorista_publica_carona_e_ela_aparece_em_minhas_viagens(entrar_como):
    page = entrar_como(MOTORISTA)
    amanha = timezone.localdate() + timedelta(days=1)

    page.get_by_role('link', name='Oferecer carona').click()
    preencher_trajeto(page, 'Zona Norte', 'IFRN Central', amanha)

    page.get_by_role('button', name='Mais vagas').click()  # 3 → 4
    page.get_by_text('Observações (opcional)').click()
    page.get_by_label('Observações').fill('Saio pontualmente.')
    page.get_by_role('button', name='Publicar carona').click()

    expect(mensagem(page)).to_contain_text('Carona publicada.')
    carona = page.get_by_role('article', name='Carona Zona Norte para IFRN Central')
    expect(carona).to_contain_text('08:00')
    expect(carona).to_contain_text('0 de 4 vagas ocupadas')
    expect(carona.get_by_role('form')).to_have_count(0)
    carona.get_by_text('Detalhes da carona').click()
    expect(carona).to_contain_text('Saio pontualmente.')


def test_carona_com_horario_no_passado_nao_pode_ser_publicada(entrar_como):
    page = entrar_como(MOTORISTA)
    ontem = timezone.localdate() - timedelta(days=1)

    page.goto('/caronas/oferecer/')
    preencher_trajeto(page, 'Zona Norte', 'IFRN Central', ontem)

    page.get_by_role('button', name='Publicar carona').click()
    expect(page.locator('#id_data:invalid')).to_have_count(1)
    expect(page.get_by_role('heading', name='Oferecer carona')).to_be_visible()


def test_campos_obrigatorios_do_trajeto(entrar_como):
    page = entrar_como(MOTORISTA)

    page.goto('/caronas/oferecer/')
    page.get_by_role('button', name='Publicar carona').click()

    expect(page.locator('input:required:invalid')).to_have_count(5)
    expect(page.get_by_role('heading', name='Oferecer carona')).to_be_visible()


def test_publica_apos_revisar_rota(entrar_como, settings, monkeypatch):
    from caronas import rotas

    settings.GOOGLE_MAPS_BROWSER_KEY = 'navegador'
    settings.GOOGLE_MAPS_SERVER_KEY = 'servidor'
    monkeypatch.setattr(rotas, 'calcular', lambda *args, **kwargs: rotas.Rota(12000, 900, 'abc'))
    page = entrar_como(MOTORISTA)
    page.route('https://maps.googleapis.com/**', lambda rota: rota.abort())
    page.goto('/caronas/oferecer/')
    preencher_trajeto(page, 'Centro', 'IFRN', timezone.localdate() + timedelta(days=1))
    for nome, lat in [('origem', -6.11), ('destino', -6.09), ('ponto_encontro', -6.12)]:
        for eixo, valor in [('lat', lat), ('lng', -38.2)]:
            page.locator(f'#id_{nome}_{eixo}').evaluate('(campo, valor) => campo.value = valor', valor)
    page.get_by_role('button', name='Mais vagas').click()
    page.get_by_role('button', name='Revisar rota').click()
    expect(page.locator('#mapa-rota')).to_be_visible()
    expect(page.locator('#id_vagas')).to_have_value('4')
    expect(page.locator('.resumo-vagas')).to_contain_text('4 vagas')
    page.evaluate('scrollTo(0, document.documentElement.scrollHeight)')
    expect(page.get_by_role('button', name='Publicar carona')).not_to_have_class('botao aguardando')
    page.get_by_role('button', name='Publicar carona').click()
    expect(page.get_by_role('article', name='Carona Centro para IFRN')).to_contain_text('0 de 4 vagas ocupadas')
