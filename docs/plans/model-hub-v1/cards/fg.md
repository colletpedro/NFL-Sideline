# Cartão do modelo `fg`

## Objetivo

Estimar a probabilidade de um field goal ser convertido por um kicker MÉDIO da liga, dado o chute (distância), o ambiente (domo, grama, altitude, temperatura, vento), a temporada e o momento do jogo. A soma dessas probabilidades nos chutes de um kicker é o esperado dele; convertidos menos esperados é o FGOE (field goals acima do esperado). Não usa a identidade do kicker e não prevê resultado de jogo.

## Dados

- data_id: `62a52f12c31d19e40ecd8a471f3ee9f1b998e564c5205b6924e8589dfe02eb6b`
- Alvo: `made`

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

Execuções filhas registradas: 45. Métricas agregadas são *pooled*: previsões de todos os splits concatenadas e a métrica calculada uma vez.

## Resultados (pooled)

| modelo | papel | n | log_loss | brier | ece | auc |
|---|---|---|---|---|---|---|
| `distance_logit` | baseline | 9368 | 0.36936 | 0.11532 | 0.02160 | 0.76520 |
| `league_rate` | baseline | 9368 | 0.42824 | 0.12973 | 0.00223 | 0.49538 |
| `logit_hinge` **(selecionado)** | candidate | 9368 | 0.36795 | 0.11486 | 0.01883 | 0.76503 |
| `logit_hinge_ctx` | candidate | 9368 | 0.36967 | 0.11468 | 0.01065 | 0.76347 |
| `logit_hinge_ctx_dw` | candidate | 9368 | 0.36969 | 0.11470 | 0.01071 | 0.76336 |

## Regra de seleção e resultado

- Regra (fixada antes do backtest): min pooled log_loss entre candidatos; precisa ser melhor que o melhor baseline por mais de 0.
- Modelo selecionado: `logit_hinge`
- Bate os baselines: sim

## Versões

- git_commit: `b716f7eef0473bccfbaa868aa3519339f54540ed` (git_dirty: false)
- harness_version: `0.2.0`
- model_code_sha256: `05361ad444869b31aae42f09ed543a1b6b17d235198f51d1eb6bda97dfea1c6f`
- config_sha256: `91e6eb019816516da919a959b098d9adf7206bfbd97d8cd3111f3d3f5006db79`
- seed: 0
- Execução pai MLflow: `6ab6566a5143432da6b4b8f457790415`

## Hiperparâmetros fixos

| modelo | papel | parâmetros |
|---|---|---|
| `distance_logit` | baseline | `{"C": 1.0, "cold_f": 40.0, "fit_intercept": true, "hinge_knots": [30.0, 40.0, 50.0, 55.0], "kind": "logit", "nulls": "erro (o treino preenche clima antes)", "scaling": "média e desvio-padrão do treino", "terms": ["distance"]}` |
| `league_rate` | baseline | `{"estimate": "média de made no treino", "kind": "constant"}` |
| `logit_hinge` | candidate | `{"C": 1.0, "cold_f": 40.0, "fit_intercept": true, "hinge_knots": [30.0, 40.0, 50.0, 55.0], "kind": "logit", "nulls": "erro (o treino preenche clima antes)", "scaling": "média e desvio-padrão do treino", "terms": ["distance", "hinge"]}` |
| `logit_hinge_ctx` | candidate | `{"C": 1.0, "cold_f": 40.0, "fit_intercept": true, "hinge_knots": [30.0, 40.0, 50.0, 55.0], "kind": "logit", "nulls": "erro (o treino preenche clima antes)", "scaling": "média e desvio-padrão do treino", "terms": ["distance", "hinge", "indoor", "grass", "high_altitude", "temp", "wind", "weather_missing", "season", "late_close", "postseason"]}` |
| `logit_hinge_ctx_dw` | candidate | `{"C": 1.0, "cold_f": 40.0, "fit_intercept": true, "hinge_knots": [30.0, 40.0, 50.0, 55.0], "kind": "logit", "nulls": "erro (o treino preenche clima antes)", "scaling": "média e desvio-padrão do treino", "terms": ["distance", "hinge", "indoor", "grass", "high_altitude", "temp", "wind", "weather_missing", "season", "late_close", "postseason", "distance_x_wind", "cold"]}` |

