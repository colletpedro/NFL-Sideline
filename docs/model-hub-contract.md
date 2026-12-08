# Contrato público do hub de modelos

Decisão: [ADR-013](adr/013-model-hub-publication.md). Arquivos estáticos em `web-ui/public/data/models/`, lidos pelas
rotas `/models` e `/models/:key` do site. O contrato é independente do [contrato dos snapshots](static-snapshot-contract.md):
cada arquivo traz `contract: "model-hub"` e `schemaVersion: 1`. O cliente (`web-ui/src/services/modelHub.ts`) recusa
qualquer outro par; uma mudança incompatível exige `schemaVersion: 2` e suporte explícito no cliente.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `index.json` | Semana dos dados, corte prospectivo global e um resumo por modelo (`key`, `name`, `question`, `champion`, `cutoffUtc`, `headline`, `pairedInterval`, `metricUnit`, `digits`, `frozenBeforeWeek`) e `fourthGamesSeasons` (anos com arquivo em `fourth_games/`, aditivo) |
| `wp_pregame.json` | WP pré-jogo: backtest, prospectiva jogo a jogo, próxima semana e aviso de mercado |
| `ratings.json` | Ratings: backtest, prospectiva, ranking de forças e margem prevista da próxima semana |
| `ep.json` | Expected points: backtest com calibração, curva em 1ª e 10 e prospectiva por semana |
| `fg.json` | FG esperado: backtest com calibração e referência do nflverse, curva por distância, kickers da temporada e prospectiva |
| `fourth.json` | Decisão de 4ª descida: backtest da conversão, checagem contra a realidade, tendência por temporada, mapa de decisão, tabela por time, maiores chamadas e prospectiva |
| `wp_ingame.json` | WP dentro do jogo: backtest com comparações pareadas contra os baselines e as duas colunas do nflverse, tabela por faixa de tempo, calibração do 4º quarto com alertas, curva de um jogo real e prospectiva (< 100 KB) |
| `fourth_games/<ano>.json` | Não é um modelo: as 4ªs descidas de cada jogo já disputado de UMA temporada, para o painel da página do jogo. Um arquivo por temporada (`index.json.fourthGamesSeasons` lista os anos), carregado sob demanda pela temporada do jogo; sai do mesmo cálculo de `fourth.json`, em JSON compacto (cerca de 550 KB por temporada completa) |

Nenhum outro arquivo existe na pasta (o antigo `fourth_games.json` único foi removido; testado em `research/model_hub/tests/test_publish.py`).

## Campos comuns

- `generatedAt`: timestamp UTC (`YYYY-MM-DDTHH:MM:SSZ`). Só muda quando o conteúdo muda.
- `dataThrough`: `season`, `week` e `lastGameUtc` do último jogo completo nos dados.
- `buildSha256`: prefixo de 12 caracteres do build do feature store.
- `champion` (por modelo): `version` no registro, `algorithm` selecionado, `paramsSha256` e `codeSha256` (prefixos).

## Detalhe de um modelo

- `name`, `question`, `summary`, `target`, `limitations[]`: textos públicos em inglês.
- `backtest`: `testSeasons` (primeira e última), `splits`, `selectionRule` (fixada antes do teste), `selected`,
  `beatsBaselines`, `dataSha256`, `metrics[]` e `rows[]` com `model`, `label`, `role` (`candidate`, `baseline` ou
  `reference`), `selected`, `n` e `metrics`. Opcionais: `bySeason[]` (métrica primária por temporada) e
  `calibration` (decis com `pred`, `actual`, `n`).
- `prospective`: `cutoffUtc` (o corte do modelo: `2026-11-25T00:00:00Z` pela decisão H-D15, exceto o FG, que entrou
  depois e tem `2026-12-04T00:00:00Z` pela H-D16, a 4ª descida, `2026-12-18T00:00:00Z` pela H-D17, e o WP dentro do jogo, `2026-12-25T00:00:00Z` pela H-D19; igual ao `cutoffUtc` do modelo no `index.json`), `unit`, `n`, `metrics` (inclui `hits`,
  quantos jogos o lado do modelo acertou), `references`, `weekly[]` (uma linha por semana com `n` e cada série), `note`
  e um ou mais intervalos `vs<Referência>`. WP e ratings trazem também `nWithMarket` (jogos com linha de mercado) e,
  em `references.market`, o modelo medido só nesses jogos (`modelLogLossSameGames` ou `modelRmseSameGames`); a série
  semanal correspondente é `modelSameGames`. EP, FG e 4ª descida trazem `games` (jogos que contêm as jogadas, chutes ou tentativas).
