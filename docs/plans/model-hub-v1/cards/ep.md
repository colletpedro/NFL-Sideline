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

Execuções filhas registradas: 72. Métricas agregadas são *pooled*: previsões de todos os splits concatenadas e a métrica calculada uma vez.

## Resultados (pooled)

| modelo | papel | n | log_loss | brier | ep_bias | ep_mae | ep_rmse |
|---|---|---|---|---|---|---|---|
| `freq` | baseline | 350829 | 1.52311 | 0.75510 | 0.19380 | 4.13374 | 4.87260 |
| `freq_field_down` | baseline | 350829 | 1.42647 | 0.71462 | 0.08711 | 3.73336 | 4.56667 |
| `nflverse` | reference (fora da regra) | 350829 | 1.26782 | 0.65576 | -0.00980 | 3.64626 | 4.53738 |
| `logit_basic` | candidate | 350829 | 1.43303 | 0.71761 | 0.07195 | 3.71182 | 4.56378 |
| `logit_hinge` | candidate | 350829 | 1.28260 | 0.66338 | 0.07926 | 3.66620 | 4.54680 |
| `logit_hinge_hl2` | candidate | 350829 | 1.28237 | 0.66296 | 0.03003 | 3.65985 | 4.54634 |
| `logit_hinge_hl4` **(selecionado)** | candidate | 350829 | 1.28221 | 0.66305 | 0.04869 | 3.66209 | 4.54628 |
| `logit_state` | candidate | 350829 | 1.29972 | 0.67120 | 0.07179 | 3.66202 | 4.55634 |

## Regra de seleção e resultado

- Regra (fixada antes do backtest): min pooled log_loss entre candidatos; precisa ser melhor que o melhor baseline por mais de 0.
- Modelo selecionado: `logit_hinge_hl4`
- Bate os baselines: sim

## Versões

- git_commit: `ed648b3153969ddf5a3e22f6b902a50381f477d5` (git_dirty: false)
- harness_version: `0.2.0`
- model_code_sha256: `6b7e26d77193975c26761c1f0578b15b32c758ded4e4ad348922d0a787d5e319`
- config_sha256: `fc272ae97a167ff2de9f31fedd8544bb16f5ff6cc502993a33d7a8447d5fe982`
- seed: 0
- Execução pai MLflow: `5522cda5c23e4192a7d60e3950bfeeff`

## Log-loss por temporada de teste

| split | `logit_hinge_hl4` | `freq_field_down` | `nflverse` |
|---|---|---|---|
| s2018 | 1.26586 | 1.42133 | 1.24051 |
| s2019 | 1.29363 | 1.44392 | 1.27097 |
| s2020 | 1.28497 | 1.43031 | 1.27278 |
| s2021 | 1.26475 | 1.41132 | 1.25361 |
| s2022 | 1.29705 | 1.42916 | 1.28514 |
| s2023 | 1.28460 | 1.43562 | 1.27464 |
| s2024 | 1.29786 | 1.42826 | 1.28646 |
| s2025 | 1.27595 | 1.42133 | 1.26584 |
| s2026 | 1.26976 | 1.41097 | 1.25332 |

## Calibração do EP por decis (`logit_hinge_hl4`, pooled)

| decil | n | EP previsto (média) | pontos reais (média) | diferença |
|---|---|---|---|---|
| 1 | 35083 | -0.917 | -0.789 | +0.128 |
| 2 | 35083 | 0.218 | 0.191 | -0.027 |
| 3 | 35083 | 0.707 | 0.770 | +0.063 |
| 4 | 35083 | 1.122 | 1.221 | +0.099 |
| 5 | 35082 | 1.547 | 1.548 | +0.001 |
| 6 | 35083 | 2.031 | 2.067 | +0.036 |
| 7 | 35083 | 2.574 | 2.652 | +0.078 |
| 8 | 35083 | 3.187 | 3.201 | +0.014 |
| 9 | 35083 | 3.974 | 4.044 | +0.070 |
| 10 | 35083 | 5.160 | 5.184 | +0.024 |

## Viés do EP (média real - previsto; mais perto de zero é melhor)

| modelo | log_loss pooled | brier pooled | ep_mae pooled | ep_bias pooled |
|---|---|---|---|---|
| `logit_hinge` | 1.28260 | 0.66338 | 3.66620 | +0.0793 |
| `logit_hinge_hl2` | 1.28237 | 0.66296 | 3.65985 | +0.0300 |
| `logit_hinge_hl4` | 1.28221 | 0.66305 | 3.66209 | +0.0487 |