## Por temporada de teste

| temporada | n | taxa real | `logit_hinge` previsto | `logit_hinge` log loss | `distance_logit` previsto | `distance_logit` log loss |
|---|---|---|---|---|---|---|
| 2018 | 989 | 0.844 | 0.836 | 0.3633 | 0.837 | 0.3630 |
| 2019 | 1018 | 0.818 | 0.842 | 0.3953 | 0.842 | 0.3965 |
| 2020 | 1015 | 0.846 | 0.828 | 0.3696 | 0.829 | 0.3708 |
| 2021 | 1076 | 0.853 | 0.834 | 0.3538 | 0.833 | 0.3555 |
| 2022 | 1105 | 0.854 | 0.827 | 0.3635 | 0.826 | 0.3657 |
| 2023 | 1107 | 0.858 | 0.832 | 0.3497 | 0.830 | 0.3520 |
| 2024 | 1166 | 0.842 | 0.822 | 0.3794 | 0.820 | 0.3817 |
| 2025 | 1140 | 0.856 | 0.816 | 0.3658 | 0.816 | 0.3654 |
| 2026 | 752 | 0.846 | 0.812 | 0.3739 | 0.810 | 0.3769 |

## Calibração por decis: `logit_hinge` (pooled)

| decil | n | previsto médio | observado | observado − previsto |
|---|---|---|---|---|
| 1 | 933 | 0.564 | 0.617 | +0.053 |
| 2 | 930 | 0.679 | 0.719 | +0.040 |
| 3 | 915 | 0.730 | 0.736 | +0.005 |
| 4 | 944 | 0.783 | 0.794 | +0.011 |
| 5 | 947 | 0.827 | 0.825 | -0.003 |
| 6 | 949 | 0.877 | 0.907 | +0.031 |
| 7 | 920 | 0.918 | 0.935 | +0.017 |
| 8 | 945 | 0.947 | 0.961 | +0.014 |
| 9 | 937 | 0.968 | 0.978 | +0.010 |
| 10 | 948 | 0.982 | 0.991 | +0.008 |

## Coeficientes do champion (`hub-fg@1`)

Log-odds de converter por desvio-padrão do treino de cada coluna.

| coluna | média | desvio | coeficiente |
|---|---|---|---|
| `distance` | 38.589 | 10.440 | -1.3900 |
| `hinge_30` | 9.839 | 8.793 | -0.0528 |
| `hinge_40` | 3.762 | 5.361 | +0.2880 |
| `hinge_50` | 0.624 | 1.889 | +0.0903 |
| `hinge_55` | 0.125 | 0.836 | -0.1056 |

Intercepto +2.1260; chutes no ajuste: 16685.

## Limitações

- Sem identidade do kicker, snapper ou holder nas features: o modelo descreve o chutador médio. O FGOE de um kicker é a diferença entre o que ele fez e esse médio, com incerteza binomial (soma de p(1-p)).
- Clima é por JOGO, não por jogada, e parte vem do texto livre `weather` (em 2026 a coluna numérica `temp` vem nula em ~2/3 dos jogos ao ar livre). Chutes ao ar livre ainda sem clima: 38 de 11895 (marcados por `weather_missing`, preenchidos com 60 °F e 8 mph).
- Altitude só para Denver e Cidade do México. Gramado molhado, chuva e neve não entram.
- `season` entra linear: a tendência de melhora dos kickers é extrapolada para a temporada seguinte.
- Chutes de desespero (> 60 jardas) são raros; as previsões lá têm pouca informação.
- Corte próprio (H-D16): 2026-12-04T00:00:00Z, antes do 1º jogo da semana 13 de 2026. Backtest, seleção e ajuste final usam só chutes anteriores; os posteriores são a avaliação prospectiva do champion congelado.
- Desenho dos candidatos herdado de um protótipo (branch `ml/fg-model`, spline + gradient boosting) avaliado só até 2025; no hub a distância usa hinges fixos (como o EP) e o gradient boosting ficou fora (o hub não guarda modelos em pickle e, no protótipo, ele perdeu para a logística).