- `headline` (no `index.json`): modelo e referência medidos sempre nos mesmos jogos; `n` é o número desses jogos.
- Campos aditivos de cada item de `index.models` (o site monta cartões e textos de congelamento só com o índice; todos
  opcionais para o cliente): `pairedInterval` (o intervalo `vs<Referência>` da manchete, o mesmo par do `headline`,
  ou `null`; definido em `publish.HEADLINE_INTERVAL`), `metricUnit` (`"log loss"` ou `"pts RMSE"`) e `digits`
  (casas decimais), de `publish.METRIC_DISPLAY`, e `frozenBeforeWeek` (semana do primeiro jogo com kickoff >=
  `cutoffUtc`, derivada do calendário do build; `null` se não houver).

Intervalo (`vsMarket`, `vsCoin`, `vsZero`, `vsNflverse`, `vsTable`): `diff` = modelo − referência na métrica de perda (log loss
ou RMSE), com `lo` e `hi` do intervalo de 95% por bootstrap pareado que reamostra jogos inteiros (`resamples` = 2000,
semente fixa, `clusters` = jogos). Negativo significa modelo melhor. Pode ser `null` sem jogos comparáveis.

## Específicos

- WP pré-jogo: jogos com `pHomeModel`, `pHomeMarket` (probabilidade justa do moneyline por remoção proporcional da
  margem, ou `null`), `modelMinusMarketPp` (`null` se faltar um dos dois), `largeGap` (|diferença| acima de
  `largeGapThresholdPp`, hoje 10) e `homeWon` (`null` em jogo futuro ou empate). `marketNotice` acompanha sempre a
  diferença. `upcoming` é a próxima semana com jogos pendentes; ali o mercado é a última linha na publicação, não a
  de fechamento.
- Ratings: `ranking.asOfUtc` (kickoff do último jogo considerado) e `ranking.teams[]` com `rank`, `team`, `rating` (Elo online até o último jogo completo, com os
  hiperparâmetros do champion), `ratingAtFreeze` (champion congelado) e o retrospecto da temporada. Jogos com
  `predMargin` (champion congelado), `spread` (mesmo sinal: positivo = mandante favorito) e `actualMargin`.
- EP: `curve.points[]` com o EP médio do modelo e do nflverse em 1ª e 10 por faixa de 10 jardas (`yardsToGoal` é o
  centro da faixa). É descritivo, não uma métrica de desempenho.
- FG: `backtest.reference` traz o `fg_prob` do nflverse nos mesmos chutes de teste (`logLoss`, `brier`,
  `modelLogLoss`, `n`, `note`); é dentro da amostra do nflverse, só referência. `curve.points[]` agrupa os chutes de
  teste em faixas de 5 jardas (`from`, `to`, `n`, taxa real `actual`, média do modelo walk-forward `model` e do
  `nflverse`). `kickers` (temporada de `dataThrough`, previsões sempre fora da amostra): `rows[]` com o total da
  temporada por kicker (`kickerId`, `kicker`, `teams`) e `byTeam` com totais ACUMULADOS por semana (`byWeek[]`,
  `throughWeek`). Cada linha tem `attempts`, `made`, `expected`, `fgoe` = made − expected, `fgoeLow90`/`fgoeHigh90`
  (intervalo de 90% pela soma de Bernoullis, chutes independentes) e `signal`: `few_kicks` abaixo de
  `minSignalAttempts` (10), senão `above`/`below` quando o intervalo exclui zero, senão `inconclusive`. A página de um
  jogo da semana W usa só a última entrada com `throughWeek < W`.
- 4ª descida (valores em pontos esperados do próximo placar da metade, do ponto de vista do ataque; `go`, `fg`,
  `punt` são `null` quando a opção não se calcula). A prospectiva é da conversão: tentativas depois do corte, champion
  contra a tabela por jardas (`references.ydstogo_table`, `vsTable`). `reality` (temporadas de teste, walk-forward,
  sem fim de jogo): `rows[]` por opção escolhida (`action` = `go`, `fg`, `punt` ou `all`) com `n`, `predicted`,
  `realized` (`next_score_points`), `bias` = realizado − previsto e `lo`/`hi` (95%, bootstrap de jogos);
  `goByPredicted[]` em quintis do valor previsto de tentar. `trend[]` por temporada: `agree` (escolha = recomendação),
  `goClear` (tentar recomendado com margem >= `map.closeMargin`), `wentForIt` (fração desses em que o time tentou) e
  `leftPerPlay`. `map`: estado padrão em texto e `cells[]` (`yardsToGoal`, `toGo`, `recommended`, `margin`, `go`,
  `fg`, `punt`, `pConvert`); margem abaixo de `closeMargin` (0,5) é chamada apertada. `teams` (temporada de
  `dataThrough`, sem fim de jogo): `fourthDowns`, `wentForIt`, `clearMisses` (escolha diferente da recomendação com
  pelo menos 0,5 ponto de diferença), `pointsLeft` (soma de melhor − escolhida) e `perGame`. `calls.rows[]`: as
  maiores diferenças da temporada (`gameId`, `week`, `team`, `opponent`, `quarter`, `toGo`, `yardsToGoal`, `chosen`,
  `recommended`, valores, `pConvert`, `pointsLeft`). `sensitivity`: fração das recomendações que muda com a variante
  que desconta o drive seguinte (H-D18).
