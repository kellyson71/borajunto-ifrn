"""Sair da conta fica só no Perfil e pede confirmação."""
from playwright.sync_api import expect

from conftest import PASSAGEIRO


def test_sair_pede_confirmacao(entrar_como, base_url):
    page = entrar_como(PASSAGEIRO)
    expect(page.get_by_role('button', name='Sair')).to_have_count(0)

    page.goto('/perfil/')
    page.get_by_role('button', name='Sair da conta').click()
    janela = page.get_by_role('dialog', name='Sair da conta?')
    janela.get_by_role('button', name='Continuar aqui').click()
    expect(janela).to_be_hidden()
    expect(page).to_have_url(f'{base_url}/perfil/')

    page.get_by_role('button', name='Sair da conta').click()
    janela.get_by_role('button', name='Sair', exact=True).click()
    expect(page.get_by_role('button', name='Entrar com o SUAP')).to_be_visible()
