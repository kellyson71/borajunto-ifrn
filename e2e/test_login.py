"""Login pelo SUAP (simulado), feito pela tela de entrada."""
from playwright.sync_api import expect

from conftest import MOTORISTA, SEM_VINCULO, entrar


def test_aluno_ativo_entra_e_ve_a_tela_inicial(abrir_navegador, base_url):
    page = abrir_navegador()

    entrar(page, MOTORISTA)

    expect(page).to_have_url(f'{base_url}/')
    expect(page.get_by_text(f'Matrícula {MOTORISTA.matricula}')).to_be_visible()
    expect(page.get_by_role('link', name='Oferecer carona')).to_be_visible()


def test_senha_errada_mostra_erro_e_nao_entra(abrir_navegador, base_url):
    page = abrir_navegador()
    page.goto('/entrar/')

    page.get_by_label('Matrícula').fill(MOTORISTA.matricula)
    page.get_by_label('Senha', exact=True).fill('senha-errada')
    page.get_by_role('button', name='Entrar').click()

    expect(page.get_by_role('alert')).to_have_text('Matrícula ou senha incorretas.')
    expect(page).to_have_url(f'{base_url}/entrar/')


def test_matricula_sem_vinculo_ativo_e_barrada(abrir_navegador):
    page = abrir_navegador()
    page.goto('/entrar/')

    page.get_by_label('Matrícula').fill(SEM_VINCULO.matricula)
    page.get_by_label('Senha', exact=True).fill(SEM_VINCULO.senha)
    page.get_by_role('button', name='Entrar').click()

    expect(page.get_by_role('alert')).to_have_text('Sua matrícula não tem vínculo de aluno ativo no SUAP.')


def test_quem_nao_entrou_e_mandado_para_o_login(abrir_navegador):
    page = abrir_navegador()

    page.goto('/caronas/viagens/')

    expect(page.get_by_role('heading', name='Entrar')).to_be_visible()
