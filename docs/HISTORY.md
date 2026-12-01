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
- Logos de times: os PNG de origem ESPN foram **substituídos por monogramas SVG gerados** (`web-ui/local-editorial/broadcast/monogram.ts`). A galeria de mídia (retratos, capacetes, catálogo)
  foi **removida** (`web-ui/broadcast-journey/media/`); a rota `?view=media` não existe. Documentos em `docs/plans/broadcast-{media-pilot-v4,discovery-assets-v3,...}` descrevem o piloto original (texto mantido; fontes/catálogo e imagens não).
- Os `.md`/`.json` de evidência citam capturas e logs que não foram publicados (ver Convenções).
