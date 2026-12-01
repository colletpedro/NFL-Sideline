# PLAN.md — divisão de `codex/mlflow-tracking-v1` (+ hub v1/v2) em 7 PRs empilhados a partir de `origin/main`

Gerado em 2026-12-01, somente leitura sobre o Git (`git show/ls-tree/archive/merge-base` na worktree `mlflow-tracking-v1`). Tudo o que está aqui foi **executado** em
`.work/NN` (árvores compostas, descartáveis; recriar com `tools/compose.sh NN`). Pasta persistente: `<repo>/.claude/split-plan/`.

Arquivos deste plano: `PLAN.md` (este), `exclusions.txt`, `media-replacements.md`, `path-sanitization-exceptions.txt`, `history-pins.md`, `questions.md`, `old-commit-to-branch.tsv`,
`commit-map.txt`, `history-pins-scripts.txt`, `untracked-copies/` (os 3 arquivos não versionados da worktree), `tools/` (compose, sanitize, gen_exclusions, verify_*, stats), `patches/`.

## 0. Ponto de partida e marcos

- Base: `origin/main` = `a3868af056442e073c3f180f2d4681d83bb1ed31`. Histórico antigo: 195 commits na linha first-parent + 16 de lado (2 merges: `7ddb43f5` E5b-3, `6cd35408` E5b-4) até `cb05d3c0`; hub v1 `1ae517a3` (+4) e hub v2 `79fcaad6` (+4).
- O histórico é **linear por área e cronológico**: a ordem pedida (01 UI/editorial -> 02 métricas -> 03 broadcast -> 04 pesquisa -> 05 MLflow -> 06 hub v1 -> 07 hub v2) coincide com a ordem dos commits.
  Por isso **cada ramo = a árvore inteira de um marco do histórico antigo** (um commit first-parent) **menos exclusões, mais patches, mais sanitização**. Nenhuma mudança de ordem é necessária (prova em §3).

| ramo | marco (árvore inteira = “estado de `.` em Y”) | janela de commits antigos | o que o delta contém |
|---|---|---|---|
| `split/01-ui-editorial` | `6d99e66c` (2026-10-07, fim da E4) | `e651da41`, `12a505bc..6d99e66c` (16 commits) | UI de mercado (`web-ui/src`), motor editorial/claims, `editorial/**`, `contracts/visual-analysis`, `docs/plans/visual-v1`, lab local `web-ui/local-editorial` (E2-E4), `scripts/`, docs de estado/ADR-010 |
| `split/02-metrics` | `98cca819` (2026-10-19, fim da E5c-3R) | `2abb2ee5..98cca819` (70 commits, inclui merges) | `contracts/metrics`, `etl-pipeline` (offline/temporal/persistência/materialização/observações/`metrics_lab`), `supabase/migrations`, `core-api` (leitor temporal), `docs/plans/metrics/{e5a-review,e5b-*,identities-*,e5c-2,e5c-3,e5c-3r*}`, lab de observação (`web-ui/local-editorial/observations`, `build/observations*`), `etl-ci.yml` |
| `split/03-broadcast` | `5b38f04e` (2026-10-27, fecho da auditoria broadcast) | `41c990f3..5b38f04e` (90 commits) | `web-ui/{broadcast-experience,broadcast-real,broadcast-journey,local-editorial/{broadcast,matchup}}`, `web-ui/build/*` e vite/tsconfig/scripts dos apps, projeções ETL do broadcast (`comparison_foundation, game_story, matchup_w12, team_w12, redzone_epa, score_curve, season_analysis, situational`), `docs/plans/broadcast-*`, `docs/plans/metrics/{e5c-4*,broadcast-matchup-pilot}`, `docs/visual-reference`, `web-ui-ci.yml` |
| `split/04-research` | `ed2a008a` (2026-11-06, antes do MLflow) | `3fd44b72..ed2a008a` (32 commits) | `research/qb_*` (7 pacotes), `docs/plans/qb-*`, frontend dos labs (`broadcast-journey/{risk-lab,risk-outcomes,progression}`, `build/{risk-*,progression}`, vite/tsconfig/scripts), `package.json`+`package-lock.json` (jsdom, @types/node), `NOTICE.md`, `research-ci.yml` (job `experiments`) |
| `split/05-mlflow` | `cb05d3c0` | `a97c1a89..cb05d3c0` (3) | `research/mlflow_tracking`, `docs/plans/mlflow-tracking-v1`, ADR-011, UI de proveniência (4 arquivos em `broadcast-journey/risk-outcomes`), `.claude/agents/mlflow-*`, job `mlflow-tracking` |
| `split/06-hub-v1` | `1ae517a3` (HEAD local do hub v1) | `cb05d3c0..1ae517a3` (4, inclui merge do MLflow) | `research/model_hub` (EP v1), `docs/plans/model-hub-v1`, ADR-012, `.claude/agents/hub-*`, job `model-hub`, `Spec.md`/`.gitignore` |
| `split/07-hub-v2` | `79fcaad6` (HEAD local do hub v2) | `1ae517a3..79fcaad6` (4) | ratings, WP pré-jogo, EP v2, prospectivo + congelamento dos campeões |

