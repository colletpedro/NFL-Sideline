# HISTORY

Este repositório foi republicado com histórico consolidado (7 PRs por área, a partir de `origin/main` a3868af). O desenvolvimento original
(2026-10-05 a 2026-11-25, ~219 commits em `codex/mlflow-tracking-v1`, `codex/model-hub-v1`, `codex/model-hub-v2`) não é publicado.

## Convenções
- **SHAs de 40 hex, `BASE=`/`HEAD` e caminhos como `<worktree:nome>`, `<repo>`, `<home>`** em documentos e em scripts de verificação referem-se ao
  histórico/máquina originais. Eles são registro de evidência, **não** são executáveis neste repositório.
- **Caminhos locais foram anonimizados** (`docs/SANITIZATION.md` lista cada arquivo alterado com sha256 antigo -> novo). Manifestos que registram o sha256 de
  um arquivo alterado **não foram recalculados**.
- **Arquivos não publicados**: capturas de tela (PNG/JPG) de interface de `docs/plans/broadcast-*`, `docs/plans/metrics/e5c-4*`,
  `docs/visual-reference` e `editorial/operational-validation-v1`; logs brutos `*.log`; `*.parquet`; alguns JSON gigantes. Links para esses arquivos em Markdown ficam
  quebrados de propósito. A lista exata está nos manifestos por ramo (`exclusions.txt` do plano de publicação).
- **Calendário hermético**: `scripts/test_local_calendar.py` usa `scripts/fixtures/schedules-2025-reg.csv` (272 jogos REG 2025, dado público nflverse) em vez dos
  Parquets locais. `editorial/coverage-clarity-v1/calendar-evidence.json` e `scripts/evaluate_coverage.py` ainda citam path/sha256 dos Parquets originais: são verificação histórica.

## Métricas (E5)
- `docs/plans/metrics/e5b-2/postgres_tests/` exige PostgreSQL nativo e não roda em CI (erros de conexão sem banco são esperados); as provas reais estão nos relatórios do diretório.
- Scripts `docs/plans/metrics/*/{verify,proof,database_proof,recover}.py` e `contracts/metrics/consumption-e5c1-v1/verify.py::check_preservation` comparam com commits-base do histórico original: verificação histórica.

## Experiência broadcast
- Logos de times: os PNG de origem ESPN foram **substituídos por monogramas SVG gerados** (`web-ui/local-editorial/broadcast/monogram.ts`). Em 2026-12-02 o dono reverteu essa decisão: os logos voltaram a ser carregados do CDN da ESPN em todas as telas (`web-ui/src/services/teamLogos.ts`), com marca local apenas como fallback, e `monogram.ts` foi removido. A galeria de mídia (retratos, capacetes, catálogo)
  foi **removida** (`web-ui/broadcast-journey/media/`); a rota `?view=media` não existe. Documentos em `docs/plans/broadcast-{media-pilot-v4,discovery-assets-v3,...}` descrevem o piloto original (texto mantido; fontes/catálogo e imagens não).
- Os `.md`/`.json` de evidência citam capturas e logs que não foram publicados (ver Convenções).

## Pesquisa QB
- **Emenda A1 (pino do v1).** O v1 foi congelado em d654bd65 (histórico original). `research/qb_risk_temporal_v2/tests/test_temporal.py::test_v1_code_and_document_paths_not_modified`
  agora compara hashes de árvore git: `research/qb_interception_risk` = `329151beecd0c5da862f06f38a0cf0c7b8282c81` (idêntico ao original) e
  `docs/plans/qb-interception-risk-baseline-v1` = `f122bd0cdeb5aee05ec5006e26be1b279c1dc04d` (original `b7463ddbdb506d8834e168f2c1b4816285b7d95a` menos os logs
  `evidence/legacy-tests.log`, `evidence/offline-tests.log`, `evidence/tests-final.log`, não publicados).
- **Código congelado sem anonimização** (conferido contra stores reais por sha256/`verified_freeze`): `research/qb_expected_interceptions/common.py`, `research/qb_structure_production/common.py`,
  `research/qb_interception_risk/{acquire,check_isolation}.py`, `research/qb_risk_temporal_v2/isolation.py` e todo `docs/plans/qb-interception-risk-baseline-v1/`. Eles ainda contêm caminhos da máquina original.
- Scripts de verificação histórica (leem `git rev-parse HEAD` de worktrees originais): `research/qb_interception_risk/check_isolation.py`, `research/qb_risk_lab/check_isolation.py`,
  `research/qb_risk_temporal_v2/isolation.py`, `research/qb_risk_outcomes_lab/preservation.py`, `research/qb_structure_production/preservation.py`, `research/qb_expected_interceptions/isolation.py`.
- Dados FTN (CC BY-SA 4.0) e nflverse (CC BY 4.0): ver `NOTICE.md`. Os stores científicos completos não são publicados.
- Testes que exigem stores reais pulam (ou são desselecionados em `.github/workflows/research-ci.yml` e `web-ui-ci.yml`).

## MLflow
- `research/mlflow_tracking` indexa os experimentos QB num MLflow local (ADR-011). As tags `git_commit`/`git_dirty` refletem o repositório onde o importador roda; os pinos de sha256 de
  `registry.py` (M3.json, final-model.json, model.py v1) referem-se a arquivos versionados que **não podem ser alterados** (ver plano de publicação, `history-pins.md` §B).

## Model hub
- `research/model_hub/tests/test_prospective.py` foi ajustado em 1 linha: o `freeze.json` final (79fcaad) tem status “congelado em …”, não “PROVISORIO”.
