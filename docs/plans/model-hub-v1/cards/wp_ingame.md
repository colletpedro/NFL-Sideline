# Cartão do modelo `wp-ingame`

## Objetivo

Estimar, para cada jogada de scrimmage de um jogo JÁ ENCERRADO, a chance de o time com a bola vencer o jogo, dado o estado antes do snap (placar, tempo, posse, campo, descida e distância, timeouts, mando) e a força dos times antes do jogo (o prior do `hub-wp-pregame`). É descritivo: serve para a curva de chance de vitória de cada jogo e, numa v2 futura, como base da decisão de 4ª descida no fim de jogo. NÃO prevê jogo futuro, não vê nada ao vivo e não é conselho de aposta.

## Dados

- data_id: `62a52f12c31d19e40ecd8a471f3ee9f1b998e564c5205b6924e8589dfe02eb6b`
- Alvo: `won`

## Tarefa

- Tipo: binary
- Métrica primária: `log_loss` (menor é melhor)
- Métricas: `log_loss`, `brier`, `ece`, `auc`

## Splits

| split | treino até (season, week) | teste |
|---|---|---|
| s2018 | (2017, 99), desde 2013 | [2018] (temporadas) |
| s2019 | (2018, 99), desde 2013 | [2019] (temporadas) |
| s2020 | (2019, 99), desde 2013 | [2020] (temporadas) |
| s2021 | (2020, 99), desde 2013 | [2021] (temporadas) |
| s2022 | (2021, 99), desde 2013 | [2022] (temporadas) |
| s2023 | (2022, 99), desde 2013 | [2023] (temporadas) |
| s2024 | (2023, 99), desde 2013 | [2024] (temporadas) |
| s2025 | (2024, 99), desde 2013 | [2025] (temporadas) |
| s2026 | (2025, 99), desde 2013 | [2026] (temporadas) |

Execuções filhas registradas: 90. Métricas agregadas são *pooled*: previsões de todos os splits concatenadas e a métrica calculada uma vez.

## Resultados (pooled)

| modelo | papel | n | log_loss | brier | ece | auc | game_mean_log_loss |
|---|---|---|---|---|---|---|---|
| `formula` | baseline | 349407 | 0.52846 | 0.17156 | 0.05288 | 0.82889 | 0.52497 |
| `formula_prior` | baseline | 349407 | 0.50271 | 0.16064 | 0.04982 | 0.85182 | 0.49898 |
| `prior_only` | baseline | 349407 | 0.63467 | 0.22216 | 0.02032 | 0.69230 | 0.63323 |
| `market_prior` | reference (fora da regra) | 349407 | 0.49170 | 0.15587 | 0.04950 | 0.85990 | 0.48763 |
| `nflverse_vegas_wp` | reference (fora da regra) | 349407 | 0.44457 | 0.14740 | 0.00572 | 0.86959 | 0.44172 |
| `nflverse_wp` | reference (fora da regra) | 349407 | 0.48368 | 0.16339 | 0.00833 | 0.83867 | 0.48120 |
| `gbm_state_free` | candidate | 349407 | 0.46635 | 0.15583 | 0.00889 | 0.85441 | 0.46399 |
| `gbm_state_mono` | candidate | 349407 | 0.46367 | 0.15464 | 0.01088 | 0.85674 | 0.46118 |
| `logit_score_time` | candidate | 349407 | 0.46750 | 0.15619 | 0.00706 | 0.85368 | 0.46494 |
| `logit_state` **(selecionado)** | candidate | 349407 | 0.46158 | 0.15404 | 0.00669 | 0.85765 | 0.45900 |

## Regra de seleção e resultado

- Regra (fixada antes do backtest): min pooled log_loss entre candidatos; precisa ser melhor que o melhor baseline por mais de 0.
- Modelo selecionado: `logit_state`
- Bate os baselines: sim

## Versões

- git_commit: `a96d180e05d6cd09b91952cd59179b73e6eabf73` (git_dirty: false)
- harness_version: `0.2.0`
- model_code_sha256: `f17c8c350594581d1c2c9c211ad9e918cb1b92cd88365bbadbc2761091f759e3`
- config_sha256: `4eaf867ff29ba4d4c649826a53ac96fe1d97e6154a1330080d10912808346505`
- seed: 0
- Execução pai MLflow: `aa3113239e0b4ce8a2e033ad6292836d`