Os marcos foram escolhidos por “primeiro commit first-parent após o qual nada da área anterior muda” (`tools` não depende disso; basta `git archive <marco>`). Confirmação por caminho (arquivos tocados por mais de uma área, em `path-eras.json` (caminho -> eras que o tocaram) -> §2).

## 1. Receita única e reproduzível (para cada N)

```
tools/compose.sh NN [destino]      # NN = 01..07; lê SÓ commits do repositório da worktree
  1. git -C <worktree mlflow-tracking-v1> archive <marco NN> | tar -x          # árvore inteira do marco
  2. remove cada caminho de exclusions.txt (1031 linhas, 248,8 MB; regras R1..R8)  # tools/gen_exclusions.py gera o arquivo
  3. patches:
       >=01  patches/hermetic-calendar  (scripts/fixtures/schedules-2025-reg.csv + test_local_calendar.py hermético)
       >=02  untracked-copies/.github/workflows/etl-ci.yml
       03    patches/ci/web-ui-ci.03.yml        (>=04: patches/ci/web-ui-ci.04.yml = cópia não versionada + 2 `--exclude` novos: `broadcast-journey/progression/{Entry.test.tsx,model.test.ts}`)
       04    patches/ci/research-ci.04.yml      (só job `experiments`; 05+ usa o arquivo do marco, que já traz `mlflow-tracking` e, em 06/07, `model-hub`)
       >=04  untracked-copies/NOTICE.md ; patches/history-pins/apply.py (pino de árvore P1) ; comentário d654bd6 do research-ci.yml reescrito
       >=03  patches/monograms/apply.py   (32 logos PNG -> monogramas SVG; remove web-ui/broadcast-journey/media; ver media-replacements.md)
       07    patches/hub/apply.py         (1 linha em test_prospective.py)
       >=01  docs/HISTORY.md = concatenação de patches/docs/HISTORY.{01..NN}.md
  4. tools/sanitize.py  (caminhos absolutos -> <repo>/<worktree:nome>/<home>/<user>; exceções KEEP em path-sanitization-exceptions.txt)
     e grava docs/SANITIZATION.md (sha256 antigo -> novo; manifestos NÃO recalculados)
```
Como cada árvore contém a anterior, **o diff de `split/N` sobre `split/N-1` é exatamente a área N** (único apagamento sobre `origin/main`: em 01, `web-ui/src/components/ModelSignal.tsx` e `web-ui/src/services/model.ts`, removidos pelo commit original `e651da41`; do 02 em diante nenhum ramo remove arquivo do anterior).
Aplicação no Git (fora desta tarefa): `git switch -c split/NN-… <ramo anterior|origin/main>`; `rsync -a --delete --exclude .git --exclude node_modules .work/NN/ <worktree nova>/`; `git add -A`; 1 commit por ramo (consolidado) com a mensagem da §5. O arquivo `old-commit-to-branch.tsv` mapeia cada SHA antigo -> ramo.

