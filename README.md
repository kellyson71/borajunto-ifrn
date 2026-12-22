<p align="center">
  <img src="docs/visual/banner.png" alt="E se o BoraJunto tivesse a cara do IF? Uma ideia de visual baseada na identidade do IFRN." width="100%">
</p>

# BoraJunto, versão IFRN

O BoraJunto é um app de caronas entre estudantes. Quem vai de carro publica a carona, quem precisa ir procura uma e pede a vaga. A gente fez ele no Projeto Integrador, em Django.

Este repositório é um fork meu, com uma ideia de como o app ficaria se já tivesse nascido com a identidade visual do IF. Ela veio do feedback da nossa apresentação: o app é para estudantes do IFRN, mas o visual não lembrava o IFRN em nada. Outro ponto era o botão de sair, fácil demais de tocar sem querer. As funções continuam as mesmas, o que mudou foi a interface.

O projeto original é o [vMatheusCouto/borajunto](https://github.com/vMatheusCouto/borajunto), e o app no ar é o [borajunto.vercel.app](https://borajunto.vercel.app), ainda com o visual antigo.

## Antes e agora

![Início e perfil do app, antes em azul e agora em verde e vermelho](docs/visual/antes-e-agora.png)

## As telas

| Início | Minhas viagens | Detalhes da carona | Perfil |
|:---:|:---:|:---:|:---:|
| ![Tela de início com a busca de caronas](docs/visual/inicio.png) | ![Minhas viagens, com um pedido de vaga para responder](docs/visual/viagens.png) | ![Detalhes da carona, com percurso e vagas](docs/visual/detalhe.png) | ![Perfil do estudante e opções da conta](docs/visual/perfil.png) |

No computador as telas aproveitam a largura, em vez de só esticar a versão do celular:

![Início no computador](docs/visual/inicio-computador.png)

![Detalhes da carona no computador](docs/visual/detalhe-computador.png)

As pessoas e caronas dos prints são inventadas.

## De onde veio o visual

As cores e a fonte saíram do [manual de identidade visual dos setores do IFRN](https://portal.ifrn.edu.br/documents/464/Manual_de_Identidade_Visual_dos_Setores_do_IFRN.pdf): verde `#2f9e41`, vermelho `#cd191e` e Open Sans. Em textos e botões o verde é um pouco mais escuro, `#1c7430`, porque o original com letra branca fica difícil de ler.

A marca do IF é feita de quadrados e um círculo, e dava para usar isso como mais do que enfeite. No app, cada forma quer dizer alguma coisa:

- o quadrado é um lugar: o ponto de saída ou uma vaga no carro;
- o círculo vermelho é o motorista ou o destino;
- a linha verde é o caminho entre um e outro.

Por isso dá para bater o olho no desenho das vagas e saber quantas ainda estão livres.

## O que mudou no uso

- No início, a busca vem primeiro. As caronas aparecem separadas por dia, com o horário grande.
- Em Minhas viagens, aceitar um pedido chama atenção. Recusar e cancelar ficaram mais quietos.
- Nos detalhes, o percurso e a situação da sua reserva ficam no topo. Cancelar a reserva pede confirmação.
- No perfil, as opções foram separadas por assunto. Sair da conta fica só ali, no fim da página, e também pede confirmação.

## Bom saber

Isto é um trabalho de estudantes, não um aplicativo oficial do IFRN. A logo da instituição não aparece no app porque o uso dela tem regras próprias.

**Equipe do BoraJunto:** Almerinda, Kellyson, Klebeson e Matheus  
**Orientador:** Prof. Thiago Henrique

---

Daqui para baixo é a documentação do projeto, que vale para as duas versões.

## Escopo do MVP

- Login institucional via SUAP. O acesso é bloqueado quando o SUAP identifica um estudante menor de 18 anos.
- Perfil com foto, apresentação e preferência de lembretes, e perfil público de cada estudante
- Publicação, edição e cancelamento de caronas, com rota calculada pelo Google Maps e pontos de referência da cidade
- Busca por origem, destino e data, e reservas que o motorista aceita ou recusa
- Início e conclusão da carona pelo motorista. Quando a carona muda, os passageiros confirmam que viram a alteração.
- Chat de texto entre motorista e passageiros confirmados. Após a conclusão, a conversa fica disponível para leitura. O cancelamento encerra o acesso.
- Notificações internas e push, lembrete diário das 5h e histórico
- Avaliação do motorista pelos passageiros a cada carona concluída, com reputação calculada pela média das notas
- Denúncias de usuários, caronas e avaliações, com acompanhamento em "Minhas denúncias" e moderação pelo Django Admin (suspensão de conta, cancelamento de carona ou remoção de avaliação)
- Preferências de acessibilidade e páginas de termos, privacidade e dados do SUAP

Fora do MVP: app móvel nativo, localização em tempo real e pagamentos.

## Casos de uso

![Diagrama de casos de uso](docs/diagrama-casos-de-uso.png)

Fonte em [`docs/diagrama-casos-de-uso.drawio`](docs/diagrama-casos-de-uso.drawio) e [`docs/diagrama-casos-de-uso.puml`](docs/diagrama-casos-de-uso.puml).

## Diagrama entidade-relacionamento

![Diagrama entidade-relacionamento](docs/diagrama-er.png)

Fonte em [`docs/diagrama-er.drawio`](docs/diagrama-er.drawio).

## Modelo lógico

![Modelo lógico do banco de dados](docs/modelo-logico.png)

Fonte em [`docs/modelo-logico.drawio`](docs/modelo-logico.drawio) e [`docs/modelo-logico.mmd`](docs/modelo-logico.mmd).

## Diagrama de classes

![Diagrama de classes](docs/diagrama-de-classes.png)

Fonte em [`docs/diagrama-de-classes.drawio`](docs/diagrama-de-classes.drawio).

## Como rodar

Requer Python 3.14 e [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Para ter rota, distância e duração na publicação, copie o `.env.example` para `.env`, preencha as duas chaves do Google Maps e execute:

```bash
uv run --env-file .env python manage.py runserver
```

No deploy, defina duas chaves nas variáveis de ambiente. Use `GOOGLE_MAPS_BROWSER_KEY` para Maps JavaScript e Places, com restrição aos domínios autorizados. Use `GOOGLE_MAPS_SERVER_KEY` para a Routes API, com restrição ao IP de saída do servidor quando disponível. O cálculo de rotas fica habilitado quando ambas as chaves estão configuradas.

Na busca e na oferta, as sugestões priorizam os locais das últimas dez caronas do próprio motorista e 56 pontos de Pau dos Ferros editáveis no admin. O Google só é consultado se não houver resultado local ou se a pessoa abrir o mapa. Ao revisar o mesmo rascunho sem paradas extras, mudar apenas o horário ou as vagas reaproveita a rota. A partir da migração `caronas.0007`, o cálculo da rota também devolve os trechos posteriores ao ponto de encontro. A tela de solicitação exibe esses trechos sem recalcular a rota. Para caronas sem esses dados, há um link para consultar uma sugestão no Google Maps. O endereço de origem e a rota completa ficam disponíveis para o motorista e quem teve a vaga confirmada.

A migração `caronas.0006` carrega os pontos a partir de dados dos [colaboradores do OpenStreetMap](https://www.openstreetmap.org/copyright) sob a licença ODbL. O IFRN usa o ponto de entrada já cadastrado no projeto.

Para gerar os lembretes localmente, execute `uv run python manage.py enviar_lembretes`.

O botão “Entrar com o SUAP” inicia o OAuth com `SUAP_CLIENT_ID` e `SUAP_CLIENT_SECRET`. Sem essas credenciais ou se a autorização falhar, a mesma tela exibe matrícula e senha para autenticação JWT pela biblioteca [suapy](https://pypi.org/project/suapy/). Para apontar para outra instituição, defina `SUAP_URL`.

A Suapy 1.9 calcula a maioridade no login com os dados que o SUAP já envia. O prazo aproximado até os 18 anos aparece apenas na resposta de login, sem gravar o prazo ou o nascimento na sessão ou no banco. O perfil guarda somente `maior_de_idade`. O valor `False` bloqueia o acesso, inclusive em sessões SUAP existentes. `True` e `None` seguem a validação normal de vínculo e conta. Um primeiro login bloqueado por idade não cria conta. A página informativa fica em `/entrar/idade/`.

## Testes

```bash
uv run python manage.py test     # testes unitários
uv run pytest                    # testes E2E no navegador (Playwright)
```

Os testes E2E cobrem publicar, buscar, solicitar e aceitar carona. Como preparar e rodar: [`e2e/README.md`](e2e/README.md).

## Documentação

- [Documento técnico (PDF)](docs/documento-tecnico.pdf) · [DOCX](docs/documento-tecnico.docx) · [versão online](https://docs.google.com/document/d/1b8KSydmvHhX-QG3A-H45OCtBf2pQ6ZSLaj62nRPDUr4/edit?usp=sharing)
- [Protótipo no Figma](https://www.figma.com/design/U9l4leZCQWGA9rQyVIqIN6/Caronas-Estudantis?node-id=0-1)

## Produção na Vercel

O projeto usa `borajunto.settings_vercel` e a integração Neon. Defina
`DJANGO_SECRET_KEY` aleatória (mínimo de 50 caracteres), `DJANGO_DEBUG=0`,
`DJANGO_ALLOWED_HOSTS=borajunto.vercel.app` e `CRON_SECRET`. A Neon fornece
`DATABASE_URL`. Use o endereço direto `DATABASE_URL_UNPOOLED` para migrar.
Não inclua arquivos de ambiente no pacote.

Com as variáveis carregadas, confira o plano antes de aplicar as migrações.

```sh
export DJANGO_SETTINGS_MODULE=borajunto.settings_vercel
uv run python manage.py check --deploy
DATABASE_URL="$DATABASE_URL_UNPOOLED" uv run python manage.py migrate --plan
DATABASE_URL="$DATABASE_URL_UNPOOLED" uv run python manage.py migrate --noinput
uv run python manage.py collectstatic --noinput --clear
vercel deploy --prod --skip-domain
```

Valide a entrada e os arquivos estáticos antes de promover o deploy. A rotação
da chave encerra sessões antigas. O HSTS vale para o host da aplicação, sem
incluir subdomínios ou solicitar inclusão permanente na lista dos navegadores.

A Vercel chama `/interno/lembretes/` uma vez por dia, às 08h UTC (05h de
Fortaleza), com `CRON_SECRET`. O plano Hobby pode executar em qualquer minuto
dessa hora. A rotina cobre as saídas até as 6h do dia seguinte.
Para reservas de última hora, o app também verifica a próxima hora ao
abrir o início ou as notificações e ao confirmar uma vaga. Cada pessoa
recebe no máximo um lembrete por carona.
