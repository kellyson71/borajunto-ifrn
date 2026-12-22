"""Login pelo SUAP (simulado), feito pela tela de entrada."""
from playwright.sync_api import expect

from conftest import MOTORISTA, SEM_VINCULO, abrir_matricula, entrar


def test_aluno_ativo_entra_e_ve_a_tela_inicial(abrir_navegador, base_url):
    page = abrir_navegador()

    entrar(page, MOTORISTA)

    expect(page).to_have_url(f'{base_url}/')
    expect(page.get_by_role('heading', name=MOTORISTA.primeiro_nome)).to_be_visible()
    expect(page.get_by_role('link', name='Oferecer carona')).to_be_visible()


def test_senha_errada_mostra_erro_e_nao_entra(abrir_navegador, base_url):
    page = abrir_navegador()
    abrir_matricula(page)

    page.get_by_label('Matrícula').fill(MOTORISTA.matricula)
    page.get_by_label('Senha', exact=True).fill('senha-errada')
    page.get_by_label('Li e aceito').check()
    page.get_by_role('button', name='Entrar').click()

    expect(page.get_by_role('alert')).to_have_text('Matrícula ou senha incorretas.')
    expect(page.locator('#id_password')).to_be_visible()


def test_matricula_sem_vinculo_ativo_e_barrada(abrir_navegador):
    page = abrir_navegador()
    abrir_matricula(page)

    page.get_by_label('Matrícula').fill(SEM_VINCULO.matricula)
    page.get_by_label('Senha', exact=True).fill(SEM_VINCULO.senha)
    page.get_by_label('Li e aceito').check()
    page.get_by_role('button', name='Entrar').click()

    expect(page.get_by_role('alert')).to_have_text('Sua matrícula não tem vínculo de aluno ativo no SUAP.')


def test_quem_nao_entrou_e_mandado_para_o_login(abrir_navegador):
    page = abrir_navegador()

    page.goto('/caronas/viagens/')

    expect(page.get_by_role('button', name='Entrar com o SUAP')).to_be_visible()
    expect(page.locator('#id_password')).to_have_count(0)


def test_cancelar_oauth_libera_entrada_com_matricula(abrir_navegador, settings, base_url):
    from urllib.parse import parse_qs, urlsplit

    settings.SUAP_CLIENT_ID = settings.SUAP_CLIENT_SECRET = 'teste'
    settings.SUAP_URL = 'https://suap.ifrn.edu.br'
    settings.SUAP_REDIRECT_URI = base_url + '/entrar/suap/retorno/'
    page = abrir_navegador()
    page.route('https://suap.ifrn.edu.br/**', lambda rota: rota.fulfill(content_type='text/html', body='SUAP simulado'))
    page.goto('/entrar/?next=/perfil/')
    expect(page.locator('#id_password')).to_have_count(0)
    with page.expect_request('https://suap.ifrn.edu.br/o/authorize/**') as autorizacao:
        page.get_by_label('Li e aceito').check()
        page.get_by_role('button', name='Entrar com o SUAP').click()
    estado = parse_qs(urlsplit(autorizacao.value.url).query)['state'][0]
    page.goto(f'/entrar/suap/retorno/?error=access_denied&state={estado}')
    page.get_by_label('Matrícula').fill(MOTORISTA.matricula)
    page.get_by_label('Senha', exact=True).fill(MOTORISTA.senha)
    page.get_by_label('Li e aceito').check()
    page.get_by_role('button', name='Entrar', exact=True).click()
    expect(page).to_have_url(f'{base_url}/perfil/')


def test_sem_aceitar_os_termos_nao_entra(abrir_navegador, base_url):
    page = abrir_navegador()
    abrir_matricula(page)

    page.get_by_label('Matrícula').fill(MOTORISTA.matricula)
    page.get_by_label('Senha', exact=True).fill(MOTORISTA.senha)
    page.get_by_label('Li e aceito').uncheck()
    page.get_by_role('button', name='Entrar').click()

    expect(page.get_by_role('alert')).to_have_text('Aceite os termos para entrar.')
    expect(page.locator('#id_password')).to_be_visible()


def test_termos_na_mesma_aba_preservam_destino(abrir_navegador, settings):
    settings.SUAP_CLIENT_ID = settings.SUAP_CLIENT_SECRET = 'teste'
    page = abrir_navegador()
    page.goto('/entrar/?next=/caronas/viagens/%3Faba%3Dofereci')
    page.get_by_role('link', name='termos de uso e privacidade').click()
    expect(page.get_by_role('heading', name='Termos de uso e privacidade')).to_be_visible()
    page.get_by_role('link', name='Voltar ao login').click()
    expect(page.locator('input[name=next]')).to_have_value('/caronas/viagens/?aba=ofereci')
    expect(page.get_by_role('button', name='Entrar com o SUAP')).to_be_visible()
    assert len(page.context.pages) == 1


def test_sem_oauth_mostra_matricula_na_tela_inicial(abrir_navegador, base_url):
    page = abrir_navegador()
    page.goto('/entrar/?next=/perfil/')
    expect(page.locator('#id_password')).to_have_count(0)
    page.get_by_label('Li e aceito').check()
    page.get_by_role('button', name='Entrar com o SUAP').click()
    expect(page.locator('.carona')).to_be_visible()
    expect(page.get_by_text('Caronas entre estudantes do IFRN.')).to_be_visible()
    expect(page.get_by_role('status')).to_contain_text('autorização pelo SUAP')
    expect(page.get_by_label('Li e aceito')).to_be_checked()
    page.get_by_label('Matrícula').fill(MOTORISTA.matricula)
    page.get_by_label('Senha', exact=True).fill(MOTORISTA.senha)
    page.get_by_role('button', name='Entrar', exact=True).click()
    expect(page).to_have_url(f'{base_url}/perfil/')