## 2. Arquivos compartilhados entre áreas e o estado em que cada ramo os leva
(“@c” = estado do caminho no commit antigo c; todos coincidem com o marco do ramo porque a receita é “árvore do marco”.)

| arquivo | 01 | 02 | 03 | 04 | 05 | 06/07 | notas |
|---|---|---|---|---|---|---|---|
| `.gitignore` | @6d99e66c | @98cca819 (+`7b8f8f04`) | @5b38f04e (+14 linhas de apps/dist) | @ed2a008a | @cb05d3c0 | @1ae517a3 | `etl-pipeline/data/` está ignorado; os Parquets foram forçados em `12a505bc` (excluídos, R8) |
| `Spec.md` | @6d99e66c | = | = | = | @cb05d3c0 | @1ae517a3 (hub) | só áreas 01, 05, 06 mexem |
| `docs/current-state.md` | @6d99e66c | @98cca819 | = | = | = | = | 22 commits tocaram; 01 e 02 |
| `docs/local-editorial-ui.md` | @6d99e66c | @98cca819 | = | = | = | = | |
| `core-api/.../CoreApiApplication.java` | @6d99e66c (comandos editorial) | @98cca819 (+ `metrics-temporal-read`, linha 14) | = | = | = | = | |
| `web-ui/local-editorial/App.tsx` | @6d99e66c | @98cca819 (aba observações) | @5b38f04e | = | = | = | 3 áreas |
| `web-ui/local-editorial/observations/*`, `web-ui/build/observations.ts` | — | @98cca819 | @5b38f04e (E5c-4 altera) | = | = | = | |
| `web-ui/vite.editorial.config.ts` | @6d99e66c | @98cca819 | = | = | = | = | |
| `web-ui/package.json` | @6d99e66c (`editorial:dev`) | = | @5b38f04e (+scripts experience/real/journey…) | @ed2a008a (+scripts dos labs, **`jsdom` 26.1.0, `@types/node` 24.0.0**) | = | = | |
| `web-ui/package-lock.json` | base | base | base | @ed2a008a (+524 linhas) | = | = | **só é atualizado no 04** (`2ba1a782`); em 01-03 `package.json` e lock continuam coerentes porque jsdom/@types/node ainda não existem (`npm ci` verificado no 04) |
| `web-ui/broadcast-journey/season/App.tsx` | — | — | @5b38f04e | @ed2a008a (`labEnabled`) | = | = | 03 -> 04 |
| `web-ui/broadcast-journey/risk-outcomes/Lab.tsx` | — | — | — | @ed2a008a | @cb05d3c0 (+3 arquivos `provenance.*`) | = | 04 -> 05 |
| `etl-pipeline/src`, `tests`, `run_pipeline.py` | @a3868af | @98cca819 (E5b/E5c) | @5b38f04e (+8 pacotes de projeção broadcast; `run_pipeline.py` não muda) | = | = | = | divisão por pacote, ver 03 |
| `docs/plans/metrics/**` | — | @98cca819 (sem e5c-4*) | @5b38f04e (+`e5c-4,e5c-4.1,e5c-4.2,e5c-4.3,broadcast-matchup-pilot`) | = | = | = | testes de ETL leem `docs/plans/metrics/{e5b-1,e5b-4,e5c-2,e5c-3}` -> ficam no 02 |
| `.github/workflows/etl-ci.yml` (não versionado) | — | `untracked-copies` | = | = | = | = | |
| `.github/workflows/web-ui-ci.yml` (não versionado) | — | — | `web-ui-ci.03.yml` | `web-ui-ci.04.yml` (+2 excludes) | = | = | |
| `.github/workflows/research-ci.yml` | — | — | — | `research-ci.04.yml` (job `experiments`) | @cb05d3c0 (+`mlflow-tracking`) | @1ae517a3 (+`model-hub`) | |
| `NOTICE.md` (não versionado) | — | — | — | `untracked-copies` | = | = | |
| `docs/adr/` | 010 | = | = | = | +011 | +012 | |
| `.claude/agents/` | — | — | — | — | `mlflow-*` | `hub-*` | |

