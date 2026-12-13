# BoraJunto

Aplicativo web de caronas estudantis, desenvolvido em Django como Projeto Integrador. Estudantes publicam e buscam caronas para a instituição, solicitam vagas, acompanham reservas e veem a rota no Google Maps.

**Equipe:** Almerinda, Kellyson, Klebeson e Matheus
**Orientador:** Prof. Thiago Henrique

## Escopo do MVP

- Login institucional via SUAP
- Publicação, edição e cancelamento de caronas, com rota, distância e duração pelo Google Maps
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

## Como rodar

Requer Python 3.14 e [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Os lembretes de 60 minutos antes da carona são gerados por um comando, que deve rodar a cada poucos minutos (por exemplo, no cron):

```bash
*/5 * * * * cd /caminho/do/borajunto && uv run python manage.py enviar_lembretes
```

### Login institucional

O BoraJunto usa [OAuthWeb da Suapy 1.7](https://kellyson71.github.io/suapy/#django-personalizado) para gerar o PKCE, validar o retorno e consultar o perfil. A aplicação mantém suas rotas para exigir o aceite antes do redirecionamento, validar o vínculo e preservar o destino escolhido.

 Cadastre um cliente confidencial do tipo Authorization code no SUAP com o endereço exato `https://borajunto.vercel.app/entrar/suap/retorno/`. Configure `SUAP_CLIENT_ID` e `SUAP_CLIENT_SECRET` no servidor e rode `python manage.py migrate` antes de publicar. O retorno usa o domínio e o protocolo da requisição. Se um proxy mudar esses dados, defina `SUAP_REDIRECT_URI` com a URL pública cadastrada. Use sessões no servidor. Para testes locais, cadastre um cliente separado com `http://127.0.0.1:8000/entrar/suap/retorno/` e acesse o site pelo mesmo endereço.

Execute `uv run --locked python manage.py test contas.test_oauth` para testar sem credenciais reais.

Sem as duas variáveis ou em falha técnica, a entrada alternativa usa matrícula e senha via JWT. Os dois métodos exigem aceite em cada entrada e vínculo de estudante ativo. Consulte `/termos/`.

## Documentação

- [Documento técnico (PDF)](docs/documento-tecnico.pdf) · [DOCX](docs/documento-tecnico.docx) · [versão online](https://docs.google.com/document/d/1b8KSydmvHhX-QG3A-H45OCtBf2pQ6ZSLaj62nRPDUr4/edit?usp=sharing)
- [Protótipo no Figma](https://www.figma.com/design/U9l4leZCQWGA9rQyVIqIN6/Caronas-Estudantis?node-id=0-1)