## Contagens dos dados

- Jogadas elegíveis em `plays`: 635542 em 4275 jogos.
- Fora, contadas: jogo sem resultado 0 jogadas; empates 2571 jogadas (14 jogos); prorrogação 3890; antes de 2013 79811; sem prior 0; feature nula 0.
- Linhas pontuadas: 549270 em 3728 jogos (teste 2018..corte: 349407 jogadas em 2397 jogos); taxa de vitória de quem tem a bola 0.5064.

## Hiperparâmetros fixos

| modelo | papel | parâmetros |
|---|---|---|
| `formula` | baseline | `{"fits": "nada", "kind": "formula", "prior": "não usa", "sigma": 13.5, "tau_floor": 0.0002777777777777778}` |
| `formula_prior` | baseline | `{"fits": "nada", "kind": "formula_prior", "m": "sigma * ppf(sigmoid(prior_logit))", "sigma": 13.5, "tau_floor": 0.0002777777777777778}` |
| `prior_only` | baseline | `{"fits": "nada", "kind": "prior_only", "p": "sigmoid(prior_logit)"}` |
| `gbm_state_free` | candidate | `{"early_stopping": false, "export": "árvores em JSON, avaliadas em numpy; equivalência <= 1e-9 conferida a cada ajuste", "features": ["score_differential", "z", "tau", "half_seconds_remaining", "yardline_100", "down", "ydstogo", "goal_to_go", "posteam_timeouts_remaining", "defteam_timeouts_remaining", "posteam_home_field", "prior_logit"], "kind": "gbm", "l2_regularization": 1.0, "learning_rate": 0.05, "max_iter": 300, "max_leaf_nodes": 15, "min_samples_leaf": 200, "monotonic_cst": null, "random_state": 0, "rows": "1 jogada, peso 1"}` |
| `gbm_state_mono` | candidate | `{"early_stopping": false, "export": "árvores em JSON, avaliadas em numpy; equivalência <= 1e-9 conferida a cada ajuste", "features": ["score_differential", "z", "tau", "half_seconds_remaining", "yardline_100", "down", "ydstogo", "goal_to_go", "posteam_timeouts_remaining", "defteam_timeouts_remaining", "posteam_home_field", "prior_logit"], "kind": "gbm", "l2_regularization": 1.0, "learning_rate": 0.05, "max_iter": 300, "max_leaf_nodes": 15, "min_samples_leaf": 200, "monotonic_cst": {"defteam_timeouts_remaining": 0, "down": 0, "goal_to_go": 0, "half_seconds_remaining": 0, "posteam_home_field": 0, "posteam_timeouts_remaining": 0, "prior_logit": 1, "score_differential": 1, "tau": 0, "yardline_100": 0, "ydstogo": 0, "z": 1}, "random_state": 0, "rows": "1 jogada, peso 1"}` |
| `logit_score_time` | candidate | `{"C": 1.0, "down": "indicadores de 2ª, 3ª e 4ª (1ª é a base)", "fit_intercept": true, "kind": "logit", "late_suffix": "termo × (1 − τ)", "max_iter": 2000, "rows": "1 jogada, peso 1", "scaling": "média e desvio-padrão do treino", "terms": ["z", "score_differential", "prior_sqrt_tau", "posteam_home_field"]}` |
| `logit_state` | candidate | `{"C": 1.0, "down": "indicadores de 2ª, 3ª e 4ª (1ª é a base)", "fit_intercept": true, "kind": "logit", "late_suffix": "termo × (1 − τ)", "max_iter": 2000, "rows": "1 jogada, peso 1", "scaling": "média e desvio-padrão do treino", "terms": ["z", "score_differential", "prior_sqrt_tau", "posteam_home_field", "yardline_100", "log_ydstogo", "goal_to_go", "down_2", "down_3", "down_4", "posteam_timeouts_remaining", "defteam_timeouts_remaining", "yardline_100*late", "log_ydstogo*late", "goal_to_go*late", "down_2*late", "down_3*late", "down_4*late", "posteam_timeouts_remaining*late", "defteam_timeouts_remaining*late"]}` |
| `market_prior` | reference | `{"fits": "nada", "kind": "formula_prior", "prior": "probabilidade justa do moneyline de fechamento", "sigma": 13.5}` |
| `nflverse_vegas_wp` | reference | `{"fits": "nada", "note": "usa a linha de aposta", "source": "coluna `vegas_wp` de `pbp` (nflverse)"}` |
| `nflverse_wp` | reference | `{"fits": "nada", "note": "não usa a linha de aposta; modelo ajustado pelo nflverse", "source": "coluna `wp` de `plays` (nflverse)"}` |

