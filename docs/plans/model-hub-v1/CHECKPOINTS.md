# Checkpoints do hub de modelos

## H0 — Plano (24/11/2026)

- Fatos levantados por dois `hub-scout` (Haiku): [facts/etl-data.md](facts/etl-data.md) e
  [facts/conventions.md](facts/conventions.md).
- Achado que mudou o plano: o raw da ETL tem PBP 2026 só até a semana 2 (última data 2026-09-21) e não tem
  temporadas antes de 2023 nem 2024 → aquisição própria (H-D3).
- Todas as colunas do EP existem no PBP (372 colunas), inclusive as 7 probabilidades do modelo do nflverse;
  não existe coluna `next_score*`, o alvo será derivado.

## H1 — Aquisição (24/11/2026)

- `acquire.py` + `cli.py acquire`; 16 temporadas (2011–2026) em 39,7 s; `acquisition_id`
  `2d6be326636857b500f62b79174471e3168d3ca801fd0cb24405931018844bd6`; `raw/` = 215 MB.
- 2026 com PBP nas semanas 1–11 (163 jogos), última `game_date` 2026-11-23.

## H2 — Feature store (24/11/2026)

- `build_id` `d1a6cb7857659ce01bd658a2da530e20c981f2394fc7d3b946121eab88788382` (2,0 s; reuso em 0,6 s).
- Linhas: plays 751.910 (633.230 `ep_eligible`), games 4.368, team_game 8.518, team_asof 8.736.
- Conferência do orquestrador: frequência real de cada `next_score_type` × probabilidade média do nflverse nas
  jogadas elegíveis: TD 0,3454/0,3442; FG 0,2655/0,2715; OPP_TD 0,1475/0,1469; OPP_FG 0,0990/0,0956;
  NO_SCORE 0,1365/0,1366; SAFETY 0,0034/0,0028; OPP_SAFETY 0,0026/0,0023. Pontos médios do alvo crescem de
  −0,71 (90+ jardas) a 5,04 (0–9 jardas), monotônico.

## H3 — Harness (24/11/2026)

- `metrics.py`, `hubtrack.py`, `backtest.py`, `register.py`, `card.py`, `model_code/json_linear_pyfunc.py`.
- Suíte completa: 91 testes, verde em duas execuções seguidas.
- Revisão adversarial H1–H3 em andamento.

## Revisão 1 (24/11/2026) — `hub-reviewer` (Sonnet)

- C1 crítico: siglas históricas (OAK/SD/STL) nos schedules × atuais no PBP → 323 linhas de `team_game` com time
  fora do jogo e 160 com placar invertido. Confirmado pelo orquestrador. Corrigido (H-D9).
- M1 safety em punt com recuo do retornador; M2/M3 cache sobrescrito e manifesto inconsistente (H-D10);
  M4 idempotência sem dados/código; M5 registro sem amarração ao selecionado (H-D11); B1–B5. Todos corrigidos
  com teste. Reconciliação de pontos × placar: 0 divergências em 4.259 jogos.
- Nova aquisição `f39993a2…` (migração para layout por sha), build `e03a2645…`.

## H4 — Expected Points v1 (24/11/2026)

- Backtest real (pai `2e7ac84a2a3b433aa817afc2f224aca0`, 100 s): logit_hinge 1,28304 log loss; nflverse
  (referência) 1,26825; melhor baseline 1,42683. Selecionado `logit_hinge`, `hub-ep` v2 @champion.
- 633.230 previsões em lote; cartão em [cards/ep.md](cards/ep.md).

## Revisão 2 (24/11/2026)

- Sem crítico/alto. Correções da revisão 1 confirmadas com prova; pyfunc × ajuste em memória: diferença 0,0;
  log loss recalculado do zero igual ao MLflow.
- Viés de +0,08 do EP explicado: deriva temporal (alvo médio 1,58 em 2011 → 2,10 em 2026, r = 0,90); sem erro
  de construção (viés em amostra −0,0001).
- M-1 (acquire por subconjunto troca a aquisição atual) e L-1..L-6 em correção.
- CI: job `model-hub` adicionado ao `research-ci.yml`; simulação local com home vazio: 133 passam, 7 `real_data` pulam.

## H5 — Fechamento (24/11/2026)

