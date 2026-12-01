# DECISIONS — divisão do histórico em 7 branches empilhados

Registro das decisões que governam esta consolidação (ver `PLAN.md` desta pasta, `docs/HISTORY.md` e `docs/SANITIZATION.md`).
Cada branch é um único commit contendo a árvore de um marco do histórico anterior, menos exclusões, mais patches e sanitização.

## Decisões fixas do plano
1. Cada branch = árvore inteira de um marco do histórico anterior (um commit first-parent), empilhado no anterior: 01 -> 02 -> 03 -> 04 -> 05 -> 06 -> 07, sobre `origin/main` (a3868af).
2. Exclusões por regra (R1..R8): capturas de tela PNG/JPG de evidência, logs brutos, Parquets de dados, mídia de terceiros (`web-ui/broadcast-journey/media/`), duplicatas grandes.
3. Logos ESPN (32 PNG locais) substituídos por monogramas SVG gerados (`web-ui/local-editorial/broadcast/monogram.ts`); a galeria de mídia local e a rota `?view=media` foram removidas.
4. Sanitização de caminhos absolutos locais (`<repo>`, `<worktree:nome>`, `<home>`, `<user>`). Manifestos que registram sha256 de arquivos alterados NÃO são recalculados; `docs/SANITIZATION.md` mapeia sha antigo -> novo.
5. Exceções KEEP (12 arquivos, byte a byte): código congelado cujo sha256 é conferido contra stores reais e o diretório `docs/plans/qb-interception-risk-baseline-v1/`.
6. Pino de histórico P1: `test_v1_code_and_document_paths_not_modified` passa a comparar hashes de árvore pinados em vez de `git diff d654bd6` (emenda A1 em `docs/HISTORY.md`).
7. Calendário hermético (P2): `scripts/test_local_calendar.py` usa fixture CSV pública em vez dos Parquets excluídos.
8. Scripts de verificação histórica com SHAs antigos permanecem inalterados (registro, não executáveis neste repositório).
9. Os arquivos que estavam fora do Git na worktree de origem (`etl-ci.yml`, `web-ui-ci.yml`, `NOTICE.md`) entram como cópias fixadas em `untracked-copies/` e `patches/ci/`.

## Defaults aceitos (questions.md)
1. Capturas JPG de `docs/plans/visual-v1/` (10 arquivos, ~1,0 MB): MANTIDAS no branch 01.
2. Hotlinks ESPN já existentes em `origin/main` (`web-ui/public/data/seasons/2026.json`, `GameRow`/`MatchupHero`, `seed_teams.py`): NÃO tocados; fora do escopo (eventual PR separado).
3. Arquivos derivados de FTN (CC BY-SA 4.0): publicar tudo de `docs/plans/qb-*` (exceto `splits.csv` e 3 duplicatas `preservation-*.json`), com `NOTICE.md` no branch 04 declarando o share-alike.
4. `.claude/agents/*.md` (4 `mlflow-*` no 05, 4 `hub-*` no 06): publicados sanitizados.
5. `research/model_hub/tests/test_prospective.py` (branch 07): asserção ajustada em 1 linha (`startswith("congelado em ") and "PROVISORIO" not in status`), pois o HEAD de origem já falhava.
6. Evidências grandes não duplicadas (`preservation-before.json` x2, `package-index.json`, ~9 MB): MANTIDAS.
7. Textos dos planos do piloto de mídia (Riddell/NFL.com/ESPN): MANTIDOS como histórico textual; catálogo, fontes e verificadores removidos.