## Regra de seleção do desenho (H-D19) e decisão

- Regra: menor log loss pooled por jogada em 2018..corte entre os candidatos que passam na porta de monotonicidade; desempate: se o melhor GBM supera o melhor logístico por < 0,001 e o IC pareado por bootstrap de jogos inclui zero, vale o logístico; precisa bater o melhor baseline.
- Selecionado pela regra do desenho: `logit_state` (o harness, sem porta nem desempate, escolheria `logit_state`).
- Melhor baseline: `formula_prior` (log loss pooled 0.50271); bate os baselines: sim.

| candidato | log loss pooled | IC95% (jogos) | porta de monotonicidade | queda máx. em `s` | queda máx. no prior | elegível |
|---|---|---|---|---|---|---|
| `logit_state` **(selecionado)** | 0.46158 | [0.44577; 0.47767] | passa | 0.00000 | 0.00000 | sim |
| `gbm_state_mono` | 0.46367 | [0.44749; 0.48103] | passa | -0.00000 | -0.00000 | sim |
| `gbm_state_free` | 0.46635 | [0.45041; 0.48325] | FALHA | 0.01587 | 0.21971 | não |
| `logit_score_time` | 0.46750 | [0.45151; 0.48400] | passa | 0.00000 | 0.00000 | sim |

Porta (§5.2): queda máxima tolerada 0.005 entre vizinhos da grade; reportados sem decidir: queda ao se aproximar do end zone adversário e subida da chance de quem lidera com mais tempo.

| candidato | queda máx. ao se aproximar do end zone (1ª e 10) | subida máx. do líder com mais tempo |
|---|---|---|
| `logit_state` | 0.00000 | 0.00000 |
| `gbm_state_mono` | 0.00891 | 0.01592 |
| `gbm_state_free` | 0.00248 | 0.00149 |
| `logit_score_time` | -0.00000 | 0.00000 |

## Comparação pareada de `logit_state` (bootstrap por jogo, 2000 réplicas, semente 0)

Diferença (modelo − outro) do log loss e do Brier pooled por jogada; negativa = o modelo é melhor. Entre colchetes, IC95%.

| outro | log loss | Brier |
|---|---|---|
| `prior_only` | -0.1731 [-0.1869; -0.1590] | -0.0681 [-0.0738; -0.0624] |
| `formula` | -0.0669 [-0.0767; -0.0566] | -0.0175 [-0.0208; -0.0141] |
| `formula_prior` | -0.0411 [-0.0483; -0.0342] | -0.0066 [-0.0075; -0.0057] |
| `nflverse_wp` (referência, fora da regra) | -0.0221 [-0.0299; -0.0142] | -0.0093 [-0.0125; -0.0061] |
| `nflverse_vegas_wp` (referência, fora da regra) | +0.0170 [+0.0124; +0.0215] | +0.0066 [+0.0048; +0.0085] |
| `market_prior` (referência, fora da regra) | -0.0301 [-0.0387; -0.0220] | -0.0018 [-0.0036; +0.0000] |

Custo da restrição monotônica (`gbm_state_free` − `gbm_state_mono`): +0.0027 [-0.0000; +0.0057]. Estado e jogada (`logit_state` − `logit_score_time`): -0.0059 [-0.0066; -0.0053].

## Por temporada de teste

