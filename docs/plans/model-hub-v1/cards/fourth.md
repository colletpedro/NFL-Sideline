# Cartão do modelo `fourth`

## Objetivo

Estimar a probabilidade de um time converter uma 4ª descida QUANDO tenta (passe ou corrida), dada a situação antes do snap: jardas para o 1º down, posição no campo, tempo, placar, timeouts, mando, domo, temporada e a forma recente do ataque e da defesa. É a peça treinada da decisão de 4ª descida (tentar × field goal × punt), que combina este modelo com os champions congelados de EP e FG.

## Dados

- data_id: `62a52f12c31d19e40ecd8a471f3ee9f1b998e564c5205b6924e8589dfe02eb6b`
- Alvo: `converted`

## Tarefa

- Tipo: binary
- Métrica primária: `log_loss` (menor é melhor)
- Métricas: `log_loss`, `brier`, `ece`, `auc`

## Splits

| split | treino até (season, week) | teste |
|---|---|---|
| s2018 | (2017, 99), desde 2011 | [2018] (temporadas) |
| s2019 | (2018, 99), desde 2011 | [2019] (temporadas) |
| s2020 | (2019, 99), desde 2011 | [2020] (temporadas) |
| s2021 | (2020, 99), desde 2011 | [2021] (temporadas) |
| s2022 | (2021, 99), desde 2011 | [2022] (temporadas) |
| s2023 | (2022, 99), desde 2011 | [2023] (temporadas) |
| s2024 | (2023, 99), desde 2011 | [2024] (temporadas) |
| s2025 | (2024, 99), desde 2011 | [2025] (temporadas) |
| s2026 | (2025, 99), desde 2011 | [2026] (temporadas) |

Execuções filhas registradas: 54. Métricas agregadas são *pooled*: previsões de todos os splits concatenadas e a métrica calculada uma vez.

## Resultados (pooled)

| modelo | papel | n | log_loss | brier | ece | auc |
|---|---|---|---|---|---|---|
| `league_rate` | baseline | 6554 | 0.69311 | 0.24998 | 0.03523 | 0.50456 |
| `ydstogo_table` | baseline | 6554 | 0.64544 | 0.22699 | 0.02293 | 0.66058 |
| `gbm_ctx_3rd` **(selecionado)** | candidate | 6554 | 0.63924 | 0.22426 | 0.01194 | 0.67365 |
| `logit_ctx` | candidate | 6554 | 0.64100 | 0.22505 | 0.01369 | 0.67048 |
| `logit_ctx_3rd` | candidate | 6554 | 0.64040 | 0.22485 | 0.01973 | 0.67034 |
| `logit_dist` | candidate | 6554 | 0.64405 | 0.22648 | 0.02293 | 0.66143 |

## Regra de seleção e resultado

- Regra (fixada antes do backtest): min pooled log_loss entre candidatos; precisa ser melhor que o melhor baseline por mais de 0.
- Modelo selecionado: `gbm_ctx_3rd`
- Bate os baselines: sim

## Versões

- git_commit: `1c5d4cd6968e74dfd7868d884f3f77dca2c1dd5f` (git_dirty: false)
- harness_version: `0.2.0`
- model_code_sha256: `4ddb8021dd75165bc0d87a65a11a9566a65e92374ef2570814fd537409cdf753`
- config_sha256: `3bbc5cbb81b30f9e29e031254cdce5adf1ea753a388567a656008dfef674b1c1`
- seed: 0
- Execução pai MLflow: `43a22b4dc5224d4a88ef94298fc03c34`

## Hiperparâmetros fixos

| modelo | papel | parâmetros |
|---|---|---|
| `league_rate` | baseline | `{"kind": "constant", "rows": "só 4ªs do treino"}` |
| `ydstogo_table` | baseline | `{"edges": [1, 2, 3, 4, 6, 10, 11], "empty_bin": "taxa geral", "kind": "table", "rows": "só 4ªs do treino"}` |
| `gbm_ctx_3rd` | candidate | `{"early_stopping": false, "export": "árvores em JSON, avaliadas em numpy; equivalência <= 1e-9 conferida a cada ajuste", "features": ["ydstogo", "yardline_100", "goal_to_go", "is_fourth", "half_seconds_remaining", "score_differential", "posteam_timeouts_remaining", "posteam_home_field", "indoor", "season", "off_epa", "off_success", "def_epa", "def_success"], "kind": "gbm", "l2_regularization": 1.0, "learning_rate": 0.05, "max_iter": 300, "max_leaf_nodes": 15, "min_samples_leaf": 100, "random_state": 0, "train_rows": "3ªs e 4ªs"}` |
| `logit_ctx` | candidate | `{"C": 1.0, "dist_steps": [1, 2, 3, 5, 10], "fit_intercept": true, "kind": "logit", "scaling": "média e desvio-padrão do treino", "terms": ["log_ydstogo", "dist_steps", "yardline_100", "goal_to_go", "half_seconds_remaining", "score_differential", "posteam_timeouts_remaining", "posteam_home_field", "indoor", "season", "off_epa", "off_success", "def_epa", "def_success"], "train_rows": "só 4ªs"}` |
| `logit_ctx_3rd` | candidate | `{"C": 1.0, "dist_steps": [1, 2, 3, 5, 10], "fit_intercept": true, "kind": "logit", "scaling": "média e desvio-padrão do treino", "terms": ["log_ydstogo", "dist_steps", "yardline_100", "goal_to_go", "half_seconds_remaining", "score_differential", "posteam_timeouts_remaining", "posteam_home_field", "indoor", "season", "off_epa", "off_success", "def_epa", "def_success", "is_fourth", "fourth_x_log_ydstogo"], "train_rows": "3ªs e 4ªs"}` |
| `logit_dist` | candidate | `{"C": 1.0, "dist_steps": [1, 2, 3, 5, 10], "fit_intercept": true, "kind": "logit", "scaling": "média e desvio-padrão do treino", "terms": ["log_ydstogo", "dist_steps"], "train_rows": "só 4ªs"}` |

