from playwright.sync_api import expect

from conftest import MOTORISTA


def test_viagens_sem_pedidos_ou_publicacoes(entrar_como):
    page = entrar_como(MOTORISTA)
    page.set_viewport_size({'width': 320, 'height': 568})
    page.goto('/caronas/viagens/')
    expect(page.get_by_role('heading', name='Nenhuma carona solicitada')).to_be_visible()
    page.get_by_role('link', name='Buscar caronas').click()
    expect(page.get_by_role('search')).to_be_visible()

    page.goto('/caronas/viagens/')
    page.get_by_role('link', name='Ofereci').click()
    expect(page.get_by_role('heading', name='Nenhuma carona publicada')).to_be_visible()
    page.get_by_role('link', name='Oferecer carona').click()
    expect(page.get_by_role('heading', name='Oferecer carona')).to_be_visible()