| temporada | jogos | taxa de vitória da posse | `logit_state` previsto | `logit_state` log loss | `logit_state` brier | `formula_prior` previsto | `formula_prior` log loss | `formula_prior` brier | `nflverse_wp` previsto | `nflverse_wp` log loss | `nflverse_wp` brier | `nflverse_vegas_wp` previsto | `nflverse_vegas_wp` log loss | `nflverse_vegas_wp` brier | `market_prior` previsto | `market_prior` log loss | `market_prior` brier |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2018 | 265 | 0.507 | 0.508 | 0.4316 | 0.1428 | 0.464 | 0.4727 | 0.1499 | 0.505 | 0.4610 | 0.1545 | 0.506 | 0.4244 | 0.1405 | 0.464 | 0.4707 | 0.1491 |
| 2019 | 266 | 0.502 | 0.506 | 0.4362 | 0.1458 | 0.461 | 0.4549 | 0.1501 | 0.502 | 0.4569 | 0.1538 | 0.504 | 0.4227 | 0.1401 | 0.462 | 0.4460 | 0.1459 |
| 2020 | 268 | 0.505 | 0.504 | 0.4461 | 0.1473 | 0.458 | 0.4950 | 0.1540 | 0.502 | 0.4763 | 0.1604 | 0.503 | 0.4219 | 0.1382 | 0.459 | 0.4782 | 0.1472 |
| 2021 | 284 | 0.511 | 0.509 | 0.4487 | 0.1510 | 0.465 | 0.4801 | 0.1577 | 0.506 | 0.4603 | 0.1562 | 0.507 | 0.4265 | 0.1428 | 0.465 | 0.4624 | 0.1508 |
| 2022 | 282 | 0.508 | 0.507 | 0.5328 | 0.1789 | 0.459 | 0.6082 | 0.1872 | 0.504 | 0.5562 | 0.1888 | 0.506 | 0.5083 | 0.1691 | 0.460 | 0.5956 | 0.1816 |
| 2023 | 285 | 0.507 | 0.508 | 0.4638 | 0.1548 | 0.461 | 0.4974 | 0.1606 | 0.506 | 0.4732 | 0.1585 | 0.506 | 0.4496 | 0.1491 | 0.462 | 0.4877 | 0.1562 |
| 2024 | 285 | 0.503 | 0.510 | 0.4368 | 0.1456 | 0.462 | 0.4633 | 0.1501 | 0.508 | 0.4631 | 0.1569 | 0.508 | 0.4149 | 0.1362 | 0.462 | 0.4490 | 0.1434 |
| 2025 | 284 | 0.509 | 0.507 | 0.4857 | 0.1629 | 0.458 | 0.5377 | 0.1707 | 0.506 | 0.5055 | 0.1715 | 0.507 | 0.4715 | 0.1576 | 0.460 | 0.5279 | 0.1662 |
| 2026 | 178 | 0.502 | 0.508 | 0.4752 | 0.1577 | 0.461 | 0.5186 | 0.1668 | 0.506 | 0.5084 | 0.1729 | 0.506 | 0.4683 | 0.1549 | 0.460 | 0.5143 | 0.1652 |

## Por faixa de tempo restante (segundos de jogo)

| faixa | n | `logit_state` log loss | `logit_state` brier | `logit_state` ECE | `formula_prior` log loss | `formula_prior` brier | `formula_prior` ECE | `nflverse_wp` log loss | `nflverse_wp` brier | `nflverse_wp` ECE | `nflverse_vegas_wp` log loss | `nflverse_vegas_wp` brier | `nflverse_vegas_wp` ECE | `market_prior` log loss | `market_prior` brier | `market_prior` ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| >2700 | 78341 | 0.6086 | 0.2108 | 0.0173 | 0.6148 | 0.2136 | 0.0406 | 0.6555 | 0.2320 | 0.0142 | 0.5831 | 0.1997 | 0.0073 | 0.5939 | 0.2040 | 0.0363 |
| 1800-2700 | 96460 | 0.5261 | 0.1768 | 0.0100 | 0.5410 | 0.1820 | 0.0480 | 0.5566 | 0.1890 | 0.0147 | 0.5063 | 0.1688 | 0.0092 | 0.5268 | 0.1760 | 0.0483 |
| 900-1800 | 79081 | 0.4311 | 0.1403 | 0.0067 | 0.4520 | 0.1452 | 0.0497 | 0.4468 | 0.1460 | 0.0075 | 0.4198 | 0.1360 | 0.0093 | 0.4439 | 0.1421 | 0.0469 |
| 600-900 | 28200 | 0.3548 | 0.1134 | 0.0165 | 0.3854 | 0.1193 | 0.0500 | 0.3600 | 0.1152 | 0.0057 | 0.3458 | 0.1105 | 0.0084 | 0.3811 | 0.1175 | 0.0485 |
| 300-600 | 27391 | 0.3040 | 0.0963 | 0.0080 | 0.3533 | 0.1043 | 0.0560 | 0.3072 | 0.0978 | 0.0058 | 0.2987 | 0.0948 | 0.0072 | 0.3515 | 0.1033 | 0.0540 |
| 120-300 | 21470 | 0.2603 | 0.0830 | 0.0145 | 0.3440 | 0.0947 | 0.0664 | 0.2588 | 0.0829 | 0.0109 | 0.2532 | 0.0807 | 0.0067 | 0.3431 | 0.0942 | 0.0661 |
| <=120 | 18464 | 0.2620 | 0.0838 | 0.0401 | 0.6298 | 0.1139 | 0.1058 | 0.2436 | 0.0776 | 0.0236 | 0.2303 | 0.0742 | 0.0086 | 0.6294 | 0.1137 | 0.1057 |