## 3. Dependências entre ramos (evidência `caminho:linha`) e por que a ordem não muda
- **02 -> 01**: `core-api/src/main/java/com/nflsideline/coreapi/CoreApiApplication.java:14` (`metrics-temporal-read`) convive com `:20` (`editorial-local-serve`); `web-ui/local-editorial/App.tsx:4` importa `../src/features/analysis-visual/VisualAnalysis` (01); `web-ui/vite.editorial.config.ts:3-4` junta `build/observations` (02) e `build/local-editorial` (01).
- **03 -> 02**: `web-ui/broadcast-real/adapter.ts:1` (`../local-editorial/observations/model`, 02); `etl-pipeline/src/nfl_sideline_etl/comparison_foundation/package.py:8` (`..metrics_observations.publication`), `game_story/package.py:6` e demais pacotes (`..offline_metrics.artifact`); `etl-pipeline/tests/test_metrics_lab.py:15` lê `docs/plans/metrics/e5c-3/prepare_demo.py`.
- **04 -> 03**: `web-ui/broadcast-journey/risk-lab/Lab.tsx:3`, `risk-outcomes/Lab.tsx:5`, `progression/Collective.tsx:5` importam `../../broadcast-real/identity`; `broadcast-journey/season/App.tsx:18` ganha `labEnabled`; `web-ui/vite.risk-lab.config.ts:10` usa `root=./broadcast-journey`.
- **05 -> 04**: `research/mlflow_tracking/import_v2.py:38-40` (`research/qb_risk_lab/pipeline.py`, `docs/plans/qb-risk-temporal-calibration-v2/evidence/frozen/M3.json`, `research/qb_risk_temporal_v2/protocol.json`), `registry.py:35,37,39` (model.py v1, `M3_JSON_SHA`, `B2_JSON_SHA`), `import_xint.py:155-163` (`freeze.code_sha256`); UI: `risk-outcomes/provenance.ts` + `Lab.tsx`.
- **06 -> 05**: `research/model_hub/hubpaths.py:7-10` carrega `research/mlflow_tracking/tracking.py` por caminho; `hubtrack.py:4`.
- **07 -> 06**: o delta só altera/adiciona arquivos de `research/model_hub`, `docs/plans/model-hub-v1` (`git diff --stat 1ae517a3 79fcaad6`: 27 arquivos, +4107/−61).
- **Dependência “falsa” verificada**: nenhum arquivo de um ramo N referencia caminho que só exista em ramo >N: cada árvore é um estado real do histórico (compilou/testou na época) e os testes abaixo foram executados nas árvores já com exclusões/patches. Os pontos em que a exclusão poderia ter criado referência pendente foram todos corrigidos: Parquets (P2), logos/`media/` (monogramas), pino `d654bd6` (P1).
- Não há dependência de 01 e 02 em 03+; `research/model_hub/acquire.py:14` declara explicitamente não importar a ETL (hub isolado). `research/*` não importa `etl-pipeline`, nem `web-ui`.

## 4. Ramo a ramo: conteúdo, comandos de teste e prova