- M-1 e L-1..L-6 corrigidos. Build final `8631a979…`; pai final `455f23721b304e7980a8c24777333c88`;
  `hub-ep` v3 @champion (`params_sha256` `baed31a3…`); métricas pooled inalteradas (logit_hinge 1,28304;
  nflverse 1,26825; n = 350.829). 633.229 previsões, `in_sample: true` conferido por impressão digital.
- Verificação final do orquestrador: 151 testes verdes; simulação do CI com home vazio 144 passam / 7 pulam;
  nenhum diff em código congelado nem fora do escopo; nenhum pickle em `hub-ep`; raw da ETL intocado;
  home do hub = 467 MB (fora do Git).

## H8 — EP v2 (25/11/2026)

- Candidatos `logit_hinge_hl2`/`hl4` (peso 0,5^(idade/meia-vida), normalizado para média 1). Backtest real
  967 s, pai `af769b33…`. Selecionado `logit_hinge_hl4` (log loss 1,28267 vs 1,28304 sem peso); viés pooled
  +0,079 → +0,049. `hl2` tem viés menor (+0,030) mas log loss 0,00012 pior; regra mantida (escolher pelo viés
  depois de ver o teste seria seleção no teste). `hub-ep` v4 @champion.

## H6 — Ratings de times (25/11/2026)

- 184 splits semanais (2018 s1 – 2026 s11), 1.288 filhas, 406 s. n = 2.390 jogos de teste.
- RMSE da margem: market (referência) 12,696; **elo** 13,077 (selecionado); ridge_decay_hl17 13,113;
  asof_linear 13,114; hfa (baseline) 14,232; zero 14,307. Acerto do vencedor: market 66,4%, elo 64,1%,
  hfa 54,2%. Elo vence o hfa em todas as temporadas e perde do mercado em todas.
- Hiperparâmetros do Elo/ridge fixados num piloto walk-forward 2013–2017 (sem ver 2018+).
- `hub-ratings` v1 @champion (elo); histórico semanal walk-forward 2012–2026 (9.952 linhas). Top atual: BUF,
  JAX, SF, LA, SEA; fundo: TEN, ARI, NYJ, MIA, LV. Suíte: 178 verdes.

## Revisão 3 (25/11/2026) — ratings e EP v2

- Sem crítico/alto. RMSE recalculado do zero bate com o MLflow para elo, ridge_hl17, asof_linear, market, hfa,
  zero; 0 vazamentos nos 184 splits; `ratings_history` recalculado em 4 semanas com diferença 0,0; EP v2 s2026
  recalculado igual; champions = ajuste em memória.
- M1 (pai dos ratings gerado antes de uma edição) e B1 (piloto sem artefato) corrigidos: `pilots/ratings_pilot.py`
  + resultados versionados (só 2013–2017; teste prova que 2018+ não muda nada). Achado honesto: só k=0,07
  coincide com o ótimo do piloto; a configuração usada é a 9ª de 180 (+0,011 RMSE); ridge λ=5/hl17 é o ótimo.
  Nenhum hiperparâmetro trocado após o teste. Pai novo `bb7d2992…`, `hub-ratings` v2, métricas idênticas.
- Suíte: 201 verdes.

## H7 — WP pré-jogo (25/11/2026)

- Elo pré-jogo online para todos os jogos (teste: mudar o jogo X não altera features com kickoff ≤ X).
  4.245 jogos modelados (14 empates fora); 184 splits semanais; n = 2.381; pai `06a4f0ba…` (reaproveitado
  após a edição de `ratings.py`, o que confirma que o hash de código bate com a árvore).
- Log loss pooled: market (referência) 0,6089; **logit_combo** 0,6334 (selecionado); demais candidatos até
  0,6365 (diferença entre candidatos 0,003, escolha não robusta); home_rate 0,6907; coin 0,6931.
- `hub-wp-pregame` v4 @champion; 4.368 previsões (2.381 fora da amostra, 1.878 dentro, 109 futuras);
  `upcoming` com os 16 jogos da semana 12 de 2026, modelo × mercado.
- Revisão 4 (WP): sem crítico/médio. Elo recalculado do zero igual em 4.368 jogos; quinta × domingo sem efeito
  (nenhum time joga duas vezes na semana; log loss com Elo congelado idêntico); log loss do combo e do market
  recalculados iguais ao MLflow. Dois ajustes de texto no cartão (viés global +2,5 pp; seleção não significativa,
  Elo puro equivalente). Backtest refeito (pai `7143d28f…`, métricas idênticas), `hub-wp-pregame` v5 @champion.