Diferença pareada do log loss de `logit_state` contra a referência, por faixa (IC95% por jogo; negativa = o modelo é melhor; `nflverse_wp` não usa a linha de aposta; `nflverse_vegas_wp` usa):

| faixa | vs `formula_prior` | vs `nflverse_wp` | vs `nflverse_vegas_wp` | vs `market_prior` |
|---|---|---|---|---|
| >2700 | -0.0062 [-0.0083; -0.0039] | -0.0469 [-0.0596; -0.0333] | +0.0255 [+0.0178; +0.0332] | +0.0147 [+0.0075; +0.0219] |
| 1800-2700 | -0.0149 [-0.0189; -0.0110] | -0.0305 [-0.0406; -0.0202] | +0.0198 [+0.0138; +0.0257] | -0.0007 [-0.0069; +0.0057] |
| 900-1800 | -0.0208 [-0.0287; -0.0136] | -0.0157 [-0.0226; -0.0080] | +0.0114 [+0.0073; +0.0154] | -0.0128 [-0.0214; -0.0047] |
| 600-900 | -0.0306 [-0.0429; -0.0196] | -0.0052 [-0.0107; +0.0002] | +0.0091 [+0.0057; +0.0122] | -0.0263 [-0.0390; -0.0150] |
| 300-600 | -0.0494 [-0.0663; -0.0341] | -0.0032 [-0.0072; +0.0005] | +0.0053 [+0.0025; +0.0079] | -0.0475 [-0.0646; -0.0318] |
| 120-300 | -0.0837 [-0.1065; -0.0626] | +0.0015 [-0.0017; +0.0048] | +0.0071 [+0.0035; +0.0105] | -0.0828 [-0.1057; -0.0616] |
| <=120 | -0.3678 [-0.4368; -0.3005] | +0.0184 [+0.0115; +0.0252] | +0.0317 [+0.0242; +0.0391] | -0.3674 [-0.4361; -0.3000] |

## 4º quarto: calibração em decis de `logit_state` (pooled, 2018+)

> **ALERTA**: 7 decil(is) com |observado − previsto| > 0.03 e n >= 1000 em faixas do 4º quarto: 600-900 decil 5 (n=2820, previsto 0.426, observado 0.380); 120-300 decil 5 (n=2147, previsto 0.289, observado 0.340); <=120 decil 4 (n=1847, previsto 0.101, observado 0.148); <=120 decil 5 (n=1846, previsto 0.229, observado 0.277); <=120 decil 6 (n=1846, previsto 0.416, observado 0.498); <=120 decil 7 (n=1847, previsto 0.645, observado 0.792); <=120 decil 8 (n=1846, previsto 0.902, observado 0.959)

Faixa 600-900 s:

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 2820 | 0.011 | 0.001 | -0.009 |
| 2 | 2820 | 0.055 | 0.052 | -0.003 |
| 3 | 2820 | 0.136 | 0.110 | -0.026 |
| 4 | 2820 | 0.263 | 0.239 | -0.024 |
| 5 | 2820 | 0.426 | 0.380 | -0.045 |
| 6 | 2820 | 0.604 | 0.608 | +0.005 |
| 7 | 2820 | 0.766 | 0.745 | -0.021 |
| 8 | 2820 | 0.882 | 0.879 | -0.003 |
| 9 | 2820 | 0.954 | 0.956 | +0.001 |
| 10 | 2820 | 0.991 | 0.999 | +0.007 |

