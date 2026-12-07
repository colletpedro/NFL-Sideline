# Desenho: decisão de 4ª descida (`hub-fourth`)

Status: **aprovado pelo dono em 06/12/2026** (corte H-D17 antes da semana 15). **Implementado e congelado em 07/12/2026** (`hub-fourth` v1, `gbm_ctx_3rd`; tabelas em `research/model_hub/prospective/fourth_tables.json`). Os números abaixo vêm do build atual do hub (`62a52f12…`,
dados de 2011 até a semana 12 de 2026) e foram medidos só para dimensionar o desenho; nenhum modelo foi ajustado.

## 1. Pergunta

Em cada 4ª descida: **tentar a conversão, chutar o field goal ou fazer o punt? Quantos pontos esperados cada opção
vale, e quantos o time deixou na mesa com a escolha que fez?**

É o primeiro produto do hub que **combina modelos**: o EP (`hub-ep`) dá o valor de cada situação de campo, o FG
(`hub-fg`) dá a chance do chute, e um modelo novo, treinado aqui, dá a chance de converter a 4ª descida. A camada de
decisão não aprende nada: só junta os três com regras do jogo escritas à mão.

```
                ┌─ hub-fourth-conv (NOVO, treinado) ─ P(converter | situação)
situação  ──────┼─ hub-fg (congelado H-D16) ───────── P(acertar o FG | distância, clima)
de 4ª descida   ├─ tabelas congeladas ─────────────── punt líquido e jardas além do marcador
                └─ hub-ep (congelado H-D15) ───────── valor (EP) de cada estado seguinte
                                  │
                                  ▼
             V_tentar, V_chutar, V_punt → recomendação e "pontos deixados na mesa"
```

## 2. O que existe nos dados (medido)

| Item | Valor |
|---|---|
| 4ªs descidas 2011–2026 sem12 | 65.529 (punt 36.674, FG 15.279, passe 6.313, corrida 3.633, `no_play` 3.581, ajoelhar 49) |
| Tentativas de conversão (passe ou corrida, sem ajoelhar ou spike) | 9.946, convertidas 51,8%; de 447 (2011) a 931 (2025) por temporada |
| Conversão por jardas para o 1º down | 1: 66%, 2: 58%, 3: 50%, 4: 48%, 5: 45%, 7: 42%, 10: 30%, 11+: 20% |
| 3ªs descidas (passe ou corrida) | 110.556, convertidas 39,6% |
| Ganho além do marcador quando converte | média 6,2 jardas, mediana 3; 16,9% terminam em TD |
| Ganho quando falha | média −0,5 jarda |
| Punt líquido por zona (jardas até o end zone) | 30–39: 26,8; 40–49: 32,8; 50–59: 39,3; 60+: ~43 (desvio 7 a 11); touchback 21% na zona 30–39, ~0 de 70 para trás |
| Punt bloqueado | 0,55% |

`fourth_down_converted` não existe na tabela `plays` do feature store. Como o FG, o modelo lê colunas brutas do PBP
dos arquivos da aquisição do build (sha256 conferido), **sem mudar `features.py`** (mudaria o `build_id` e
invalidaria os champions congelados). Em 42 das 9.946 tentativas, `fourth_down_converted` diverge de `first_down` ou
`touchdown` (provavelmente penalidades); a implementação conta e documenta esses casos, sem consertar o rótulo.

## 3. Modelo treinado: conversão de 4ª descida (`hub-fourth-conv`)

- **Linhas pontuadas**: 4ª descida, `play_type` passe ou corrida, sem ajoelhar ou spike, REG+POST, 2011+.
  `no_play` (penalidade que anula a jogada) fica fora. **Alvo** `fourth_down_converted` (0/1).
- **Linhas só de treino**: 3ªs descidas (passe ou corrida), com `is_fourth` = 0. São 11 vezes mais dados sobre "a
  jogada ganha X jardas?". Elas nunca entram na nota: o backtest só avalia 4ªs descidas (ver §6, mudança no harness).
- **Features**, todas conhecidas antes do snap: `ydstogo` (log e degraus em 1, 2, 3, 5, 10), `yardline_100`,
  `goal_to_go`, `is_fourth`, `half_seconds_remaining`, `score_differential`, `posteam_timeouts_remaining`, domo,
  temporada (tendência), mando de campo, e a **força dos times antes do jogo**: `team_asof` ewm4 de `off_epa`/
  `off_success` do ataque e `def_epa`/`def_success` da defesa (já no feature store, sem vazamento: só jogos com
  kickoff anterior).
