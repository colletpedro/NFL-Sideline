# Cartão do modelo `ep`

## Objetivo

Estimar, para cada jogada de ataque (1ª a 4ª descida), a probabilidade de cada um dos 7 desfechos do próximo placar da metade (TD, FG, safety do time com a posse; os três do adversário; nenhum) e o Expected Points (EP) = soma de probabilidade × pontos (+7, +3, +2, -7, -3, -2, 0). É a base de WP, 4º down e PROE no hub; não prevê o vencedor.

## Dados

- data_id: `f23d7e598a7d2827147769722a68645a80c4299c6189cedc807ed7512c559e7c`
- Alvo: `next_score_type`

## Tarefa

- Tipo: multiclass (classes: TD, FG, SAFETY, OPP_TD, OPP_FG, OPP_SAFETY, NO_SCORE)
- Métrica primária: `log_loss` (menor é melhor)
- Métricas: `log_loss`, `brier`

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

| modelo | papel | n | log_loss | brier | ep_mae | ep_rmse |
|---|---|---|---|---|---|---|
| `freq` | baseline | 350829 | 1.52311 | 0.75510 | 4.13374 | 4.87260 |
| `freq_field_down` | baseline | 350829 | 1.42647 | 0.71462 | 3.73336 | 4.56667 |
| `nflverse` | reference (fora da regra) | 350829 | 1.26782 | 0.65576 | 3.64626 | 4.53738 |
| `logit_basic` | candidate | 350829 | 1.43303 | 0.71761 | 3.71182 | 4.56378 |
| `logit_hinge` **(selecionado)** | candidate | 350829 | 1.28260 | 0.66338 | 3.66620 | 4.54680 |
| `logit_state` | candidate | 350829 | 1.29972 | 0.67120 | 3.66202 | 4.55634 |

## Regra de seleção e resultado

- Regra (fixada antes do backtest): min pooled log_loss entre candidatos; precisa ser melhor que o melhor baseline por mais de 0.
- Modelo selecionado: `logit_hinge`
- Bate os baselines: sim

## Versões

- git_commit: `6825626816941f472ea753a80d56da23ed483103` (git_dirty: true)
- harness_version: `0.2.0`
- model_code_sha256: `b7aa0c614817e598b9069ed037279e1f44ef9679f65fbae8d6efbec3c8d431f8`
- config_sha256: `f81ba824e2b6956e226e646d0d9f7913fc24bce68cc533558bc272ebdde880db`
- seed: 0
- Execução pai MLflow: `04b17d60a592443780e3a6d2cd7df3db`

## Log-loss por temporada de teste

| split | `logit_hinge` | `freq_field_down` | `nflverse` |
|---|---|---|---|
| s2018 | 1.26591 | 1.42133 | 1.24051 |
| s2019 | 1.29381 | 1.44392 | 1.27097 |
| s2020 | 1.28529 | 1.43031 | 1.27278 |
| s2021 | 1.26651 | 1.41132 | 1.25361 |
| s2022 | 1.29606 | 1.42916 | 1.28514 |
| s2023 | 1.28427 | 1.43562 | 1.27464 |
| s2024 | 1.29847 | 1.42826 | 1.28646 |
| s2025 | 1.27655 | 1.42133 | 1.26584 |
| s2026 | 1.27160 | 1.41097 | 1.25332 |

## Calibração do EP por decis (`logit_hinge`, pooled)

| decil | n | EP previsto (média) | pontos reais (média) | diferença |
|---|---|---|---|---|
| 1 | 35083 | -0.932 | -0.798 | +0.135 |
| 2 | 35083 | 0.187 | 0.203 | +0.015 |
| 3 | 35083 | 0.669 | 0.776 | +0.106 |
| 4 | 35083 | 1.085 | 1.208 | +0.123 |
| 5 | 35062 | 1.511 | 1.564 | +0.053 |
| 6 | 35103 | 1.994 | 2.050 | +0.056 |
| 7 | 35083 | 2.539 | 2.646 | +0.108 |
| 8 | 35083 | 3.158 | 3.213 | +0.055 |
| 9 | 35083 | 3.957 | 4.045 | +0.088 |
| 10 | 35083 | 5.128 | 5.181 | +0.053 |

## Registro

- `hub-ep@champion` = versão 5 (params_sha256 `b7502da0040284197147eb61bcaa2df55132d134f672f86a089681d8eb12df63`)

## Limitações

- A referência `nflverse` foi treinada com dados que incluem as temporadas de teste (inclusive jogadas futuras ao split), portanto é OTIMISTA: serve de teto de comparação, não de adversário justo. Ela está fora da regra de seleção.
- O backtest é walk-forward por temporada (treino 2011..s-1, teste s, de 2018 até a última temporada); 2026 está incompleta (até a última semana adquirida). As métricas são pooled sobre todos os testes.
- O alvo é o próximo evento de pontuação na MESMA metade (prorrogação = metade 3); PAT e conversão de 2 pts não são eventos. Fim de metade sem pontuação = NO_SCORE.
- Entram só jogadas `ep_eligible` (down 1-4, sem kickoff, PAT nem 2 pts). Linhas inválidas são excluídas, não imputadas, para TODOS os modelos: 1 de 633230 (nulo em coluna bruta: 0; sem alvo: 0; probabilidades do nflverse nulas ou zero: 1).
- Os modelos usam só situação de jogo (campo, descida, distância, tempo, timeouts, mando, prorrogação, teto fechado); não conhecem placar, força dos times nem clima. EP condicional ao placar fica para o WP.
- As previsões em lote (`predict ep`) usam o champion ajustado com TODAS as jogadas: são dentro da amostra. Para avaliação use o backtest.
- Baselines com suavização de Laplace (+1 por classe) para evitar probabilidade zero no log-loss.
- Deriva temporal: o EP walk-forward fica cerca de 0,08 ponto ABAIXO do real, porque a pontuação média por jogada subiu de ~1,58 (2011) para ~2,10 (2026) e o treino mistura épocas; a próxima versão deve testar ponderação por recência.
- A referência `nflverse` pode incluir as temporadas de teste no seu treino (a versão do modelo nflverse não está fixada), então pode haver vazamento a favor dela, em grau desconhecido.
- Há uma descontinuidade de cerca de 0,3 ponto no EP na fronteira goal-to-go (1ª&gol na 10 vs 1ª&10 na 11), efeito da variável `goal_to_go` e do encaixe linear por partes; não é suavizada.
