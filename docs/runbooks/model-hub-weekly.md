# Rotina semanal do hub de modelos

Atualiza os dados e a avaliação prospectiva dos 6 modelos congelados (wp_pregame, ratings, ep, fg, fourth, wp_ingame) e
regenera os JSON do site. Implementação: `research/model_hub/refresh.py`.

## Quando rodar

Às terças, depois do Monday Night Football e depois de o nflverse atualizar o PBP da semana (costuma levar até a
manhã de terça). Rodar antes só publica dados incompletos.

## Antes do refresh: baixar e conferir o PBP da semana

`refresh --check` NÃO baixa nada (pula acquire e build): ele só enxerga os dados já adquiridos. Para saber se a semana
acabou de ser publicada pelo nflverse:

```bash
research/model_hub/.venv/bin/python research/model_hub/cli.py acquire --season <ano>
research/model_hub/.venv/bin/python research/model_hub/cli.py coverage --season <ano> [--week N]
```

`coverage` lista, por jogo da semana (padrão: a última com PBP), se há jogadas, se o placar final do PBP bate com o do
calendário e se o relógio chegou a zero; sai com erro se algum jogo estiver incompleto. Se faltar um (em geral o Monday
Night), pare e repita mais tarde. Com tudo completo, rode o refresh com `--skip-acquire` (reaproveita o que foi conferido).

## Comando

```bash
research/model_hub/.venv/bin/python research/model_hub/cli.py refresh --out web-ui/public/data/models
```

Etapas, nesta ordem, parando na primeira falha: `acquire` da temporada atual (rede, só nflverse; `--skip-acquire`
pula), `build`, integridade (champions do `freeze.json` e tabelas congeladas da 4ª descida), `evaluate` de cada
modelo (grava no MLflow só se houver jogos após o corte) e `publish` em `--out`.

Para validar sem tocar em nada (sem rede, sem build, sem MLflow, sem escrever em `--out`):

```bash
research/model_hub/.venv/bin/python research/model_hub/cli.py refresh --check --out web-ui/public/data/models
```

O `--check` mostra quais arquivos mudariam; "nenhum (só generatedAt)" significa que o site já está em dia.

## O que conferir no resumo

- `dados até`: temporada e semana devem avançar para a semana que acabou de ser jogada.
- Por modelo: `n` prospectivo deve crescer em relação à semana anterior e a métrica principal ficar plausível
  (sem salto brusco). `n=0` só é normal antes do corte do modelo.
- `arquivos que mudam`: devem ser os JSON de `publish.FILES`; `publicado: não` indica que nada mudou.
- O relatório completo fica em `<hub_home>/refresh/<UTC>.json` (nunca em `--out`).

## Se uma checagem falhar

Quando uma etapa falha, o relatório parcial (etapas feitas, modelos avaliados, motivo em `failed`) é gravado em
`<hub_home>/refresh/` e o caminho vai para o stderr.

O backtest publicado de cada modelo é um artefato FIXO da execução registrada. Jogos que chegam depois do build do
backtest e antes do corte do modelo não fazem parte dele nem da avaliação prospectiva; o wp_ingame os exclui da
conferência do hash do `oos_pred.json` (`models/wp_ingame.py: backtest_scope`). Um erro "não casa com as linhas de teste
dentro do recorte" significa que o histórico DENTRO do recorte mudou: investigue; não refaça o backtest sem decisão
registrada.

A rotina para antes de publicar; nada em `--out` é alterado.

- "champion mudou desde o congelamento" ou "tabelas recalculadas diferem das congeladas": os dados anteriores ao
  corte ou o champion mudaram. Investigue a causa (aquisição nova reescrevendo história, registro MLflow alterado).
  **Nunca recongele depois do corte** (H-D15/H-D16/H-D17): o `--freeze` é recusado quando há dados após o corte, e
  contornar isso invalida a avaliação prospectiva. Restaure o champion/dados corretos ou decida com o dono e
  registre em `docs/plans/model-hub-v1/DECISIONS.md`.
- Falha de rede no `acquire`: repita; com a aquisição atual íntegra, `--skip-acquire` reaproveita os dados.
- Encolhimento de linhas no refresh do nflverse: não use `--allow-shrink` sem entender o motivo.

## Publicar no site

O comando só grava os JSON em `web-ui/public/data/models`. Publicar no site exige commit + push no `main`
(decisão do dono; a Vercel faz o deploy). Antes: revise o diff, rode `pytest research/model_hub` e
`npm --prefix web-ui test`.

## Adicionar um novo modelo ao site

O site lê `index.json` e monta tudo a partir dele; não há lista de modelos para editar no frontend.

Obrigatório (só Python, `research/model_hub/publish.py`):

1. Uma seção `<nome>_section(build_id, home)` que devolve `(detalhe, headline)`; o detalhe segue `DetailBase` do
   contrato (`key`, `name`, `question`, `summary`, `target`, `champion`, `backtest`, `prospective`, `limitations`).
2. Incluir a seção em `MODEL_ORDER`, em `FILES` e em `sections` de `build_payloads` (a ordem define a numeração
   "01, 02, …" e o título "N models" do site).
3. Em `HEADLINE_INTERVAL`, a chave do intervalo pareado da manchete (`vsMarket`, `vsNflverse`, `vsTable`…); se a
   métrica do `headline` não for `logLoss` ou `rmse`, adicioná-la em `METRIC_DISPLAY` (unidade e casas decimais).
4. O corte do modelo em `prospective.MODEL_CUTOFFS` (a semana `frozenBeforeWeek` sai do calendário sozinha).
5. Regenerar com `cli.py publish`, rodar `pytest research/model_hub` e conferir o diff (só o modelo novo e o
   `generatedAt` mudam nos outros arquivos).

Com isso o modelo já aparece na visão geral (cartão, intervalo, história de congelamento) e em `/models/<key>`
numa página genérica (campeão, prospectiva, backtest, limitações).

Opcional (frontend): painéis específicos. Criar `web-ui/src/features/model-hub/<nome>.tsx` e uma linha em
`registry.tsx` (`MODEL_REGISTRY`), mais um tipo `<Nome>Detail` em `services/modelHub.ts` se os painéis usarem campos
próprios. `shortLabel` é o nome curto da linha "Frozen" da visão geral; sem ele vale o nome em minúsculas.
