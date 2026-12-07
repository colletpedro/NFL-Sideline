# Desenho: chance de vitória dentro do jogo (`hub-wp-ingame`)

Status: **aprovado pelo dono em 07/12/2026** (H-D19, corte antes da semana 16, `2026-12-25T00:00:00Z`). Nada treinado na aprovação. Os números abaixo vêm do build atual do hub (`62a52f12…`,
dados de 2011 até a semana 12 de 2026, consulta em 07/12/2026) e foram medidos só para dimensionar o desenho; nenhum
modelo foi ajustado. As medições estão em scripts descartáveis (`m1.py` a `m5.py` em
`/private/tmp/claude-501/-Users-pedrocollet-Downloads-NFL-Sideline/043d3d47-cd77-4b42-8e90-6a852ca742c8/scratchpad/wp-ingame/`),
que a implementação deve reexecutar sobre o build congelado. Número sem fonte nesse conjunto não está neste documento.

## 1. Pergunta

Em cada jogada de scrimmage de um jogo já encerrado: **dado o estado antes do snap (placar, tempo, posse, campo,
descida e distância, timeouts, mando e a força dos times antes do jogo), qual era a chance de o time com a bola vencer
o jogo, e quão bem calibrada é essa chance?**

É o modelo que faltava para duas coisas: (a) mostrar a **curva de chance de vitória** de cada jogo no site, de forma
descritiva; (b) servir de base, numa v2 futura, para a camada de 4ª descida decidir o fim de jogo, onde o EP não basta
porque ignora o placar (`fourth-down-design.md` §4, "Fora do escopo do v1").

```
                ┌─ hub-wp-pregame (congelado, H-D15) ─ P(mandante vence) antes do jogo ─┐
estado antes    │                                                                      ▼
do snap  ───────┼─ placar, tempo, posse, campo, descida/distância, timeouts, mando ─── hub-wp-ingame (NOVO, treinado)
(plays)         │                                                                      │
                └──────────────────────────────────────────────────────────────────────┘
                                          ▼
                       P(time com a bola vence), por jogada, só de jogos encerrados
```

O modelo **não prevê o vencedor de jogo futuro, não vê nada ao vivo e não é conselho de aposta**.

## 2. O que existe nos dados (medido)

Linha candidata = jogada de scrimmage com `ep_eligible` (posse, linha de campo e descida 1 a 4 conhecidas, fora
kickoff, PAT e conversão de 2 pontos). É a mesma unidade do EP, e está inteira na tabela `plays`: **não precisa ler
colunas brutas do PBP nem mudar `features.py`** (isso mudaria o `build_id` e invalidaria os champions congelados).
Todas as features abaixo já existem em `plays`: `score_differential`, `game_seconds_remaining`,
`half_seconds_remaining`, `qtr`, `down`, `ydstogo`, `yardline_100`, `goal_to_go`, `posteam_timeouts_remaining`,
`defteam_timeouts_remaining`, `posteam_home_field`. Conferido nas jogadas candidatas: nenhum nulo em timeouts nem em
`half_seconds_remaining`; `wp` do nflverse nulo em 1 jogada de 632.971.

| Item | Valor |
|---|---|
| Jogos completos 2011–2026 sem12 (REG + POST) | 4.275 (REG 4.098 contados nas jogadas elegíveis, mais 177 de playoffs: WC 72, DIV 60, CON 30, SB 15) |
| Jogadas elegíveis nesses jogos | 635.542 (de 754.679 jogadas em `plays`); média de 148,7 por jogo (mínimo 116, máximo 203) |
| Composição por tipo (jogos sem empate) | passe 49,2%, corrida 35,0%, `no_play` 6,2%, punt 5,8%, FG 2,6%, ajoelhar 1,0%, spike 0,2% |
| **Empates** | **14 jogos** (2012 a 2026: 1 em 2012, 2013, 2014, 2019, 2020, 2021, 2025, 2026; 2 em 2016, 2018, 2022), 2.571 jogadas |
| **Prorrogação** | 256 jogos foram à prorrogação (14 terminaram empatados, 242 com vencedor); 3.890 jogadas de OT em jogos com vencedor (0,6% das jogadas) |
| **Jogadas pontuadas propostas** (regulação, jogo com vencedor) | **629.081 jogadas em 4.261 jogos**; 549.270 de 2013 em diante |
| Jogadas por jogo (regulação) | média 147,6, desvio 10,1, mínimo 116, máximo 190 |
| Fim de jogo (2018+, regulação, sem empates) | 4º quarto 95.514 jogadas; últimos 10 min 67.325; últimos 5 min 39.934; últimos 2 min 18.464 |
| Taxa de vitória de quem tem a bola | 50,7% (50,6% só em regulação); mandante nominal tem a bola em 50,2% das jogadas |