### split/01-ui-editorial  (base `origin/main`; árvore @6d99e66c)
- Entra: ver tabela §0. Delta sobre `origin/main`: +605 arquivos, 36 alterados, 2 removidos (7,3 MB); árvore final 767 arquivos. `web-ui/src` (17 arquivos de `e651da41` + visual v1), `core-api/src` editorial (≈110 arquivos incl. testes/recursos), `editorial/**` (coverage-clarity-v1 210, evaluations ~99, local-rules-v2 63, local-rules-runs 40, local-integration-v1 22, local-interface-v1, operational-validation-v1 sem PNG), `contracts/visual-analysis` (40), `scripts/` (17), `docs/*.md`, `docs/plans/{visual-v1,2026-10-06-visual-analysis*}`, `AGENTS.md`, `README.md`, `Spec.md`, `docs/adr/010`, `docs/runbooks`.
- Patches: calendário hermético (P2), HISTORY.01.
- Testes (cwd = raiz):
  `npm --prefix web-ui ci && npm --prefix web-ui run lint && npm --prefix web-ui test && npm --prefix web-ui run build`
  `(cd core-api && mvn -o clean verify)` (JDK 21)   |   `python -m pytest scripts` (precisa de polars)
- Resultado medido: vitest **125 passed** (9 arquivos), `tsc -b` rc=0, eslint 0 erros; `mvn -o test` rc=0 (JDK 21.0.12); `pytest scripts` **27 passed + 7 subtests** (antes do patch: 24 + 3 falhas por Parquet ausente).

### split/02-metrics  (base: 01; árvore @98cca819)
- Entra: `contracts/metrics/**` (31), `etl-pipeline/src/nfl_sideline_etl/{offline_metrics,temporal_metrics,metrics_persistence,metrics_materialization,metrics_observations,metrics_lab,metrics_pipeline.py}`, `etl-pipeline/tests` (35 novos), `supabase/migrations` (+1), `core-api` metrics temporal (15 arquivos), `docs/plans/metrics/**` (≈258), `web-ui/local-editorial/observations/*` + `web-ui/build/observations*` (lab E5c-3, 9+3 arquivos), `.github/workflows/etl-ci.yml`.
- Testes: `pip install -e "etl-pipeline[test]" && python -m pytest etl-pipeline -q -rs`; `(cd core-api && mvn -o clean verify)`; `npm --prefix web-ui test`; extras históricos: `pytest contracts/metrics/e5a-v1`, `contracts/metrics/consumption-e5c1-v1` (requer `jsonschema`), `docs/plans/metrics/e5b-6` — **não** rodam em CI; `docs/plans/metrics/e5b-2/postgres_tests` exige PostgreSQL nativo e `e5c-3r-review/test_restore_guard.py` exige `psycopg2`.
- Resultado: ETL **548 passed**; web **133 passed** (10 arquivos); `mvn -o test` rc=0; `contracts/consumption` 17, `e5a-v1` 23, `e5b-6` 9 passed; `scripts` 27 passed.

### split/03-broadcast  (base: 02; árvore @5b38f04e + monogramas)
- Entra: 90 commits de UI broadcast. `web-ui/broadcast-experience` (inclui `README`), `broadcast-real`, `broadcast-journey/{explorer,game-story,hub-team,matchup,progression?não (04),ranking-redzone,reading-polish,redzone-epa,score-curve,season,situational,w12,...}`, `web-ui/local-editorial/{broadcast,matchup}` (fontes `*.woff2/*.ttf` ficam), 12 `vite.*.config.ts` + 10 `tsconfig.*.json` + `scripts/*-dev.mjs` dos apps, `web-ui/build/*` (story, season, curve, redzone-epa, matchup, team, w12, situational…), ETL (`comparison_foundation, game_story, matchup_w12, team_w12, redzone_epa, score_curve, season_analysis, situational.py`) e seus testes, `docs/plans/broadcast-*` + `docs/plans/metrics/e5c-4*` (544 arquivos de texto/JSON/scripts em `docs/plans`; 402+152 capturas e todos os `.log` excluídos), `docs/plans/metrics/e5c-4*`, `docs/visual-reference` (texto), `web-ui-ci.yml`.
- Patches: monogramas + remoção de `media/` (media-replacements.md); HISTORY.03.
- Testes: `npm --prefix web-ui ci && npm --prefix web-ui run lint && npm --prefix web-ui test && npm --prefix web-ui run build`; mais `for c in web-ui/tsconfig.*.json; do npx tsc -p $c --noEmit; done` (10 configs de apps; `npm run build` não os cobre); `python -m pytest etl-pipeline -q -rs`.
- Resultado: vitest **299 passed / 68 skipped** (37 arquivos; skips = fontes privadas, esperados); `tsc -b` rc=0 e 10 `tsc -p` sem erro; eslint 0 erros (1 warning pré-existente em `reading-polish/main.tsx:10`); `vite build` e `vite build --config vite.journey.config.ts` ok; ETL **693 passed / 21 skipped**.
- Atenção: `web-ui-ci.yml` roda `npm test` sem `--exclude` aqui (o teste QA-store só existe a partir do 04).