- WP dentro do jogo (`wp_ingame.json`; a unidade é a jogada, as probabilidades são de quem tem a bola, salvo `example`, que
  é do mandante). Aditivo ao `schemaVersion: 1`. `backtest.comparisons`: `model` (o champion), `games` e `rows[]` com
  `reference`, `label`, `role` (`baseline` ou `reference`) e `logLoss`/`brier`, intervalos pareados por jogo (modelo −
  referência; negativo = modelo melhor) das previsões walk-forward. `nflverse_wp` não usa a linha de aposta e
  `nflverse_vegas_wp` usa; o modelo nunca usa o mercado. `backtest.bySeason[]` e `calibration` usam as chaves `model`,
  `formulaPrior`, `nflverse`, `vegas`. `bands.rows[]` (faixas de tempo restante): `band`, `label`, `n`, `logLoss` e `ece` por série
  e `vs` (modelo − `formulaPrior`, `nflverse`, `vegas`, `marketPrior`, como intervalos). `calibrationByBand`: decis das faixas
  do 4º quarto e `alerts[]` (decis com |observado − previsto| > 0,03 e n >= 1.000). `example`: um jogo real da última
  semana coberta pelo backtest ou pela prospectiva (jogos entre o build do backtest e o corte ficam de fora), o de maior oscilação, com `points[]` (`clock`, `model`, `nflverse`, `vegas`, `homeLead`), tudo fora da
  amostra. A prospectiva traz `vsNflverse`, `vsVegas` e `vsFormulaPrior`, e `references.{nflverse,vegas,formulaPrior}` medidos
  nas mesmas jogadas; corte `2026-12-25T00:00:00Z` (H-D19, antes da semana 16). Com `n = 0` os valores são `null`.
- `fourth_games/<ano>.json` (sem `key`, `champion` nem `prospective`; só os campos comuns mais): `season` e `throughWeek`
  (`season` é o ano do arquivo; para a temporada corrente, iguais a `fourth.json.teams`) e `games`, mapa de `gameId` do nflverse (o mesmo id das páginas `/game/:id`) para a
  lista das 4ªs descidas na ordem do jogo (`play_id`). Cada jogada: `quarter` (5 = prorrogação), `clock` (segundos
  restantes no JOGO; o relógio do quarto é `clock − (4 − quarter) × 900` até o 4º quarto e `clock` na prorrogação),
  `team` (ataque), `toGo`, `yardsToGoal`, `chosen`, `recommended` (`go`, `fg` ou `punt`), `go`, `fg`, `punt`
  (`null` quando a opção não se calcula), `pConvert`, `pointsLeft` (melhor − escolhida, >= 0; `null` quando a escolha
  não é uma opção calculada), `close` (margem < `closeMargin`), `late` (4º quarto com menos de 10 minutos ou
  prorrogação: valores mostrados, mas o ponto esperado ignora o placar) e `converted` (só tentativas; `null` em chute
  ou punt). Jogos futuros ou de outras temporadas não aparecem.

## Regras

- A diferença modelo − mercado nunca é rotulada como edge, vantagem ou valor fora do `marketNotice` (testado no
  exporter e no web-ui).
- Proibido: caminhos locais, IDs de execução do MLflow, prompts, credenciais e qualquer dado fora do nflverse.
- Times seguem as siglas atuais do nflverse (`LA` para os Rams).

## Publicar

A rotina semanal é o comando `refresh` (acquire, build, checagens de integridade, avaliação prospectiva e publish,
com fail-fast). Passo a passo, conferências e o que fazer se algo falhar: [runbooks/model-hub-weekly.md](runbooks/model-hub-weekly.md).

```bash
research/model_hub/.venv/bin/python research/model_hub/cli.py refresh --out web-ui/public/data/models
```

Para só validar sem tocar em nada: `refresh --check --out web-ui/public/data/models`. Revise o diff dos JSON, rode
`pytest research/model_hub/tests/test_publish.py` e os testes do web-ui, e commite. O merge em `main` publica em
produção pela Vercel.
