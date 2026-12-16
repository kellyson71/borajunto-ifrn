"""Base dos testes E2E: servidor Django de teste, SUAP simulado e login pela tela.

Cada teste roda num banco novo e vazio (o db.sqlite3 do projeto não é tocado) e
num servidor que o pytest-django sobe sozinho. O SUAP nunca é chamado: a função
``suapy.autenticar`` é trocada por uma versão falsa que conhece só os alunos abaixo.
"""
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest
import suapy
from playwright.sync_api import Page, expect

# O Playwright síncrono roda um event loop na thread dos testes; sem isso o Django
# recusa consultas ao banco feitas pelos testes (SynchronousOnlyOperation).
os.environ.setdefault('DJANGO_ALLOW_ASYNC_UNSAFE', 'true')


@dataclass(frozen=True)
class Aluno:
    matricula: str
    senha: str
    nome: str
    ativo: bool = True

    @property
    def primeiro_nome(self):
        return self.nome.split()[0]


MOTORISTA = Aluno('20241001', 'senha-da-ana', 'Ana Motorista')
PASSAGEIRO = Aluno('20241002', 'senha-do-bruno', 'Bruno Passageiro')
OUTRO_PASSAGEIRO = Aluno('20241003', 'senha-da-carla', 'Carla Passageira')
SEM_VINCULO = Aluno('20241999', 'senha-do-ex-aluno', 'Davi Egresso', ativo=False)
ALUNOS = {a.matricula: a for a in (MOTORISTA, PASSAGEIRO, OUTRO_PASSAGEIRO, SEM_VINCULO)}


def autenticar_falso(usuario, senha, url_base=None, timeout=None):
    """Imita o suapy.autenticar: devolve o perfil do aluno ou recusa o login."""
    aluno = ALUNOS.get(usuario)
    if aluno is None or aluno.senha != senha:
        raise suapy.SuapAuthError('Matrícula ou senha inválidas.')
    vinculo = suapy.Vinculo(identificador=aluno.matricula, tipo='Aluno', campus='CNAT',
                            ativo=aluno.ativo, curso='Tecnologia em Sistemas para Internet')
    return suapy.Perfil(matricula=aluno.matricula, nome=aluno.nome,
                        email=f'{aluno.matricula}@escolar.ifrn.edu.br', campus='CNAT',
                        tipo_usuario='Aluno', foto='', vinculos=(vinculo,))


@pytest.fixture(autouse=True)
def suap_falso(monkeypatch, settings):
    settings.SUAP_CLIENT_ID = settings.SUAP_CLIENT_SECRET = ""
    # O servidor de teste roda numa thread deste mesmo processo, então a troca vale para ele.
    monkeypatch.setattr('contas.backends.suapy.autenticar', autenticar_falso)


@pytest.fixture(autouse=True)
def _banco(transactional_db):
    """Banco limpo a cada teste, visível para o servidor de teste."""


@pytest.fixture(scope='session')
def base_url(live_server):
    return live_server.url


@pytest.fixture
def abrir_navegador(new_context):
    """Abre uma janela anônima nova (cookies separados), uma por pessoa no teste."""
    def abrir():
        contexto = new_context(locale='pt-BR', timezone_id='America/Recife')
        # As fontes do Google não interessam aos testes: bloquear deixa tudo offline e rápido.
        contexto.route(re.compile(r'https://fonts\.(googleapis|gstatic)\.com/.*'), lambda rota: rota.abort())
        return contexto.new_page()
    return abrir


def abrir_matricula(page: Page):
    page.goto('/entrar/')
    page.get_by_label('Li e aceito').check()
    page.get_by_role('button', name='Entrar com o SUAP').click()
    expect(page.get_by_label('Matrícula')).to_be_visible()


def entrar(page: Page, aluno: Aluno):
    abrir_matricula(page)
    page.get_by_label('Matrícula').fill(aluno.matricula)
    page.get_by_label('Senha', exact=True).fill(aluno.senha)
    page.get_by_label('Li e aceito').check()
    page.get_by_role('button', name='Entrar').click()
    expect(page.get_by_role('heading', name=aluno.primeiro_nome)).to_be_visible()


@pytest.fixture
def entrar_como(abrir_navegador):
    """Abre uma janela e faz login pela tela, como o aluno faria."""
    def _entrar(aluno: Aluno) -> Page:
        page = abrir_navegador()
        entrar(page, aluno)
        return page
    return _entrar


# ------------------------------------------------------------------ massa de dados pelo ORM

def amanha_as(hora='08:00'):
    """Data e hora de amanhã no fuso do projeto, já com fuso (aware)."""
    from django.utils import timezone

    h, m = map(int, hora.split(':'))
    dia = timezone.localdate() + timedelta(days=1)
    return timezone.make_aware(datetime(dia.year, dia.month, dia.day, h, m))


def usuario(aluno: Aluno):
    """Usuário do Django para o aluno, para montar dados sem passar pela tela."""
    from django.contrib.auth import get_user_model

    first, _, last = aluno.nome.partition(' ')
    user, _ = get_user_model().objects.get_or_create(
        username=aluno.matricula, defaults={'first_name': first, 'last_name': last})
    return user


def criar_carona(motorista: Aluno, origem, destino, vagas=3, quando=None, ponto='Portão principal'):
    from caronas.models import Carona

    return Carona.objects.create(
        motorista=usuario(motorista), origem=origem, destino=destino, ponto_encontro=ponto,
        data_hora=quando or amanha_as(), vagas=vagas)


def pedir_vaga(carona, passageiro: Aluno):
    from caronas.models import Reserva

    return Reserva.objects.create(carona=carona, passageiro=usuario(passageiro))


def mensagem(page: Page):
    """Mensagem de retorno do Django (sucesso ou erro) exibida depois de uma ação."""
    return page.locator('ul.mensagens')
