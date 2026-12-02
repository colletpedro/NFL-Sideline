# ADR-013: publicação do hub de modelos no site

Status: proposto (01/12/2026). Direção aprovada pelo dono do projeto; aceito no merge do PR. Plano:
[docs/plans/model-hub-site-v1](../plans/model-hub-site-v1/PLAN.md). Depende do [ADR-012](012-model-hub-foundation.md)
e cumpre a decisão H-D2 (publicar previsões exige contrato versionado e ADR).

## Contexto

O hub tem três modelos com backtest walk-forward, champions no MLflow local e uma avaliação prospectiva congelada
(H-D15). Nada disso aparece no site, que é o primeiro contato de quem visita o portfólio. O site de produção é
estático (ADR-010) e lê só `web-ui/public/data`, cujo contrato `schemaVersion: 1` é escrito pelo exporter Java a
partir do PostgreSQL.

## Decisão

- Um exporter Python novo, `research/model_hub/publish.py` (`cli.py publish`), grava uma família de arquivos própria
  em `web-ui/public/data/models/`: `index.json` e um arquivo por modelo. O contrato é o
  [docs/model-hub-contract.md](../model-hub-contract.md), com `schemaVersion: 1` próprio e o campo
  `contract: "model-hub"`, independente do contrato dos snapshots.
- O exporter lê só o feature store, os champions e as execuções de backtest no MLflow local. Não acessa banco, rede
  nem Gemini. Ele escreve num diretório temporário e troca de forma atômica, e não reescreve arquivos quando só o
  `generatedAt` mudaria (o mesmo comportamento do exporter Java).
- A avaliação prospectiva publica as métricas acumuladas com intervalo de 95% por bootstrap pareado por jogo, além da
  série por semana.
- O web-ui ganha as rotas `/models` e `/models/:key`. Os arquivos do hub são estáticos também em desenvolvimento, então
  as páginas usam um cliente próprio (`services/modelHubClient.ts`), só GET, em vez do `NflDataClient`.
- A publicação é manual, como a dos snapshots: rodar `acquire`, `build` e `publish`, revisar o diff dos JSON e commitar.

## Regras públicas

- A diferença modelo − mercado nunca é rotulada como edge, vantagem ou valor. Ela sai sempre com o aviso de que o modelo
  superestima o mandante em cerca de 2,5 pp e não vê lesões nem quarterback, e diferenças acima de 10 pp levam a marca
  de provável informação que o modelo não tem (GUARDRAILS do hub).
- Sem probabilidade justa válida, o mercado aparece como ausente, nunca estimado.
- Não se publicam caminhos locais, IDs de execução do MLflow, prompts nem segredos. A proveniência pública fica na
  versão do champion, no algoritmo selecionado e nos prefixos dos hashes de parâmetros e de dados.

## Consequências

- O exporter Java, o snapshot `schemaVersion: 1`, a ETL, o core-api e o banco não mudam.
- Uma mudança incompatível no JSON do hub exige `schemaVersion: 2` do hub e suporte explícito no cliente.
- Os números do site envelhecem até a próxima publicação manual; a página mostra a semana dos dados.