- **Splits**: walk-forward por temporada, teste 2018..2026 (2026 até o corte), treino 2011..temporada−1. Mesmo
  esquema do FG.
- **Candidatos** (hiperparâmetros fixados aqui, antes de qualquer ajuste):

| Nome | O que é |
|---|---|
| `logit_dist` | logística só com `ydstogo` (log + degraus), só 4ªs |
| `logit_ctx` | + campo, gol, placar e tempo, mando, domo, temporada e força dos times, só 4ªs |
| `logit_ctx_3rd` | `logit_ctx` treinado com 3ªs e 4ªs, com `is_fourth` e `is_fourth` × `log(ydstogo)` |
| `gbm_ctx_3rd` | `HistGradientBoostingClassifier` (max_iter 300, learning_rate 0,05, max_leaf_nodes 15, min_samples_leaf 100, l2 1,0, sem early stopping, semente 0), mesmas linhas e features de `logit_ctx_3rd` |

- **Baselines**: `league_rate` (taxa de conversão do treino) e `ydstogo_table` (taxa do treino por faixa de jardas:
  1, 2, 3, 4–5, 6–9, 10, 11+).
- **Regra, fixada agora**: menor log loss pooled nas 4ªs descidas de teste entre os candidatos, e o vencedor precisa
  bater o melhor baseline. Brier, ECE e AUC são reportados, mas não decidem.
- **Sem pickle, inclusive no GBM**: as árvores do `HistGradientBoostingClassifier` são exportadas para JSON (nós,
  limiares, folhas, binning) e o pyfunc as avalia em numpy. Um teste exige que o pyfunc reproduza o sklearn
  (diferença ≤ 1e-9) em dados reais e sintéticos. Se o GBM não vencer, o exportador fica testado e o champion é
  logístico: nada é escolhido por gosto.

## 4. Camada de decisão (determinística)

Tudo na perspectiva do time com a bola, em pontos esperados do **próximo placar da metade** (a definição do EP do
hub). `EP(s)` = champion congelado do `hub-ep`; `y` = `yardline_100`, `d` = `ydstogo`, `t` = segundos da metade.
Cada transição consome 6 s (constante documentada). Na troca de posse, timeouts e mando trocam de lado.

- **Tentar**: `V_go = p·E[EP(1ª e 10 em y − d − g)] + (1 − p)·(−EP_adv(1ª e 10 em 100 − y))`.
  `p` = champion do `hub-fourth-conv`. `g` = jardas além do marcador, da distribuição empírica congelada (quantis do
  treino); se `y − d − g ≤ 0` é TD e vale `7 − EP_adv(saída após kickoff)`.
- **Field goal** (só com `y + 18 ≤ 70`): `V_fg = q·(3 − EP_adv(saída após kickoff)) + (1 − q)·(−EP_adv(bola no
  local do chute, no mínimo na linha de 20))`. `q` = champion do `hub-fg` com distância `y + 18` e o clima do jogo.
- **Punt** (só com `y ≥ 30`): `V_punt = −E[EP_adv(1ª e 10 no ponto do punt)]`, com o líquido tirado da distribuição
  empírica congelada da zona (quantis do treino; touchback na 20).
- **Saída após kickoff**: média real da posição inicial depois de kickoff nas temporadas de treino, **por regra de
  kickoff** (as regras mudaram em 2024 e 2025); congelada com o champion.

**Correção depois da checagem contra a realidade (06/12/2026, antes do congelamento).** As fórmulas acima
descontavam o kickoff seguinte só nos ramos que pontuam (`7 − EP_adv(...)`, `3 − EP_adv(...)`). Mas o EP do hub olha
**um** placar à frente: depois de um field goal certo, o próximo placar é o próprio field goal. Descontar o drive
seguinte só nesses ramos mistura duas definições, e a checagem (§5.3) mostrou o efeito: o valor previsto do FG
ficava 0,97 ponto abaixo do realizado (IC 95% 0,91 a 1,03), enquanto tentar e punt já batiam. A versão implementada
usa a unidade do EP em todos os ramos: **TD = 7, FG certo = 3**. Com ela, o viés fica −0,11 (tentar), +0,01 (FG) e
−0,03 (punt), todos com zero no intervalo. A variante antiga continua calculada como sensibilidade (`v_*_net`,
`recommended_net`): ela muda 11% das recomendações, quase sempre de FG para tentar. Nada foi ajustado aos dados:
só a definição foi corrigida, e a saída após kickoff ficou só na sensibilidade.