### split/04-research  (base: 03; árvore @ed2a008a)
- Entra: `research/{qb_interception_risk,qb_risk_temporal_v2,qb_risk_lab,qb_expected_interceptions,qb_structure_production,qb_risk_outcomes_lab,qb_progression_lab}`; `docs/plans/qb-*` (445 arquivos em `docs/plans` no delta; PNG/SVG/CSV mantidos; exceções R6/R7); labs no `web-ui` (`broadcast-journey/{risk-lab,risk-outcomes,progression}`, `build/{risk-lab,risk-lab-export,risk-outcomes,risk-outcomes-export,progression}.ts`, `vite.{risk-lab,risk-outcomes,progression}.config.ts`, `scripts/{risk-*,progression-dev}.mjs`), `NOTICE.md`, `.github/workflows/research-ci.yml` (job `experiments`), `web-ui-ci.yml` (com `--exclude`).
- Patches: pino de árvore P1 (history-pins.md), `docs/HISTORY.md` (emenda A1). Sanitização com KEEP (path-sanitization-exceptions.txt); 3 configs vite/fixture com default de caminho absoluto de máquina: ver FIX no mesmo arquivo (a troca literal por `<repo>/…` é suficiente para os testes, que pulam sem store).
- Testes (CI `research-ci.yml`, lock `research/qb_risk_lab/requirements.lock`, `NFL_RESEARCH_STORES`/`NFL_MLFLOW_HOME` vazios): `pytest research/qb_interception_risk/tests research/qb_risk_temporal_v2/tests research/qb_expected_interceptions/tests research/qb_risk_lab/test_pipeline.py research/qb_structure_production/test_structure.py` + `research/qb_progression_lab/test_package.py` e `research/qb_risk_outcomes_lab/test_package.py` com os `--deselect` do workflow; web: `npm --prefix web-ui ci && npm --prefix web-ui test -- --exclude broadcast-journey/risk-outcomes/artifact.test.tsx && npm --prefix web-ui run lint && run build`.
- Resultado: `npm ci` ok (lock coerente); vitest **342 passed / 69 skipped** (41 arquivos) com os 3 `--exclude`. **Achado**: `web-ui-ci.yml` (não versionado) exclui só `risk-outcomes/artifact.test.tsx`, mas `broadcast-journey/progression/{Entry.test.tsx,model.test.ts}` (9 testes) também falham com `ENOENT …/qb-progression-improvisation-lab-v1/current.json` sem o store local (`progression/test-fixture.ts:4`; no checkout original passavam porque o default absoluto apontava para o store real da máquina). O plano acrescenta esses 2 caminhos ao `--exclude` (`patches/ci/web-ui-ci.04.yml`; nenhum teste editado). Os excluídos falham de propósito sem store (p.ex. “Configure NFL_RISK_OUTCOMES_QA_STORE; do not skip source cases”); qb: **23 + 24 + 33 + 12 + 42 passed** (+ lab testes 13 e 2 com deselect); pino P1 passa em repositório próprio e falha quando o v1 é alterado.