Por temporada (regulação, jogos com vencedor):

| Temporada | Jogos | Jogadas | OT (jogos / jogadas fora) | Empates (jogos) |
|---|---|---|---|---|
| 2011 | 267 | 39.957 | 15 / 200 | 0 |
| 2012 | 266 | 39.854 | 22 / 400 | 1 |
| 2013 | 266 | 40.153 | 15 / 277 | 1 |
| 2014 | 266 | 39.997 | 11 / 122 | 1 |
| 2015 | 267 | 40.331 | 22 / 348 | 0 |
| 2016 | 265 | 39.633 | 12 / 228 | 2 |
| 2017 | 267 | 39.749 | 14 / 221 | 0 |
| 2018 | 265 | 38.858 | 15 / 290 | 2 |
| 2019 | 266 | 39.492 | 10 / 142 | 1 |
| 2020 | 268 | 39.562 | 9 / 149 | 1 |
| 2021 | 284 | 41.350 | 22 / 366 | 1 |
| 2022 | 282 | 40.946 | 18 / 301 | 2 |
| 2023 | 285 | 41.706 | 14 / 219 | 0 |
| 2024 | 285 | 41.283 | 16 / 200 | 0 |
| 2025 | 284 | 40.371 | 15 / 239 | 1 |
| 2026 (sem12) | 178 | 25.839 | 12 / 188 | 1 |

Pace mudou: 149 a 151 jogadas por jogo em 2011–2017 contra 142 a 149 em 2018+ (2025: 142,2). A temporada entra como
feature só em candidato que a usa explicitamente; não entra na versão base.

### 2.1 Unidade e alvo

- **Unidade**: uma linha por jogada de scrimmage, estado **antes do snap**, na perspectiva de quem tem a bola.
- **Alvo** `won` = 1 se o `posteam` da jogada venceu o jogo (`result` do `games`: `result > 0` para o mandante,
  `result < 0` para o visitante), 0 se perdeu.
- **Empates: os 14 jogos saem do treino e da nota** (0,33% dos jogos), e a contagem é registrada, como no
  `hub-wp-pregame` (empates fora, contados). A alternativa de alvo 0,5 deixaria o log loss com um alvo que o modelo
  nunca prevê e mudaria a leitura de "chance de vencer". Recomendação: fora.
- **Linhas mantidas de propósito**: `no_play` (o estado antes do snap é real e conhecido), ajoelhar e spike (o estado
  é real; são decisões de fim de jogo). Elas entram com o mesmo peso das outras. As contagens acima mostram o tamanho.

### 2.2 Prorrogação

As regras mudaram: morte súbita de 15 min até 2016; 10 min na temporada regular desde 2017 (playoffs seguem com 15 min:
`game_seconds_remaining` máximo em OT é 900 em 2011–2016 e, de 2017 em diante, 900 nos anos com OT de playoff
(2018, 2019, 2021, 2023, 2025; em 2025 o máximo é 896) e 600 nos outros); playoffs de 2022 com
as duas posses garantidas; temporada regular de 2024 em diante com as duas posses. Por regime (todas as jogadas de OT,
inclusive as dos 14 empates; classificação aproximada por temporada e tipo de jogo, 4.349 jogadas em 256 jogos):
2011–2016, 1.769 jogadas em 102 jogos; 2017–2021, 1.326 em 75; 2022–2023 temporada regular, 547 em 33; playoff de
2022–2023 com as duas posses, 29 em 1; 2024+, 678 em 45. Um jogo (BAL–DEN 2012,
`2012_19_BAL_DEN`) chegou ao 6º período.

