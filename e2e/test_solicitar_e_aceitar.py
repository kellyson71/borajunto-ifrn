"""Passageiro pede vaga; motorista aceita ou recusa; ambos são avisados."""
from playwright.sync_api import expect

from conftest import MOTORISTA, OUTRO_PASSAGEIRO, PASSAGEIRO, criar_carona, mensagem, pedir_vaga


def abrir_carona(page, origem):
    page.goto('/')
    page.locator('.lista .card').filter(has_text=origem).click()


def solicitacao_de(page, carona, aluno):
    bloco = page.get_by_role('article', name=f'Carona {carona.origem} para {carona.destino}')
    return bloco.get_by_role('form', name=f'Pedido de {aluno.nome}')


def test_passageiro_solicita_vaga_e_motorista_e_notificado(entrar_como):
    criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central')
    passageiro = entrar_como(PASSAGEIRO)

    abrir_carona(passageiro, 'Portão principal')
    expect(passageiro.get_by_role('list', name='3 de 3 vagas livres')).to_be_visible()
    passageiro.get_by_role('button', name='Solicitar vaga').click()

    expect(mensagem(passageiro)).to_contain_text('Vaga solicitada.')
    pedido = passageiro.get_by_role('article', name='Carona Portão principal para IFRN Central')
    expect(pedido).to_contain_text('Aguardando')
    expect(pedido.get_by_role('button', name='Cancelar reserva')).to_be_visible()

    motorista = entrar_como(MOTORISTA)
    motorista.get_by_role('link', name='Notificações').click()
    expect(motorista.get_by_text('Bruno Passageiro pediu uma vaga em Portão principal → IFRN Central.')).to_be_visible()


def test_detalhe_mostra_que_o_pedido_aguarda_resposta(entrar_como):
    carona = criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central')
    pedir_vaga(carona, PASSAGEIRO)
    passageiro = entrar_como(PASSAGEIRO)

    passageiro.goto(f'/caronas/{carona.pk}/')

    expect(passageiro.get_by_text('Aguardando a resposta do motorista.')).to_be_visible()
    expect(passageiro.get_by_role('button', name='Solicitar vaga')).to_have_count(0)


def test_pedido_repetido_na_mesma_carona_e_bloqueado(entrar_como):
    """Duas abas abertas no detalhe: a segunda tentativa não cria outro pedido."""
    criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central')
    aba1 = entrar_como(PASSAGEIRO)
    abrir_carona(aba1, 'Portão principal')
    aba2 = aba1.context.new_page()
    aba2.goto(aba1.url)

    aba1.get_by_role('button', name='Solicitar vaga').click()
    expect(mensagem(aba1)).to_contain_text('Vaga solicitada.')
    aba2.get_by_role('button', name='Solicitar vaga').click()

    expect(mensagem(aba2)).to_contain_text('Você já solicitou uma vaga nessa carona.')


def test_motorista_aceita_e_passageiro_ve_a_vaga_confirmada(entrar_como):
    carona = criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central')
    pedir_vaga(carona, PASSAGEIRO)
    motorista = entrar_como(MOTORISTA)

    motorista.goto('/caronas/viagens/')
    solicitacao_de(motorista, carona, PASSAGEIRO).get_by_role('button', name='Aceitar').click()

    expect(mensagem(motorista)).to_contain_text('Vaga confirmada.')
    bloco = motorista.get_by_role('article', name='Carona Zona Norte para IFRN Central')
    expect(bloco).to_contain_text('1 de 3 vagas ocupadas')
    expect(bloco.get_by_role('form')).to_have_count(0)
    expect(bloco.get_by_role('link', name=PASSAGEIRO.nome)).to_be_visible()

    passageiro = entrar_como(PASSAGEIRO)
    passageiro.goto('/caronas/viagens/?aba=solicitei')
    expect(passageiro.get_by_role('article', name='Carona Zona Norte para IFRN Central')).to_contain_text('Confirmada')
    passageiro.goto('/notificacoes/')
    expect(passageiro.get_by_text('Sua vaga em Portão principal → IFRN Central foi confirmada.')).to_be_visible()


def test_motorista_recusa_e_passageiro_e_avisado(entrar_como):
    carona = criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central')
    pedir_vaga(carona, PASSAGEIRO)
    motorista = entrar_como(MOTORISTA)

    motorista.goto('/caronas/viagens/')
    solicitacao_de(motorista, carona, PASSAGEIRO).get_by_role('button', name='Recusar').click()

    expect(mensagem(motorista)).to_contain_text('Solicitação recusada.')
    expect(motorista.get_by_role('article', name='Carona Zona Norte para IFRN Central')).to_contain_text('0 de 3 vagas ocupadas')

    passageiro = entrar_como(PASSAGEIRO)
    passageiro.goto('/caronas/viagens/?aba=solicitei')
    expect(passageiro.get_by_role('article', name='Carona Portão principal para IFRN Central')).to_contain_text('Recusada')
    passageiro.goto('/notificacoes/')
    expect(passageiro.get_by_text('Sua vaga em Portão principal → IFRN Central foi recusada.')).to_be_visible()


def test_ultima_vaga_aceita_lota_a_carona_e_tira_ela_da_busca(entrar_como):
    carona = criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central', vagas=1)
    pedir_vaga(carona, PASSAGEIRO)
    pedir_vaga(carona, OUTRO_PASSAGEIRO)
    motorista = entrar_como(MOTORISTA)

    motorista.goto('/caronas/viagens/')
    solicitacao_de(motorista, carona, PASSAGEIRO).get_by_role('button', name='Aceitar').click()

    bloco = motorista.get_by_role('article', name='Carona Zona Norte para IFRN Central')
    expect(bloco).to_contain_text('Lotada')
    expect(bloco).to_contain_text('1 de 1 vaga ocupada')
    expect(solicitacao_de(motorista, carona, OUTRO_PASSAGEIRO).get_by_role('button', name='Sem vagas')).to_be_disabled()

    outra = entrar_como(OUTRO_PASSAGEIRO)
    expect(outra.get_by_role('heading', name='Nenhuma carona encontrada')).to_be_visible()