### split/05-mlflow  (base: 04; árvore @cb05d3c0)
- Entra: `research/mlflow_tracking` (26 arquivos, `requirements.lock` 92 linhas), `docs/plans/mlflow-tracking-v1` (inclui capturas `captures/*.jpg` mantidas), `docs/adr/011`, `.claude/agents/mlflow-*`, job `mlflow-tracking` em `research-ci.yml`, `broadcast-journey/risk-outcomes/{provenance.ts,provenance.json,provenance.test.tsx}` + 7 linhas em `Lab.tsx`, `Spec.md`/`.gitignore` atualizados.
- Testes: `pip install -r research/mlflow_tracking/requirements.lock && NFL_RESEARCH_STORES=<vazio> NFL_MLFLOW_HOME=<vazio> python -m pytest research/mlflow_tracking -q -rs`; `npm --prefix web-ui test -- --exclude …artifact.test.tsx`.
- Resultado: mlflow **166 passed / 7 skipped** (stores reais ausentes), 206 s; web **350 passed / 69 skipped** (com os 3 `--exclude`), lint 0 erros, build ok.

### split/06-hub-v1  (base: 05; árvore @1ae517a3)
- Entra: `research/model_hub` v1 (EP; 31 arquivos de código/teste), `docs/plans/model-hub-v1` (7), ADR-012, `.claude/agents/hub-*`, job `model-hub`, `Spec.md`/`.gitignore`.
- Testes: `pip install -r research/model_hub/requirements.lock && NFL_HUB_HOME=<vazio> NFL_MLFLOW_HOME=<vazio> python -m pytest research/model_hub -q -rs` (precisa de `.git` no checkout).
- Resultado: **148 passed / 8 skipped / 1 failed**: a falha é `tests/test_hubpaths.py:13` (`'.claude' not in home.parts`) causada **só** pelo meu diretório de trabalho `.claude/split-plan/.work/06`; em checkout normal (CI) passa.