**Proposta**: a prorrogação fica **fora do treino e da nota** e o modelo **não publica nada em OT** ("fora do escopo
do v1"). Motivos: 0,6% das jogadas; cada regime tem poucos jogos (de 1 a 102) e a mudança de regra de 2024 não tem
dados suficientes para virar feature; o relógio de OT não é comparável (10 ou 15 min). As jogadas de **regulação** de
jogos que depois foram à prorrogação **ficam** (36.236 jogadas), com alvo igual ao vencedor final. A alternativa
(`ot_rule` como feature) fica descartada na v1 e anotada como pendência para quando 2024+ tiver ≥ 100 jogos de OT.

### 2.3 Correlação dentro do jogo

Jogadas do mesmo jogo não são independentes: o alvo é o mesmo para as ~148 linhas de um jogo e o estado muda devagar.
Medição com a coluna `wp` do nflverse como "modelo" (só para dimensionar, 2018+, regulação, 2.397 jogos): o erro-padrão
do log loss pooled é **0,00713** por bootstrap de jogos contra 0,00081 se as jogadas fossem independentes, um **efeito
de desenho de ~78**: as 349.407 jogadas valem cerca de 4.500 independentes. Consequências, fixadas aqui:

- **Todo intervalo e todo teste usam bootstrap por jogo** (reamostrar jogos inteiros, 2.000 réplicas, semente 0;
  comparações entre modelos são **pareadas**: o mesmo conjunto reamostrado para os dois).
- **Pesos**: o treino e a nota usam **uma jogada, peso 1**. Cada jogo ter peso igual mudaria pouco: jogadas por jogo têm
  coeficiente de variação de 6,8% (147,6 ± 10,1), e com o `wp` do nflverse o log loss por jogo (média das médias) é
  0,4812 contra 0,4837 pooled em 2018+ regulação. As duas versões são reportadas; a decisão usa a pooled por jogada.
- Por temporada, o erro-padrão do log loss pooled é da ordem de 0,021 (0,00713 × √(2.397/275)); então diferenças de
  poucos milésimos entre candidatos só aparecem com comparação pareada, não com o erro isolado.

### 2.4 Referência fora da regra: `wp` do nflverse

A coluna `wp` existe em `plays` com cobertura de 632.970 das 632.971 jogadas de jogos com vencedor (nulo em 1 jogada de
2013); é a chance do time com a bola. Medida em 2018+ (regulação, 349.407 jogadas, 2.397 jogos): **log loss pooled
0,4837, Brier 0,1634**; por faixa de tempo restante, log loss de 0,2451 (últimos 2 min), 0,2649 (2–5 min), 0,3206 (5–10
min), 0,3608 (10–15 min), 0,4468 (15–30 min), 0,5566 (30–45 min) e 0,6555 (>45 min). Calibração no 4º quarto em decis:
as diferenças |previsto − realizado| ficam entre 0,001 e 0,016.

**Isto é referência, não competidor**: o nflverse ajustou o próprio modelo sobre dados históricos que, até onde se sabe,
incluem as temporadas do nosso teste (não verificado nesta sessão: o intervalo de treino não está nos dados); é
**dentro da amostra do nflverse**, logo otimista; além disso a `wp` do nflverse **não usa a linha de aposta**, de modo que o ganho sobre ela vem do prior pré-jogo. Emenda H-D19a: a referência honesta para o prior é a coluna `vegas_wp` do nflverse (`nflverse_vegas_wp`, mesma jogada, mesmo ponto de vista do `posteam`). Entra como coluna de comparação, fora da regra de seleção, como o
mercado em H-D12.

## 3. Modelo treinado: chance de vitória dentro do jogo (`hub-wp-ingame`)

### 3.1 Linhas e alvo

- **Linhas pontuadas**: as do §2 (regulação, jogos com vencedor, REG + POST), de 2013 em diante. 2011 e 2012 ficam fora
  porque ainda não há prior pré-jogo fora da amostra (§3.2): 2013–2017 dão 199.863 jogadas de treino inicial.
- **Todas as linhas são pontuadas** (sem `score_column`): não há linha só de treino.
- **Splits**: walk-forward por temporada, teste 2018..2026 (2026 até o corte), treino 2013..temporada−1. Mesmo
  esquema do FG e da 4ª descida. São 9 splits e 349.407 jogadas de teste (2018–2026), das quais 25.839 de 2026 até a
  semana 12.

### 3.2 Features (todas conhecidas antes do snap) e o prior pré-jogo

Perspectiva do time com a bola (`pos`). τ = `game_seconds_remaining` / 3600 (0 a 1 em regulação), `s` =
`score_differential` (já na perspectiva de `pos`, antes da jogada).

| Grupo | Features |
|---|---|
| Placar e tempo | `s`, τ, `half_seconds_remaining`, `qtr`; derivada `z = s / √(τ + 0,01)` |
| Posse e campo | `yardline_100`, `down`, `ydstogo` (log), `goal_to_go` |
| Timeouts | `posteam_timeouts_remaining`, `defteam_timeouts_remaining` |
| Mando | `posteam_home_field` (0 em campo neutro) |
| Força pré-jogo | `prior_logit` = logit da chance pré-jogo de `pos` vencer (abaixo) |

**Prior pré-jogo**: a probabilidade de o mandante vencer vem da especificação do champion `hub-wp-pregame` v6
(`logit_combo`: `elo_diff`, `home_field`, `rest_diff`, `div_game` e as três diferenças `asof` ewm4; logística sem
intercepto, C = 1,0; nenhum parâmetro novo é escolhido). Para `pos` visitante, `prior_logit` = −logit(p_mandante).

**Como obter sem vazamento para jogos de teste (decisão central)**: usar o champion final congelado em todas as
temporadas vazaria, porque ele foi ajustado com os resultados dos próprios jogos de teste (inclusive 2018–2026). Em
vez disso, o prior de **cada jogo** vem de um refit semanal expansivo, exatamente o protocolo do backtest do
`hub-wp-pregame` (H-D13): para um jogo da semana *w* da temporada *s*, a logística é reajustada só com jogos de kickoff
anterior à semana *w*, e o Elo é o online (já é causal, `elo_online`). Isso vale **também para as linhas de treino do
modelo dentro do jogo**, para que treino e teste vejam um prior com o mesmo grau de ruído (um prior ajustado dentro da
amostra no treino e fora dela no teste faria o modelo confiar demais nele). Janelas: o prior existe a partir de 2013
(ajuste com 2011–2012, 534 jogos) e é por isso que o treino começa em 2013.

- Para 2018+ isso reproduz o `oos_pred.json` do backtest do `hub-wp-pregame`; a implementação **recalcula tudo com uma
  função só**, para não misturar fontes, e um teste confere que a saída de 2018+ bate com o artefato do backtest.
- Testes de vazamento obrigatórios: mudar o resultado do jogo X não muda o prior de nenhum jogo com kickoff ≤ X, e o
  prior de uma linha de teste nunca usa jogo de kickoff ≥ ao dele.
- **Depois do corte** (jogos prospectivos), o prior é o **champion congelado** `hub-wp-pregame` v6 (`params_sha256`
  `730aa9d2…`, `freeze.json`). Diferença conhecida: o champion é ajustado até a semana 12, o treino usou refits
  semanais; para jogos que ainda não aconteceram os dois são fora da amostra, e a diferença de coeficientes entre
  refits vizinhos é pequena (a ser medida e escrita no cartão).
- Cobertura do prior: as três colunas `ewm4` que o pré-jogo usa (`ewm4_off_epa`, `ewm4_def_epa`, `ewm4_point_diff`) são
  nulas só nos 16 jogos da semana 1 de 2011 (32 linhas de `team_asof`), fora da janela de 2013+; as colunas `season_*`
  têm nulos na estreia de cada temporada, mas o prior não as usa. A implementação **conta e documenta** as linhas sem
  prior em vez de preencher; se faltar alguma, a linha sai do treino e da nota (nunca é imputada).

**Mercado**: **não entra como feature** (H-D12: o mercado é referência; como feature, o modelo viraria cópia dele).
Cobertura medida: `spread_line` existe em **100% dos 4.275 jogos completos** e `home_moneyline` em 4.274 (falta em
`2017_04_CHI_GB`), mas **não** existe para jogos futuros: em 2026 o spread cobre as semanas 1 a 12 (completas), 14/14
da semana 13, 11/15 da semana 14 e 0 nas semanas 15 a 18. Como feature obrigatória, o modelo não conseguiria rodar
sobre jogo que ainda vai acontecer. Fica como **referência fora da regra** (`market_prior`: a fórmula do §3.3 com o
prior trocado pela probabilidade justa do moneyline de fechamento, nos 4.274 jogos com par válido), nunca rotulada de
edge.

### 3.3 Baselines e candidatos (hiperparâmetros fixados aqui, antes de qualquer ajuste)

**Baselines obrigatórios** (nenhum ajusta nada, exceto `prior_only`, que só repete o prior):

| Nome | O que é |
|---|---|
| `prior_only` | a chance pré-jogo de `pos` vencer, sem tempo nem placar (o "só pré-jogo") |
| `formula` | `Φ(s / (σ·√τ_ef))` com `σ` = 13,5 (o mesmo `SIGMA` do `elo_direct`, fixo) e `τ_ef = max(τ, 1/3600)`; **sem treino e sem prior** |
| `formula_prior` | `Φ((s + m·τ) / (σ·√τ_ef))`, `m = σ·Φ⁻¹(prior de pos)`; **sem treino**, com o prior |

Para dimensionar (não para escolher): `formula` sem prior dá log loss pooled **0,525** em 2018+ regulação (σ fixo, sem
nenhum ajuste), contra 0,4837 do nflverse. A distância entre a fórmula e a referência (≈0,041) é o espaço que os
candidatos têm para ocupar. `formula_prior` só poderá ser medida depois da construção do prior.

**Candidatos**:

| Nome | O que é |
|---|---|
| `logit_score_time` | logística (C = 1,0, sem early stopping) com `z`, `s`, `prior_logit·√τ` e `posteam_home_field`; só estado de placar e tempo |
| `logit_state` | `logit_score_time` + `yardline_100`, `log(ydstogo)`, `goal_to_go`, `down` (indicadores), `posteam_timeouts_remaining` e `defteam_timeouts_remaining`; cada termo de estado aparece em dobro: ele mesmo e ele × `(1 − τ)`, para a posse pesar mais no fim; mesmo C |
| `gbm_state_mono` | `HistGradientBoostingClassifier`, features `s`, `z`, τ, `half_seconds_remaining`, `yardline_100`, `down`, `ydstogo`, `goal_to_go`, timeouts dos dois lados, `posteam_home_field`, `prior_logit`; `max_iter` 300, `learning_rate` 0,05, `max_leaf_nodes` 15, `min_samples_leaf` 200, `l2_regularization` 1,0, sem early stopping, semente 0; **restrição monotônica +1 em `s`, `z` e `prior_logit`** |
| `gbm_state_free` | o mesmo, sem restrição monotônica (para medir o que a restrição custa) |

`min_samples_leaf` 200 (e não 100, como na conversão de 4ª) porque as linhas de um jogo são muito correlacionadas.
O GBM é exportado para JSON do mesmo modo que `model_code/fourth_pyfunc.py` (nós, limiares, folhas, binning), o pyfunc
os avalia em numpy e um teste exige diferença ≤ 1e-9 contra o sklearn, em dados reais e sintéticos, **com e sem a
restrição monotônica** (a restrição só muda o treino, mas o teste confere). Sem pickle.

**Regra de seleção, fixada agora**: menor **log loss pooled por jogada**, nas jogadas de teste 2018..2026, entre os 4
candidatos; o vencedor precisa bater o **melhor baseline** (o menor dos três). **Desempate fixado**: se o melhor GBM
superar o melhor logístico por menos de 0,001 de log loss pooled **e** o intervalo pareado por bootstrap de jogos da
diferença incluir zero, o champion é o logístico (fórmula exata e auditável). **Porta de monotonicidade** (§5.2): o
candidato só pode ser champion se passar; senão vale o seguinte na ordem da regra. Brier, ECE, AUC, log loss médio por
jogo e todas as faixas de tempo são reportados, mas não decidem.

Sobre a métrica principal: log loss pooled por jogada pesa mais os jogos longos e responde "quão bom é o modelo numa
jogada qualquer"; a média por jogo responde "num jogo qualquer". As duas diferem em 0,0025 no `wp` do nflverse (0,5%),
então a escolha entre elas não muda o ranking esperado; recomendo pooled por jogada por ser a unidade da pergunta (§1).

## 4. Camada de saída

Nada de camada nova na v1: o produto é o modelo e a **curva por jogo**. Para cada jogo encerrado, a saída é
`p_pos` por jogada, convertida em `p_home` (= `p_pos` se `pos` é o mandante, `1 − p_pos` caso contrário) para desenhar
uma linha única de "chance do mandante" ao longo do jogo. Duas regras de apresentação:

- A curva termina no resultado real (1 ou 0); o modelo não "acerta" nem "erra" o jogo, só descreve.
- Jogada fora do escopo (prorrogação, linha sem prior) aparece como lacuna, nunca como interpolação.

### 4.1 Uso futuro pela 4ª descida (v2, **não implementar agora**)

Hoje a camada de decisão compara `V_go`, `V_fg` e `V_punt` em pontos esperados do próximo placar da metade e marca
como "fim de jogo: EP não basta" as 4ªs descidas no 4º quarto com menos de 10 min e em OT. Pelas contagens, isso é
**12.823 de 61.649 decisões (20,8%)**: 5.630 punts, 3.368 passes, 2.877 FGs e 948 corridas; 6.471 delas com placar
dentro de 8 pontos. Uma v2 poderia, nessas jogadas, trocar o EP pela WP:

```
V_go   = p · WP_pos(1ª e 10 em y − d − g, placar s, tempo t − Δ_conv) + (1 − p) · (1 − WP_adv(1ª e 10 em 100 − y, placar s, t − Δ_fail))
V_fg   = q · (1 − WP_adv(saída após kickoff, placar s + 3, t − Δ_fg)) + (1 − q) · (1 − WP_adv(bola no local do chute, placar s, t − Δ_fg))
V_punt = 1 − E[WP_adv(1ª e 10 onde o adversário começa, placar s, t − Δ_punt)]
```

(WP sempre na perspectiva de quem tem a bola no estado seguinte; `p` e `q` continuam sendo `hub-fourth` e `hub-fg`.) O
que isso exige e que **não** existe hoje: (1) uma tabela empírica de **tempo gasto por transição** (`Δ`), porque no fim
de jogo o relógio decide e a constante de 6 s da v1 não vale; (2) WP de estados "após kickoff" e de bola entregue,
cobertos pelos estados de scrimmage do modelo (1ª e 10 em posições típicas); (3) o `hub-fourth` já usa placar e tempo
como feature, então `p` serve; (4) uma checagem contra a realidade com o desfecho `won` (o equivalente do §5.3 da 4ª
descida), por opção escolhida; (5) a calibração por faixa de tempo do §5.1, que vira pré-requisito: um WP descalibrado
nos últimos 5 minutos produz recomendações erradas. A v2 só entra com desenho próprio e aprovação separada.

## 5. Validação

1. **Backtest walk-forward** (§3) com métricas por temporada e por faixa de tempo restante. Faixas fixadas (segundos de
   jogo restantes): >2700 (1º quarto), 1800–2700, 900–1800, 600–900, 300–600, 120–300, ≤120. Para cada faixa, a nota
   (log loss, Brier, ECE de 10 faixas) e a **calibração em decis** de probabilidade prevista. O **4º quarto** (≤ 900 s)
   tem tabela própria. Como alerta (não decide): se, em qualquer faixa do 4º quarto, a diferença entre média prevista e
   taxa realizada passar de 0,03 em decis com ≥ 1.000 jogadas, o cartão registra o alerta em destaque.
   *Emenda de 2026-12-07 (revisão adversarial, H-D19a)*: o piso era de 2.000 jogadas por decil. Como cada decil da faixa ≤ 120 s
   tem ~1.846 jogadas, o alerta nunca poderia disparar ali, justamente onde a calibração é mais frágil (decil 7: previsto 0,645,
   observado 0,792). O piso passa a 1.000, mantido o limiar de 0,03. É diagnóstico: não entra na regra de seleção, e o selecionado
   (`logit_state`) e os candidatos não mudam.
2. **Monotonicidade (porta do champion)**: em uma grade fixa (1ª e 10 na linha de 25 própria, timeouts 3×3, mandante
   com prior 0,5, `s` de −24 a +24 em passos de 1, τ em {3000, 2400, 1800, 1200, 900, 600, 300, 120} segundos), a chance
   de vitória de quem tem a bola **não pode cair** quando `s` sobe: passa se não houver nenhum par vizinho com queda
   maior que 0,005 (0,5 pp). Idem para o prior: sobe o prior, sobe a chance (mesma tolerância). Reportado e não
   decisório: monotonicidade em `yardline_100` (mais perto do end zone adversário, mais chance, em 1ª e 10) e a forma
   "mais tempo com a mesma vantagem reduz a chance de virada" (WP de quem lidera não pode subir quando τ sobe,
   exceto em torno do fim de quarto). O teste do código usa a mesma grade em estados escritos à mão.
3. **Componentes à mão**: testes com estados escritos à mão (por exemplo, `s` = +14 com 2 min: chance > 0,97; `s` = −21
   no início do 4º quarto: < 0,05; `s` = 0 e prior 0,5 no 1º snap: ≈ 0,5) e conferência do pyfunc contra sklearn.
4. **Comparação com as referências**: nflverse `wp` (sem linha de aposta), nflverse `vegas_wp` (com linha de aposta; emenda H-D19a) e `market_prior` (fora da regra),
   pareadas por jogo, por faixa de tempo. Descritivo.
5. **Prospectiva**: depois do corte, log loss pooled, Brier e calibração do champion congelado **e** dos três baselines
   nas jogadas de jogos com kickoff ≥ corte, com bootstrap por jogo.

O que não dá para validar: a chance "verdadeira" de um estado. Só dá para conferir calibração (a taxa de vitória
confere com a probabilidade dita) e poder de discriminação. Isso fica escrito nas limitações, junto com o fato de o
modelo não ver lesões nem quarterback em campo, nem decisões táticas.

## 6. Mudança no harness

**Nenhuma mudança obrigatória é prevista.** O harness já oferece `extra_metrics` e `extra_artifacts` (os mesmos usados
pelo WP pré-jogo), e as métricas por jogo (log loss médio por jogo, bootstrap pareado por jogo, faixas de tempo) vêm
daí e de um módulo novo (`models/wp_ingame.py`), sem tocar `backtest.py`. Se a implementação encontrar necessidade de
mexer no harness (por exemplo, bootstrap por grupo), a mudança será **aditiva e sem alterar o dicionário `Task.to_dict`
dos outros modelos** (teste explícito, como no `score_column`). Lembrete (desenho da 4ª, §6): toda edição no harness muda
o hash de código dos backtests e reexecutaria os de outros modelos; os champions congelados não são afetados.
`features.py` **não muda** (mudaria o `build_id`).

## 7. Corte prospectivo (proposta: H-D19)

Hoje é 07/12/2026. O build tem dados até a semana 12; a semana 13 de 2026 tem 14 jogos, com kickoffs de
`2026-12-04T01:15Z` a `2026-12-08T01:15Z`, e nenhum está completo nos dados. Primeiros kickoffs (UTC) da tabela `games`:

| Semana | Primeiro kickoff | Último | Jogos | Spread (jogos com linha) |
|---|---|---|---|---|
| 13 | 2026-12-04T01:15Z | 2026-12-08T01:15Z | 14 | 14 |
| 14 | 2026-12-11T01:15Z | 2026-12-15T01:15Z | 15 | 11 |
| 15 | 2026-12-18T01:15Z | 2026-12-22T01:15Z | 16 | 0 |
| 16 | 2026-12-25T01:15Z | 2026-12-29T01:15Z | 16 | 0 |
| 17 | 2027-01-01T01:15Z | 2027-01-05T01:15Z | 16 | 0 |
| 18 | 2027-01-10T18:00Z (horário provisório de todos os jogos) | | 16 | 0 |

Os playoffs não estão na tabela `games` (só REG, 272 jogos, `max week` 18); pelo padrão de 2020 em diante (13 jogos
de playoffs por temporada), são esperados 13 jogos (6 wild card, 4 divisionais, 2 de conferência, 1 Super Bowl).

**Proposta principal: `2026-12-25T00:00:00Z`**, antes do 1º kickoff da semana 16 (`2026-12-25T01:15:00Z`). Motivo:
construir esse modelo dá mais trabalho do que o de 4ª descida (prior fora da amostra com refit semanal, 4 candidatos
com GBM exportado, porta de monotonicidade, 9 splits de GBM em até ~550 mil linhas), e ele **depende** do prior
congelado do `hub-wp-pregame`. O corte na semana 16 deixa **18 dias** (de hoje até o corte) para construir, testar,
reexecutar o backtest e congelar, com os dados das semanas 13–15 podendo entrar no treino se forem adquiridos antes do
congelamento (nada com kickoff ≥ corte, regra de H-D15). Avaliação prospectiva: semanas 16–18 e playoffs, **cerca de 61
jogos** (16 + 16 + 16 + 13) e ~9 mil jogadas pontuadas (61 × 147,6); com o efeito de desenho de ~78, o erro-padrão do
log loss pooled nessa amostra é da ordem de 0,045 (0,00713 × √(2.397/61)), então a prospectiva **só consegue detectar
descalibração grosseira**, não ordenar candidatos próximos; a checagem continua em 2027.

**Alternativa A (mais folga)**: `2027-01-01T00:00:00Z`, antes da semana 17 (`2027-01-01T01:15:00Z`): 25 dias para
construir, **~45 jogos** na prospectiva.
**Alternativa B (mais jogos)**: `2026-12-18T00:00:00Z` (o mesmo corte da 4ª descida, antes da semana 15): ~77 jogos, mas
11 dias para tudo, com o risco de congelar sem a porta de monotonicidade conferida. Não recomendo.

Corte próprio em `prospective.MODEL_CUTOFFS` (`"wp_ingame": ...`), gravado como `cutoff_utc` no `freeze.json`, como em
H-D16 e H-D17. O congelamento é recusado se já houver jogo completo com kickoff ≥ corte nos dados, e o freeze registra
também a versão e o `params_sha256` do `hub-wp-pregame` usado como prior.

## 8. Publicação (depois do congelamento)

`/models/wp_ingame`, **só descritiva**, nunca ao vivo e nunca chamando a probabilidade de aposta, edge ou valor:

1. **Curva de chance de vitória** de jogos recentes já encerrados (semana mais recente e seleção de jogos marcantes),
   com o resultado real no fim da linha; opcionalmente a curva do `wp` do nflverse sobreposta, rotulada como "referência
   do nflverse, ajustada dentro da amostra deles".
2. **Calibração**: tabela e gráfico por faixa de tempo restante (com destaque ao 4º quarto), e a tabela do backtest por
   temporada contra os baselines (`prior_only`, `formula`, `formula_prior`).
3. **Comparação com o nflverse** por faixa de tempo, pareada por jogo (log loss e Brier), com o aviso da amostra deles.
4. **Painel prospectivo** (jogos com kickoff ≥ corte), com o aviso de amostra pequena.
5. Limitações visíveis: sem lesões nem quarterback em campo, sem decisões, prorrogação fora, empates fora.

Na página do jogo, a curva só aparece depois de o jogo acabar. Todo o JSON publicado segue o contrato do hub
(`docs/model-hub-contract.md`), sem o `context_json`, sem prompts e sem hash de dados.

## 9. Etapas

1. **Dados**: tabela de jogadas pontuadas a partir de `plays` e `games` (sem ler PBP bruto), função única do prior fora
   da amostra (refit semanal expansivo, 2013+), testes de vazamento e contagens (jogos sem prior, empates, OT).
2. **Modelos**: baselines (`prior_only`, `formula`, `formula_prior`), candidatos, exportador GBM para JSON com teste de
   equivalência (com e sem restrição monotônica), referências (`nflverse_wp`, `market_prior`).
3. **Backtest real** (walk-forward por temporada, 2018..2026), métricas por jogo e por faixa de tempo, bootstrap
   pareado, porta de monotonicidade, cartão.
4. **Registro e congelamento** antes de `2026-12-25T00:00:00Z`, com `freeze.json` e `MODEL_CUTOFFS`.
5. **Publicação** no site (`publish.py`, contrato, página), depois do congelamento.
6. (Futuro, fora deste plano) desenho da v2 da 4ª descida com WP.

## 10. Riscos

- **Prior fora da amostra é código novo e sensível**: se o refit semanal vazar, o modelo parece melhor do que é.
  Mitigação: os testes de vazamento do §3.2 e a conferência contra o `oos_pred.json` do backtest do pré-jogo em 2018+.
- **Seleção da especificação do prior**: `logit_combo` foi escolhido no backtest de 2018+, que coincide com os anos de
  teste do modelo dentro do jogo. Não vaza resultado de jogo para a feature de jogo, mas é uma escolha feita olhando
  esses anos. Efeito esperado pequeno (5 candidatos de pré-jogo, ganhos de ordem de milésimo); registrado no cartão.
- **Descompasso do prior no corte**: o champion congelado (ajuste até a semana 12) difere dos refits semanais do treino.
  Mitigação: medir a diferença de probabilidade entre os dois nos jogos de 2026 e escrevê-la no cartão.
- **Efeito de desenho ~78**: intervalos ingênuos por jogada seriam enganosos; toda comparação é por bootstrap de jogos.
- **Amostra prospectiva pequena** (~61 jogos): só detecta descalibração grosseira.
- **Fim de jogo é onde o modelo mais importa e onde os erros mais custam**: o fim de jogo depende de relógio e de
  decisões (ajoelhar, spike, timeouts) que o modelo vê só pelos números do estado. A calibração por faixa de tempo é
  parte do cartão e do site.
- **Mudanças de regra e de estilo** (kickoff em 2024/2025, pace de 149 para 142 jogadas por jogo, prorrogação com duas
  posses em 2024): o modelo é treinado com os anos antigos e testado em anos novos; a calibração por temporada mostra
  deriva.
- **Comparação com o nflverse**: a `wp` dele não usa a linha de aposta e o ganho sobre ela vem do prior pré-jogo, concentrado no
  início do jogo; contra a `vegas_wp` o modelo perde em todas as temporadas e faixas de tempo. O site precisa dizer isso, para
  não vender como "o modelo bate o nflverse" nem como "fica atrás".
- **GBM em JSON é código de serialização**: o teste de equivalência (com e sem restrição monotônica) é obrigatório antes
  de qualquer backtest.
- **Mercado só como referência**: se alguém propuser spread como feature, o modelo não roda em jogo cujo spread ainda não
  saiu (0 nas semanas 15 a 18 hoje) e perde a independência do mercado (H-D12).
- **Linguagem pública**: nenhuma superfície rotula diferença modelo − mercado ou modelo − nflverse como edge, vantagem
  ou valor; a chance de vitória é descritiva, de jogos encerrados.