- Fechamento da rodada: 201 testes verdes; simulação do CI 192 passam / 9 pulam; nenhum diff fora do escopo;
  nenhum pickle em `hub-*`.
## Revisão do dono — PR #2 (25/11/2026)

- Três correções em `research/model_hub`, cada uma com teste que falhava antes: (1) `kickoff_utc` nulo vira
  `FeatureError` listando os `game_id` (real: 0 nulos em 4.368 jogos); (2) jogadas ordenadas por
  (`game_id`, `order_sequence`, `play_id`) no alvo e em todo cálculo sequencial, com fallback por jogo para
  `play_id` se houver `order_sequence` nulo (real: 0 de 751.910; 72 pares repetidos desempatados por `play_id`);
  (3) campo neutro: `plays.neutral` vem de `games.location == "Neutral"` (83 jogos) e `posteam_home_field` =
  `posteam_is_home` e não `neutral`; o EP usa essa feature (`RECIPE_VERSION` 2).
- Novo build `f23d7e598a7d2827147769722a68645a80c4299c6189cedc807ed7512c559e7c` (aquisição `f39993a2…`).
  Rótulos alterados: 368 jogadas (305 `ep_eligible`) em 134 jogos; trocas mais comuns OPP_TD→TD (55),
  NO_SCORE→FG (40), OPP_TD→FG (37). Reconciliação de pontos × placar e `half` × `game_half`: 0 divergências.
- Backtest real (pai `04b17d60a592443780e3a6d2cd7df3db`): logit_hinge 1,28260 log loss (antes 1,28304), brier
  0,66338; nflverse (referência) 1,26782; melhor baseline 1,42647. Selecionado `logit_hinge`;
  `hub-ep` v5 @champion (`params_sha256` `b7502da00402…`); 633.229 previsões; cartão regravado.
- Dois runs MLflow órfãos de um backtest duplicado interrompido foram marcados `KILLED`. Suíte: 157 testes verdes.

## Revisão do dono — PR #3 e congelamento prospectivo (25/11/2026)

- Correções: avaliação prospectiva (H-D15, corte 2026-11-25T00:00Z, antes do 1º kickoff da semana 12 em
  2026-11-26T01:00Z); diferença modelo−mercado rotulada `model_minus_market_pp` com aviso fixo e
  `large_disagreement` (> 10 pp), regra de publicação no GUARDRAILS; pyfunc de ratings aplica a regressão de
  temporada com `season`. EP v2 declarado no cartão como escolhido olhando o teste (ganho do tamanho do ruído).
- Rerun final sobre o build `f23d7e59…` (ordem cronológica + campo neutro): EP `logit_hinge_hl4` 1,28221
  (pai `5522cda5…`, v6); ratings `elo` RMSE 13,07725 (pai `b4d73b66…`, v3); WP `logit_combo` 0,63344
  (pai `a95b504f…`, v6). Suíte: 223 verdes.
- `prospective/freeze.json` gravado às 20:48Z com ep v6, ratings v3, wp-pregame v6 — nenhum dado ≥ corte visto.

## Avaliação prospectiva — semana 12 de 2026 (01/12/2026)

- Aquisição `15e4fb48…` (2026 até a semana 12, último jogo em 2026-11-30); build `62a52f12…`. Champions
  conferidos contra `prospective/freeze.json` (ep v6, ratings v3, wp-pregame v6; versão e `params_sha256`).
- Resultados (`role=prospective` no MLflow), só dados com kickoff ≥ 2026-11-25T00:00Z:

  | Modelo | n | Champion | Referência |
  |---|---|---|---|
  | WP pré-jogo | 16 jogos | log loss 0,602, Brier 0,210, acerto 10/16 | mercado 0,621; moeda 0,693 |
  | Ratings | 16 jogos | RMSE 11,36, MAE 8,22, acerto 10/16 | spread 11,41; zero 12,44 |
  | EP | 2.312 jogadas | log loss 1,318, viés −0,30 | nflverse 1,308, viés −0,35 |

- Leitura: 16 jogos são insuficientes para afirmar vantagem sobre o mercado (no backtest de 2.381 jogos o
  mercado foi melhor). Nas 6 discordâncias > 10 pp entre WP e mercado, o lado do modelo acertou 2. O viés
  negativo do EP aparece também no nflverse (semana de pontuação baixa).
- Próximo: repetir a cada semana fechada (`cli.py acquire --season 2026`, `build`, `prospective <modelo>`),
  sem alterar os champions congelados.