Faixa 300-600 s:

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 2739 | 0.003 | 0.000 | -0.003 |
| 2 | 2739 | 0.026 | 0.020 | -0.006 |
| 3 | 2740 | 0.081 | 0.071 | -0.010 |
| 4 | 2738 | 0.191 | 0.197 | +0.006 |
| 5 | 2739 | 0.380 | 0.359 | -0.021 |
| 6 | 2739 | 0.596 | 0.589 | -0.007 |
| 7 | 2739 | 0.785 | 0.791 | +0.006 |
| 8 | 2739 | 0.911 | 0.922 | +0.011 |
| 9 | 2739 | 0.973 | 0.978 | +0.005 |
| 10 | 2740 | 0.997 | 1.000 | +0.003 |

Faixa 120-300 s:

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 2147 | 0.001 | 0.000 | -0.001 |
| 2 | 2147 | 0.008 | 0.005 | -0.003 |
| 3 | 2147 | 0.037 | 0.037 | -0.000 |
| 4 | 2147 | 0.115 | 0.142 | +0.027 |
| 5 | 2147 | 0.289 | 0.340 | +0.051 |
| 6 | 2147 | 0.566 | 0.585 | +0.019 |
| 7 | 2147 | 0.816 | 0.795 | -0.021 |
| 8 | 2147 | 0.938 | 0.952 | +0.014 |
| 9 | 2147 | 0.987 | 0.999 | +0.011 |
| 10 | 2147 | 0.999 | 1.000 | +0.001 |

Faixa <=120 s:

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 1847 | 0.000 | 0.000 | -0.000 |
| 2 | 1846 | 0.003 | 0.002 | -0.002 |
| 3 | 1846 | 0.030 | 0.040 | +0.010 |
| 4 | 1847 | 0.101 | 0.148 | +0.047 |
| 5 | 1846 | 0.229 | 0.277 | +0.048 |
| 6 | 1846 | 0.416 | 0.498 | +0.082 |
| 7 | 1847 | 0.645 | 0.792 | +0.147 |
| 8 | 1846 | 0.902 | 0.959 | +0.057 |
| 9 | 1846 | 0.988 | 1.000 | +0.012 |
| 10 | 1847 | 1.000 | 1.000 | +0.000 |

## Calibração por decis: `logit_state` (pooled)

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 34941 | 0.022 | 0.019 | -0.003 |
| 2 | 34941 | 0.116 | 0.120 | +0.003 |
| 3 | 34940 | 0.232 | 0.246 | +0.015 |
| 4 | 34941 | 0.346 | 0.348 | +0.002 |
| 5 | 34940 | 0.459 | 0.458 | -0.002 |
| 6 | 34941 | 0.570 | 0.564 | -0.006 |
| 7 | 34941 | 0.677 | 0.673 | -0.004 |
| 8 | 34940 | 0.785 | 0.767 | -0.018 |
| 9 | 34941 | 0.891 | 0.885 | -0.005 |
| 10 | 34941 | 0.978 | 0.982 | +0.004 |

## Champion (`hub-wp-ingame@2`, `logit_state`)

Log-odds de a posse vencer por desvio-padrão do treino de cada coluna.

| termo | média | desvio | coeficiente |
|---|---|---|---|
| `z` | -3.166 | 28.772 | +2.0590 |
| `score_differential` | -1.368 | 10.582 | +0.4813 |
| `prior_sqrt_tau` | 0.008 | 0.598 | +0.6213 |
| `posteam_home_field` | 0.492 | 0.500 | -0.0779 |
| `yardline_100` | 51.179 | 24.411 | -0.1245 |
| `log_ydstogo` | 1.976 | 0.677 | -0.1085 |
| `goal_to_go` | 0.060 | 0.237 | -0.0640 |
| `down_2` | 0.302 | 0.459 | -0.0679 |
| `down_3` | 0.192 | 0.394 | -0.0985 |
| `down_4` | 0.103 | 0.304 | -0.1060 |
| `posteam_timeouts_remaining` | 2.581 | 0.752 | +0.0308 |
| `defteam_timeouts_remaining` | 2.598 | 0.720 | -0.1046 |
| `yardline_100*late` | 26.047 | 20.263 | -0.1749 |
| `log_ydstogo*late` | 1.025 | 0.704 | +0.1536 |
| `goal_to_go*late` | 0.033 | 0.147 | +0.0839 |
| `down_2*late` | 0.156 | 0.286 | +0.0405 |
| `down_3*late` | 0.100 | 0.242 | +0.0287 |
| `down_4*late` | 0.055 | 0.187 | -0.0167 |
| `posteam_timeouts_remaining*late` | 1.274 | 0.816 | -0.0547 |
| `defteam_timeouts_remaining*late` | 1.284 | 0.807 | +0.1188 |
| intercepto | | | +0.0155 |