## Por temporada de teste (4ªs descidas)

| temporada | n | taxa real | `gbm_ctx_3rd` previsto | `gbm_ctx_3rd` log loss | `ydstogo_table` previsto | `ydstogo_table` log loss |
|---|---|---|---|---|---|---|
| 2018 | 565 | 0.572 | 0.518 | 0.6381 | 0.500 | 0.6468 |
| 2019 | 620 | 0.474 | 0.523 | 0.6724 | 0.496 | 0.6628 |
| 2020 | 687 | 0.553 | 0.537 | 0.6439 | 0.513 | 0.6542 |
| 2021 | 825 | 0.535 | 0.534 | 0.6471 | 0.515 | 0.6455 |
| 2022 | 767 | 0.515 | 0.535 | 0.6429 | 0.523 | 0.6485 |
| 2023 | 833 | 0.520 | 0.514 | 0.6119 | 0.513 | 0.6229 |
| 2024 | 815 | 0.571 | 0.535 | 0.6276 | 0.523 | 0.6376 |
| 2025 | 931 | 0.552 | 0.553 | 0.6459 | 0.533 | 0.6529 |
| 2026 | 511 | 0.536 | 0.531 | 0.6269 | 0.531 | 0.6420 |

## Por jardas para o 1º down: `gbm_ctx_3rd` (pooled)

| a partir de | n | taxa real | previsto |
|---|---|---|---|
| 1 | 2627 | 0.675 | 0.677 |
| 2 | 950 | 0.587 | 0.566 |
| 3 | 602 | 0.508 | 0.514 |
| 4 | 866 | 0.486 | 0.467 |
| 6 | 707 | 0.395 | 0.382 |
| 10 | 282 | 0.298 | 0.309 |
| 11 | 520 | 0.190 | 0.191 |

## Calibração por decis: `gbm_ctx_3rd` (pooled)

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 656 | 0.200 | 0.221 | +0.021 |
| 2 | 655 | 0.346 | 0.339 | -0.008 |
| 3 | 655 | 0.426 | 0.443 | +0.017 |
| 4 | 656 | 0.488 | 0.526 | +0.038 |
| 5 | 655 | 0.539 | 0.536 | -0.003 |
| 6 | 655 | 0.582 | 0.591 | +0.008 |
| 7 | 656 | 0.628 | 0.639 | +0.011 |
| 8 | 655 | 0.672 | 0.646 | -0.026 |
| 9 | 655 | 0.701 | 0.708 | +0.007 |
| 10 | 656 | 0.737 | 0.721 | -0.016 |

## Champion (`hub-fourth@1`, `gbm_ctx_3rd`)

300 árvores em JSON; diferença máxima para o sklearn no ajuste: 0.0e+00.

Linhas no ajuste: 120065.

## Limitações

- Viés de seleção: os times tentam quando acham que vão converter. O modelo estima P(converter | tentou), não a chance numa 4ª descida qualquer; em situações em que quase ninguém tenta (4ª e 15 no próprio campo) há pouca informação.
- Sem jogadores (quarterback, lesões) e sem a jogada chamada; a força dos times é a média exponencial de EPA e sucesso dos jogos anteriores (ewm4), que começa vazia em 2011 (437 jogadas sem histórico ficaram fora).
- As 3ªs descidas entram só no treino dos candidatos `*_3rd`; a nota é sempre nas 4ªs (`Task.score_column`).
- O rótulo é o `fourth_down_converted` do nflverse, sem correção; penalidades que dão 1º down contam como o nflverse conta.
- Corte próprio (H-D17): 2026-12-18T00:00:00Z, antes do 1º jogo da semana 15 de 2026. Backtest, seleção e ajuste final usam só jogadas anteriores; as posteriores são a avaliação prospectiva do champion congelado.
