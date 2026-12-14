# BoraJunto

Aplicativo web de caronas estudantis, desenvolvido em Django como Projeto Integrador. Estudantes publicam e buscam caronas para a instituição, solicitam vagas e acompanham as reservas.

[Acessar o BoraJunto](https://borajunto.vercel.app)

**Equipe:** Almerinda, Kellyson, Klebeson e Matheus
**Orientador:** Prof. Thiago Henrique

## Escopo do MVP

- Login institucional via SUAP
- Publicação, edição e cancelamento de caronas
- Busca por origem, destino e data, e reservas que o motorista aceita ou recusa
- Notificações internas, lembrete 60 minutos antes da carona e histórico
- Avaliação por estrelas a cada carona concluída, com reputação calculada pela média das avaliações
- Denúncias, moderadas pelo Django Admin

Fora do MVP: app móvel nativo, chat, localização em tempo real, pagamentos e notificações push.

## Casos de uso

![Diagrama de casos de uso](docs/diagrama-casos-de-uso.png)

## Diagrama entidade-relacionamento

![Diagrama entidade-relacionamento](docs/diagrama-er.png)

Fonte em [`docs/diagrama-er.drawio`](docs/diagrama-er.drawio).

## Modelo lógico

![Modelo lógico do banco de dados](docs/modelo-logico.png)

Fonte em [`docs/modelo-logico.drawio`](docs/modelo-logico.drawio).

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

Para gerar os lembretes localmente, execute `uv run python manage.py enviar_lembretes`.

O login usa a matrícula e a senha do SUAP pela biblioteca [suapy](https://pypi.org/project/suapy/). Para apontar para outra instituição, defina `SUAP_URL`.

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
dessa hora. O comando gera avisos para as saídas dos próximos 60 minutos.
Ao abrir o início ou as notificações, o app também verifica as viagens do
usuário nessa janela. Sem acesso ao app, o cron diário não garante um aviso
para todas as saídas. Cada pessoa recebe no máximo um lembrete por carona.
