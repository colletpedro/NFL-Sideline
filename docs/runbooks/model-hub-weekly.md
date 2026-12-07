# Rotina semanal do hub de modelos

Atualiza os dados e a avaliação prospectiva dos 5 modelos congelados (wp_pregame, ratings, ep, fg, fourth) e
regenera os JSON do site. Implementação: `research/model_hub/refresh.py`.

## Quando rodar

Às terças, depois do Monday Night Football e depois de o nflverse atualizar o PBP da semana (costuma levar até a
manhã de terça). Rodar antes só publica dados incompletos.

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
- `arquivos que mudam`: devem ser os seis JSON de `publish.FILES`; `publicado: não` indica que nada mudou.
- O relatório completo fica em `<hub_home>/refresh/<UTC>.json` (nunca em `--out`).

## Se uma checagem falhar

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