## Viés do EP por temporada de teste

| split | `logit_hinge` | `logit_hinge_hl2` | `logit_hinge_hl4` |
|---|---|---|---|
| s2018 | +0.0898 | +0.0587 | +0.0725 |
| s2019 | +0.0251 | -0.0122 | +0.0041 |
| s2020 | +0.1859 | +0.1518 | +0.1650 |
| s2021 | +0.0973 | +0.0374 | +0.0646 |
| s2022 | +0.1071 | +0.0438 | +0.0693 |
| s2023 | +0.0207 | -0.0467 | -0.0197 |
| s2024 | +0.0358 | -0.0189 | -0.0027 |
| s2025 | +0.0607 | +0.0153 | +0.0278 |
| s2026 | +0.1037 | +0.0576 | +0.0706 |

## Registro

- `hub-ep@champion` = versão 6 (params_sha256 `776f9a2e795af7ed6df6087f71e9bf3f1271da28a7d6fe2a3d659201658fa12d`)

## Limitações

- A referência `nflverse` foi treinada com dados que incluem as temporadas de teste (inclusive jogadas futuras ao split), portanto é OTIMISTA: serve de teto de comparação, não de adversário justo. Ela está fora da regra de seleção.
- O backtest é walk-forward por temporada (treino 2011..s-1, teste s, de 2018 até a última temporada); 2026 está incompleta (até a última semana adquirida). As métricas são pooled sobre todos os testes.
- O alvo é o próximo evento de pontuação na MESMA metade (prorrogação = metade 3); PAT e conversão de 2 pts não são eventos. Fim de metade sem pontuação = NO_SCORE.
- Entram só jogadas `ep_eligible` (down 1-4, sem kickoff, PAT nem 2 pts). Linhas inválidas são excluídas, não imputadas, para TODOS os modelos: 1 de 633230 (nulo em coluna bruta: 0; sem alvo: 0; probabilidades do nflverse nulas ou zero: 1).
- Os modelos usam só situação de jogo (campo, descida, distância, tempo, timeouts, mando, prorrogação, teto fechado); não conhecem placar, força dos times nem clima. EP condicional ao placar fica para o WP.
- As previsões em lote (`predict ep`) usam o champion ajustado com TODAS as jogadas: são dentro da amostra. Para avaliação use o backtest.
- Baselines com suavização de Laplace (+1 por classe) para evitar probabilidade zero no log-loss.
- Deriva temporal: a pontuação média por jogada subiu de ~1,58 (2011) para ~2,10 (2026). O `logit_hinge` sem pesos tem viés pooled +0.079 (o EP fica abaixo do real); o selecionado (`logit_hinge_hl4`) tem +0.049, com candidatos de ponderação por recência (meia-vida 2 e 4 temporadas) na disputa. O viés é métrica reportada, fora da regra de seleção.
- A referência `nflverse` pode incluir as temporadas de teste no seu treino (a versão do modelo nflverse não está fixada), então pode haver vazamento a favor dela, em grau desconhecido.
- ESCOLHA OLHANDO O TESTE: os candidatos `logit_hinge_hl2` e `logit_hinge_hl4` (ponderação por recência) foram criados DEPOIS de se ver o viés do `logit_hinge` (v1) em 2018-2026, e o mesmo teste walk-forward serviu para escolher entre eles. A seleção não é, portanto, uma estimativa limpa fora da amostra. O ganho de log loss pooled entre `logit_hinge` e o selecionado (1,2830 -> 1,2827, cerca de 0,0003) tem o tamanho do ruído e não deve ser lido como melhora; a correção do viés de nível (`ep_bias`) é o efeito plausível. A avaliação honesta é prospectiva: `cli.py prospective ep` avalia o champion congelado só em jogos com kickoff >= 2026-11-25T00:00Z (H-D15), sem nenhuma escolha de modelo, hiperparâmetro ou regra com esses dados.
- Há uma descontinuidade de cerca de 0,3 ponto no EP na fronteira goal-to-go (1ª&gol na 10 vs 1ª&10 na 11), efeito da variável `goal_to_go` e do encaixe linear por partes; não é suavizada.
