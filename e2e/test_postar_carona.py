"""Motorista publica uma carona em dois passos: trajeto e horário, depois vagas."""
from datetime import timedelta

from django.utils import timezone
from playwright.sync_api import expect

from conftest import MOTORISTA, mensagem


def preencher_trajeto(page, origem, destino, data, horario='08:00'):
    page.get_by_label('Origem', exact=True).fill(origem)
    page.get_by_label('Destino', exact=True).fill(destino)
    page.get_by_label('Ponto de encontro').fill('Portão principal')
    page.get_by_label('Data').fill(data.strftime('%Y-%m-%d'))
    page.get_by_label('Horário').fill(horario)
    page.get_by_role('button', name='Continuar').click()


def test_motorista_publica_carona_e_ela_aparece_em_minhas_viagens(entrar_como):
    page = entrar_como(MOTORISTA)
    amanha = timezone.localdate() + timedelta(days=1)

    page.get_by_role('link', name='Oferecer carona').click()
    preencher_trajeto(page, 'Zona Norte', 'IFRN Central', amanha)

    expect(page.get_by_text('Passo 2 de 2')).to_be_visible()
    page.get_by_role('button', name='Uma vaga a mais').click()  # 3 → 4
    page.get_by_label('Observações').fill('Saio pontualmente.')
    page.get_by_role('button', name='Publicar carona').click()

    expect(mensagem(page)).to_contain_text('Carona publicada.')
    carona = page.get_by_role('region', name='Carona Zona Norte para IFRN Central')
    expect(carona).to_contain_text('08:00')
    expect(carona).to_contain_text('4 de 4 vagas livres')
    expect(carona).to_contain_text('Nenhuma solicitação pendente')


def test_carona_com_horario_no_passado_nao_passa_do_primeiro_passo(entrar_como):
    page = entrar_como(MOTORISTA)
    ontem = timezone.localdate() - timedelta(days=1)

    page.goto('/caronas/oferecer/')
    preencher_trajeto(page, 'Zona Norte', 'IFRN Central', ontem)

    expect(page.get_by_role('alert')).to_have_text('A data e o horário precisam ser no futuro.')
    expect(page.get_by_text('Passo 1 de 2')).to_be_visible()


def test_campos_obrigatorios_do_trajeto(entrar_como):
    page = entrar_como(MOTORISTA)

    page.goto('/caronas/oferecer/')
    page.get_by_role('button', name='Continuar').click()

    expect(page.get_by_text('Este campo é obrigatório.')).to_have_count(5)
    expect(page.get_by_text('Passo 1 de 2')).to_be_visible()
