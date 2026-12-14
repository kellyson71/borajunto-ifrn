"""Jornada principal, toda pela tela e com duas pessoas ao mesmo tempo:
motorista publica → passageiro busca e pede vaga → motorista aceita → passageiro vê a vaga confirmada.
"""
from datetime import timedelta

from django.utils import timezone
from playwright.sync_api import expect

from conftest import MOTORISTA, PASSAGEIRO, mensagem


def test_publicar_buscar_solicitar_e_aceitar_carona(entrar_como):
    motorista = entrar_como(MOTORISTA)
    passageiro = entrar_como(PASSAGEIRO)
    amanha = timezone.localdate() + timedelta(days=1)

    # 1. Motorista publica a carona
    motorista.get_by_role('link', name='Oferecer carona').click()
    motorista.get_by_label('Origem', exact=True).fill('Zona Norte')
    motorista.get_by_label('Destino', exact=True).fill('IFRN Central')
    motorista.get_by_label('Ponto de encontro').fill('Posto da Bernardo Vieira')
    motorista.get_by_label('Data').fill(amanha.strftime('%Y-%m-%d'))
    motorista.get_by_label('Horário').fill('07:10')
    motorista.get_by_role('button', name='Continuar').click()
    motorista.get_by_role('button', name='Publicar carona').click()
    expect(mensagem(motorista)).to_contain_text('Carona publicada.')

    # 2. Passageiro busca e abre a carona
    passageiro.goto('/')
    passageiro.get_by_role('textbox', name='Origem').fill('Zona Norte')
    passageiro.get_by_role('textbox', name='Destino').fill('IFRN')
    passageiro.get_by_label('Data').fill(amanha.strftime('%Y-%m-%d'))
    passageiro.get_by_role('button', name='Buscar caronas').click()
    card = passageiro.locator('.lista .card').filter(has_text='Zona Norte')
    expect(card).to_contain_text('07:10')
    expect(card).to_contain_text('encontro em Posto da Bernardo Vieira')
    card.click()

    # 3. Passageiro pede a vaga
    expect(passageiro.get_by_role('heading', name='Zona Norte → IFRN Central')).to_be_visible()
    passageiro.get_by_role('button', name='Solicitar vaga').click()
    expect(mensagem(passageiro)).to_contain_text('Vaga solicitada.')

    # 4. Motorista vê o pedido e aceita
    motorista.goto('/caronas/viagens/')
    bloco = motorista.get_by_role('region', name='Carona Zona Norte para IFRN Central')
    pedido = bloco.locator('li.solicitacao').filter(has_text=PASSAGEIRO.nome)
    expect(pedido).to_be_visible()
    pedido.get_by_role('button', name='Aceitar').click()
    expect(mensagem(motorista)).to_contain_text('Vaga confirmada.')
    expect(bloco).to_contain_text('2 de 3 vagas livres')

    # 5. Passageiro vê a vaga confirmada
    passageiro.goto('/caronas/viagens/?aba=solicitei')
    expect(passageiro.locator('li.solicitada').filter(has_text='Zona Norte → IFRN Central')).to_contain_text('Confirmada')
    passageiro.goto('/notificacoes/')
    expect(passageiro.get_by_text('Sua vaga em Zona Norte → IFRN Central foi confirmada.')).to_be_visible()