### split/07-hub-v2  (base: 06; árvore @79fcaad6 + patch de 1 linha)
- Entra: ratings, WP pré-jogo, EP v2, prospectivo (`research/model_hub/{prospective.py,prospective/freeze.json,models/{ratings,wp_pregame}.py,pilots/*,...}`), cards em `docs/plans/model-hub-v1`.
- Testes: igual ao 06.
- Resultado: **211 passed / 10 skipped / 2 failed**: `test_hubpaths` (mesma causa de caminho) e `test_prospective.py::test_freeze_file_matches_decision_and_covers_all_models`, **falha pré-existente em `79fcaad`** (a asserção exige “PROVISORIO”; o `freeze.json` final diz “congelado em …”). Corrigido por `patches/hub/apply.py` => `test_prospective.py` **12 passed** (questions.md #5).

## 5. Mensagens/títulos sugeridos (1 commit consolidado por ramo)
- 01 `feat(ui,editorial): market-probability UI, claims engine, local editorial lab and visual contract (E1-E4)`
- 02 `feat(metrics): offline PBP metrics, temporal aggregation, private persistence, observation contract and local lab (E5)`
- 03 `feat(web-ui): broadcast-style reading experience, weekly hub and local journey (W1-W7)`
- 04 `research(qb): interception-risk, expected-INT and structure-production studies with local labs`
- 05 `feat(mlflow): local MLflow index of QB experiments (ADR-011)`
- 06 `feat(model-hub): hub foundation and Expected Points v1 (ADR-012)`
- 07 `feat(model-hub): team ratings, pre-game win probability, EP v2 and prospective freeze`

## 6. Tamanho de cada PR (delta sobre o ramo anterior; `tools/stats.py`, árvores compostas)
| ramo | adicionados | alterados | removidos | MB tocados | árvore total |
|---|---|---|---|---|---|
| 01 | 605 | 36 | 2 | 7,3 | 767 |
| 02 | 388 | 9 | 0 | 7,1 | 1 155 |
| 03 | 834 | 9 | 0 | 6,9 | 1 989 |
| 04 | 582 | 7 | 0 | 32,0 | 2 571 |
| 05 | 48 | 6 | 0 | 0,7 | 2 619 |
| 06 | 43 | 4 | 0 | 0,5 | 2 662 |
| 07 | 14 | 15 | 0 | 0,4 | 2 676 |
(`docs/SANITIZATION.md` e `docs/HISTORY.md` contam como alterados a cada ramo; o 04 é o maior por causa de `docs/plans/qb-*` — ver questions.md #3 e #6.) Total publicado: ~55 MB em 2 676 arquivos (antes: 303,7 MB em 3 686; −248,8 MB pelas exclusões).

## 7. Como repetir as provas
```
tools/compose.sh 03 && zsh tools/verify_web.sh 03        # web: tsc -b, tsc -p dos apps, eslint, vitest (usa node_modules do checkout principal; no 04+ rodar `npm ci` dentro de .work/NN/web-ui)
tools/verify_all.sh                                      # 01..04 (web, scripts, ETL, mvn 01/02, qb); 05: pytest research/mlflow_tracking com .work/venv-mlflow; 06/07: .work/venv-hub
```
Venvs (apagados ao final para liberar ~2 GB; recriar): `python3.11 -m venv .work/venv-research && .work/venv-research/bin/pip install -r .work/05/research/qb_risk_lab/requirements.lock pytest jsonschema polars`; `.work/venv-mlflow` com `research/mlflow_tracking/requirements.lock pytest`; `.work/venv-hub` com `research/model_hub/requirements.lock pytest`. As árvores `.work/01..07` estão compostas (sem node_modules/venv/target).
Ambiente usado: Node 18.20.8 (CI usa Node 24: não testado), Python 3.11, JDK 21.0.12 (`mvn -o`), venvs em `.work/` (`venv-research` = lock do `qb_risk_lab` + jsonschema, `venv-mlflow` = lock do `mlflow_tracking`, `venv-hub` = lock do `model_hub`).

## 8. Riscos e pontos de atenção
1. **Sanitização não recalcula manifestos** (decisão fixa): `docs/SANITIZATION.md` lista sha antigo -> novo; scripts históricos que reverificam esses manifestos deixam de bater (são evidência, não CI). O verificador `tools/sanitize.py` não toca nos 5 arquivos pinados por código (history-pins.md §B) — não têm caminho absoluto.
2. **Arquivos KEEP ainda carregam `<home>/...`**: 5 códigos + 7 arquivos de `docs/plans/qb-interception-risk-baseline-v1/` (CHECKPOINTS, DATA-AUDIT, README, 4 JSON) = 12 mantidos. Decisão fixa do orquestrador; contagem exata é emitida por `sanitize.py` em `docs/SANITIZATION.md` (seção “Mantidos”).
3. **Falsos verdes por checkout aninhado**: rodar P1 (`test_temporal.py`) dentro de outro repositório git passa/falha por motivo errado; validar em repositório próprio (feito).
4. **`core-api`**: rodado só em 01 e 02 (`mvn -o test`), pois 03+ não altera Java; `mvn -o clean verify` (o gate de CI) não foi executado nesta sessão.
5. `docs/plans/metrics/e5b-2/postgres_tests` e `e5c-3r-review/test_restore_guard.py` exigem PostgreSQL/psycopg2: ficam fora de qualquer CI (como no original).
6. Links Markdown para PNG/JPG/`.log` excluídos ficam quebrados (declarado em `docs/HISTORY.md`).
7. `.gitignore` ignora `etl-pipeline/data/` mas o histórico antigo forçou Parquets: a exclusão R8 elimina o conflito.