Saída por jogada: `V_go`, `V_fg`, `V_punt`, a recomendação, a margem (melhor − segunda) e **pontos deixados na mesa**
= melhor − escolhida. Com margem menor que 0,5 ponto a jogada é "chamada apertada": o site não diz que o técnico
errou.

**Fora do escopo do v1**: o EP ignora o placar. No 4º quarto com menos de 10 minutos e na prorrogação a decisão
certa depende de win probability, que o hub não tem dentro do jogo. Essas jogadas são marcadas "fim de jogo: EP não
basta" e ficam fora dos totais por time.

## 5. Validação

1. **Modelo de conversão**: backtest walk-forward (§3) com calibração por decis e métricas por temporada.
2. **Componentes à mão**: testes com estados escritos à mão (por exemplo, 4ª e 1 no meio de campo: tentar > punt)
   e conferência de cada transição (TD, field goal perdido dentro da 20, touchback).
3. **Checagem contra a realidade (sem contrafactual)**: nas decisões reais das temporadas de teste, comparar o valor
   previsto da opção escolhida com o realizado, `next_score_points` da própria jogada (já no feature store). Viés
   médio por opção (tentar, chutar, punt), com intervalo por bootstrap de jogos. Se a camada superestimar
   sistematicamente "tentar", isso aparece aqui.
4. **Prospectiva**: depois do corte, log loss da conversão (contra `ydstogo_table`) e a mesma checagem 3.

O que não dá para validar: se a recomendação teria dado certo nas jogadas em que o time escolheu outra coisa. Isso
fica escrito nas limitações, junto com o **viés de seleção**: os times tentam quando acham que vão converter, então
`p` é a chance condicionada a ter tentado.

## 6. Mudança no harness (compartilhado)

`backtest.Task` ganha `score_column` opcional: linhas com 0 nessa coluna entram no treino e nunca no teste nem nas
métricas. `split_frames` filtra o teste por ela. Para não mexer nos outros modelos, `Task.to_dict` só inclui o campo
quando ele é usado (o dicionário da tarefa de EP, ratings, WP e FG não muda; teste explícito). Como todo
edit no harness, o hash de código dos backtests muda e um novo `backtest` desses modelos reexecutaria; os champions
congelados não são afetados (o congelamento confere versão e `params_sha256`).

## 7. Corte prospectivo (proposta: H-D17)

**`2026-12-18T00:00:00Z`**, antes do 1º kickoff da semana 15 (`2026-12-18T01:15Z`). Motivo: o desenho e a
implementação vão usar dados vistos até a semana 12; com o corte na semana 15 há tempo para construir, testar e
congelar com folga, e os dados das semanas 13–14 podem entrar no treino se forem adquiridos antes do congelamento.
Avaliação prospectiva: semanas 15–18 e playoffs (cerca de 45 tentativas por semana, ~250 até o Super Bowl; amostra
pequena, por isso a checagem continua em 2027). Alternativa: cortar antes da semana 14 (`2026-12-11`) dá uma semana a
mais de avaliação, mas deixa 4 dias para tudo.

## 8. Publicação (depois do congelamento)

`/models/fourth_down` com o backtest da conversão, um **mapa de decisão** (jardas para o 1º down × posição no campo:
opção recomendada e margem, num estado padrão do 1º quarto), as maiores chamadas da semana e uma tabela por time de
pontos deixados na mesa em 2026 (sem o fim de jogo). O site descreve decisões passadas; não chama nada de aposta ou
"edge". Na página do jogo, um painel opcional com as 4ªs descidas do jogo, só depois de o jogo acabar.

## 9. Etapas

1. Harness `score_column` + teste de não regressão dos outros modelos.
2. Dados: leitura das colunas brutas, linhas de 3ª e 4ª, features de força dos times, testes de vazamento.
3. Modelo de conversão: candidatos, exportador GBM → JSON com teste de equivalência, backtest real, cartão.
4. Camada de decisão + tabelas congeladas + checagem contra a realidade.
5. Registro e congelamento antes de `2026-12-18T00:00:00Z`.
6. Publicação no site (`publish.py`, contrato, página), depois do congelamento.

## 10. Riscos

- Viés de seleção nas tentativas (§5). Mitigação: dizer isso no site e nunca chamar a recomendação de certeza.
- O EP ignora o placar: fim de jogo fica fora (§4).
- Amostra prospectiva pequena em 2026.
- Kickoffs mudaram em 2024 e 2025: a saída após kickoff é por regra, não uma média geral.
- O GBM em JSON é código novo de serialização: o teste de equivalência é obrigatório antes de qualquer backtest.
