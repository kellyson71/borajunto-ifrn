# Testes E2E (ponta a ponta)

Estes testes abrem um navegador de verdade e usam o BoraJunto como um aluno usaria: clicando, preenchendo formulários e conferindo o que aparece na tela.

Você **não precisa** deixar o `runserver` ligado nem ter dados no banco. Cada teste sobe o próprio servidor, usa um banco novo e vazio, e o seu `db.sqlite3` não é tocado.

## 1. Preparar (só na primeira vez)

```bash
uv sync                                # instala o projeto e as ferramentas de teste
uv run playwright install chromium     # baixa o navegador usado nos testes
```

## 2. Rodar

```bash
uv run pytest
```

No fim aparece algo como `20 passed`. Pronto.

## Outras formas úteis

| Quero… | Comando |
|---|---|
| **Ver o navegador** fazendo os testes | `uv run pytest --headed --slowmo 500` |
| Rodar só um arquivo | `uv run pytest e2e/test_buscar_carona.py` |
| Rodar só os testes com uma palavra no nome | `uv run pytest -k aceita` |
| Ver o nome de cada teste enquanto roda | `uv run pytest -v` |
| Parar no primeiro erro | `uv run pytest -x` |

`--slowmo 500` faz cada ação esperar meio segundo, para dar tempo de acompanhar.

## Quando um teste falha

O pytest mostra qual teste falhou e o que era esperado. Além disso, salva em `e2e/resultados/` uma pasta por teste que falhou, com:

- `test-failed-1.png`: print da tela no momento da falha;
- `trace.zip`: a gravação do teste, passo a passo. Para abrir:

```bash
uv run playwright show-trace e2e/resultados/<pasta-do-teste>/trace.zip
```

O trace mostra cada clique, a tela antes e depois e o HTML da página. Normalmente é o jeito mais rápido de entender o erro.

## O que é testado

| Arquivo | Fluxo |
|---|---|
| `test_jornada_completa.py` | A jornada inteira, com motorista e passageiro ao mesmo tempo: publicar → buscar → pedir vaga → aceitar → vaga confirmada |
| `test_postar_carona.py` | Publicação direta ou com revisão da rota simulada, horário no passado e campos obrigatórios |
| `test_buscar_carona.py` | Lista da tela inicial; busca por origem, destino e data; busca sem resultado e "Limpar filtros"; o motorista não vê a própria carona; carona que já passou não aparece |
| `test_solicitar_e_aceitar.py` | Pedir vaga e notificar o motorista; pedido repetido; aceitar; recusar; última vaga lota a carona e ela some da busca |
| `test_login.py` | Login com sucesso; senha errada; matrícula sem vínculo ativo; página protegida manda para o login |

## Como o login funciona nos testes

O login de verdade passa pelo SUAP. Nos testes o SUAP **não é chamado**: o `conftest.py` troca a chamada ao SUAP por uma versão falsa que conhece só estes alunos de mentira:

| Aluno | Matrícula | Senha |
|---|---|---|
| Ana Motorista | 20241001 | senha-da-ana |
| Bruno Passageiro | 20241002 | senha-do-bruno |
| Carla Passageira | 20241003 | senha-da-carla |
| Davi Egresso (sem vínculo ativo) | 20241999 | senha-do-ex-aluno |

O resto do login é o código real: a tela, o `SuapBackend` e a criação do perfil.

## Escrevendo um teste novo

Crie um arquivo `e2e/test_<assunto>.py`. As ferramentas prontas ficam no `conftest.py`:

```python
from playwright.sync_api import expect
from conftest import MOTORISTA, PASSAGEIRO, criar_carona, pedir_vaga, mensagem


def test_exemplo(entrar_como):
    carona = criar_carona(MOTORISTA, 'Zona Norte', 'IFRN Central')  # dado pronto, direto no banco
    page = entrar_como(PASSAGEIRO)                                  # abre o navegador já logado

    page.goto(f'/caronas/{carona.pk}/')
    page.get_by_role('button', name='Solicitar vaga').click()

    expect(mensagem(page)).to_contain_text('Vaga solicitada.')
```

- `entrar_como(aluno)` abre uma janela separada já logada. Chame duas vezes para ter duas pessoas no mesmo teste.
- `criar_carona(...)` e `pedir_vaga(...)` criam dados direto no banco, para o teste começar no ponto que interessa.
- `mensagem(page)` é a mensagem verde ou vermelha que aparece depois de uma ação.
- Prefira achar os elementos pelo texto que o usuário vê (`get_by_role`, `get_by_label`, `get_by_text`), não por classes CSS.

## Problemas comuns

- **`playwright install` falha ou o navegador não abre:** rode os testes com o Chrome instalado no computador: `uv run pytest --browser-channel chrome`.
- **`ModuleNotFoundError: playwright`:** faltou o `uv sync`.
- Os testes unitários de antes continuam rodando com `uv run python manage.py test`; eles não incluem estes testes E2E.