Linhas no ajuste: 549270. `params_sha256`: `f02afd8a74fecc2dae8f69da0e836d724a209a09df2802a22cd90d8deabb0e16`.

Prior depois do corte: `hub-wp-pregame` versão 6 (params_sha256 `730aa9d216bf72dcd8bc36b9e12ae049c705535aab3cfad85399cdc512ec8172`).

## Limitações

- Só regulação de jogos com vencedor, de 2013 em diante. Ficam de fora e são contados: 14 jogos empatados (2571 jogadas), 3890 jogadas de prorrogação e 79811 jogadas de 2011-2012 (só servem para ajustar o prior). O modelo não publica nada em prorrogação.
- Prior pré-jogo fora da amostra: a especificação `logit_combo` do `hub-wp-pregame` é reajustada a cada semana só com jogos de kickoff anterior (a 1ª semana de 2013 usa 533 jogos de 2011-2012), tanto no treino quanto no teste. Depois do corte o prior é o champion congelado, ajustado até a semana 12 de 2026. Nos 178 jogos completos de 2026, o prior do refit semanal difere do champion congelado em 0.21 pp em média (máximo 1.29 pp).
- A especificação `logit_combo` foi escolhida no backtest pré-jogo de 2018+, que coincide com os anos de teste deste modelo. Isso não vaza resultado de jogo para a feature de jogo, mas é uma escolha feita olhando esses anos (ganhos de ordem de milésimo entre 5 candidatos).
- As jogadas de um mesmo jogo não são independentes (efeito de desenho de ~78 medido com o `wp` do nflverse). Todo intervalo e toda comparação usa bootstrap por jogo (2.000 réplicas, semente 0, pareado); diferenças de poucos milésimos só aparecem com a comparação pareada. Uma jogada, peso 1.
- `nflverse_wp` e `nflverse_vegas_wp` são REFERÊNCIAS fora da regra. A `wp` do nflverse não usa a linha de aposta: o ganho do modelo sobre ela vem do prior pré-jogo e se concentra no início do jogo. Contra a `vegas_wp` (a do nflverse com a linha de aposta) o modelo perde em todas as temporadas e faixas de tempo. Nos últimos 2 minutos o modelo subestima quem lidera. Empates (14 jogos) são excluídos e jogos com prorrogação são rotulados pelo vencedor final. `market_prior` é a fórmula com o prior trocado pelo moneyline de fechamento: o mercado nunca é feature (H-D12) e a diferença modelo − referência não é vantagem, edge nem valor.
- Não vê lesões, quarterback em campo nem as decisões táticas; o fim de jogo (ajoelhar, spike, timeouts) entra só pelos números do estado. Mudanças de regra e de ritmo (kickoff 2024/2025, de 149 para 142 jogadas por jogo, prorrogação com duas posses) aparecem na calibração por temporada.
- `no_play`, ajoelhar e spike ficam nas linhas com o mesmo peso (o estado antes do snap é real e conhecido).
- A porta de monotonicidade é avaliada no ajuste final (o que seria registrado); a regra de seleção do desenho é aplicada depois do harness, sobre as previsões walk-forward guardadas (`design_selection.json` no pai).
- Corte próprio (H-D19): 2026-12-25T00:00:00Z, antes do 1º kickoff da semana 16 de 2026. Backtest, seleção e ajuste final usam só jogadas anteriores; as posteriores (~61 jogos) são a avaliação prospectiva do champion congelado, que só detecta descalibração grosseira (erro-padrão do log loss pooled da ordem de 0,045).
