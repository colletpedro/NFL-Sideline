# NFL Sideline

Six NFL models trained on public data, backtested walk-forward, frozen before the games they are graded on, and published as static JSON with their honest results.

> The project's internal documents (`Spec.md`, `docs/`, plans, ADRs) are written in Portuguese. This README and the case study are in English.

- Live site: https://nfl-sideline.vercel.app/
- Model Lab (all six models): https://nfl-sideline.vercel.app/models
- Case study: [on the site](https://nfl-sideline.vercel.app/models/about) · [full text](docs/portfolio/model-lab-case-study.md)
- Model cards: [docs/plans/model-hub-v1/cards/](docs/plans/model-hub-v1/cards/)

The repository started as a tactical NFL matchup dashboard (ETL, Spring API, React). That product is still here and still deployed, but the center of the project is now the **Model Lab** in [`research/model_hub/`](research/model_hub/): a small ML platform that treats evaluation honesty as the main feature. Nothing here is betting advice; no model claims an edge over the market.

## At a glance

Counts as of 2026-12-08, from the commands shown.

| What | Number | How to check |
|---|---|---|
| Models in the Model Lab | 6 | `web-ui/public/data/models/index.json` |
| Walk-forward test period | 2018 to 2026 (nflverse data from 2011) | [model cards](docs/plans/model-hub-v1/cards/) |
| Backtest sizes | 350,829 plays (EP), 349,407 plays (in-game WP), 2,381 games (pre-game WP), 2,390 games (ratings), 9,368 kicks, 6,554 fourth-down attempts | `index.json` and per-model JSON `backtest.rows[].n` |
| Pre-registered decisions | 19 (H-D1 to H-D19) | [DECISIONS.md](docs/plans/model-hub-v1/DECISIONS.md) |
| Model Lab tests (offline, synthetic data) | 346 collected | `cd research/model_hub && python -m pytest --collect-only -q` |
| Web UI tests | 404 tests in 50 files | `cd web-ui && npx vitest list` |
| Prospective sample so far | 30 games (weeks 12–13, 2026) for three models, 14 games for expected field goal; none yet for the other two | `web-ui/public/data/models/*.json` |

The prospective samples are small and every interval published so far includes zero. The site says so on every model page.

## The six models

Metrics are pooled over the walk-forward test (2018 to 2026), lower is better. "Reference" rows (nflverse models, closing market) sit outside the pre-declared selection rule: they are ceilings to compare against, not opponents the model claims to beat. Source: `web-ui/public/data/models/*.json`.

| Model | Question | Champion | Backtest vs best baseline | Reference | Page | Card |
|---|---|---|---|---|---|---|
| Pre-game win probability | Before kickoff, how likely is the home team to win? | `logit_combo` | log loss 0.6334 vs 0.6907 (home rate) | closing market 0.6089 (better than the model) | [/models/wp_pregame](https://nfl-sideline.vercel.app/models/wp_pregame) | [card](docs/plans/model-hub-v1/cards/wp_pregame.md) |
| Team ratings | How many points better is each team? | `elo` | margin RMSE 13.08 vs 14.23 (home-field only) | closing spread 12.70 (better than the model) | [/models/ratings](https://nfl-sideline.vercel.app/models/ratings) | [card](docs/plans/model-hub-v1/cards/ratings.md) |
| Expected points | How many points is the drive worth from here? | `logit_hinge_hl4` | log loss 1.2822 vs 1.4265 (frequency by field position and down) | nflverse EP 1.2678 (better than the model) | [/models/ep](https://nfl-sideline.vercel.app/models/ep) | [card](docs/plans/model-hub-v1/cards/ep.md) |
| Expected field goal | How likely is an average kicker to make this kick? | `logit_hinge` | log loss 0.3680 vs 0.3694 (distance only) | none | [/models/fg](https://nfl-sideline.vercel.app/models/fg) | [card](docs/plans/model-hub-v1/cards/fg.md) |
| Fourth-down conversion (plus a hand-written go / kick / punt layer) | Will this attempt convert, and which option is worth more? | `gbm_ctx_3rd` (trees exported to JSON) | log loss 0.6392 vs 0.6454 (yards-to-go table) | none | [/models/fourth](https://nfl-sideline.vercel.app/models/fourth) | [card](docs/plans/model-hub-v1/cards/fourth.md) |
| In-game win probability | Mid-game, how likely is the team with the ball to win? | `logit_state` | log loss 0.4616 vs 0.5027 (score/clock formula plus pre-game chance) | nflverse `wp` (no betting line) 0.4837: the model is better. nflverse `vegas_wp` (uses the betting line) 0.4446: **the model loses** | [/models/wp_ingame](https://nfl-sideline.vercel.app/models/wp_ingame) | [card](docs/plans/model-hub-v1/cards/wp_ingame.md) |

Two things worth reading before trusting any row:

- Beating a baseline is not beating the market. In both game-level models the closing market is better than the model, and the market is never used as a feature (decision H-D12).
- Prospective status (frozen champion graded only on games after its cutoff), through week 13: pre-game WP, ratings and EP have 30 games and expected field goal has 14. Pre-game WP, ratings and expected field goal are level with their references (intervals include zero); EP is slightly worse than nflverse's EP so far (+0.015 log loss, interval excludes zero). Fourth down (cutoff 2026-12-18) and in-game WP (2026-12-25) have no graded games yet.

The [case study](docs/portfolio/model-lab-case-study.md) walks through the process and one failure in detail: the fourth-down reality check caught a one-point error in the author's own value formula, which was fixed as a definition before freezing.

## How it works

```mermaid
flowchart LR
  A[nflverse via nflreadpy] --> B[Hash-addressed acquisition<br/>raw Parquet, manifest written last]
  B --> C[Feature store<br/>build_id = hash of data + code + params]
  C --> D[Walk-forward backtest<br/>splits as data, mandatory baselines,<br/>rule fixed before the run]
  D --> E[MLflow registry<br/>champion alias, pyfunc from JSON params, no pickle]
  E --> F[Freeze<br/>version + params hash + cutoff]
  F --> G[Weekly prospective evaluation<br/>only games after the cutoff]
  G --> H[publish.py<br/>JSON contract, schemaVersion 1]
  H --> I[Static site on Vercel<br/>reads /data/models only]
```

Run weekly by one command (`cli.py refresh`, see the [runbook](docs/runbooks/model-hub-weekly.md)); publishing the JSON to the site stays a manual commit.

The original product, in short:

```mermaid
flowchart LR
  N[nflverse] --> P[Parquet] --> ETL[Python ETL<br/>Polars, psycopg2] --> DB[(Supabase PostgreSQL)]
  DB --> API[Spring Boot API<br/>local, optional Gemini]
  DB --> X[Java batch exporter] --> S[web-ui/public/data/*.json]
  S --> W[React + Vite static site]
```

It produces a matchup dashboard (market probabilities with vig removed, weekly efficiency metrics, reviewed written analyses). Production reads only the committed JSON snapshots; there is no backend in the public path. The Model Lab shares the same site but not the database.

## Engineering practices

Each claim links to where it can be checked.

| Practice | Where |
|---|---|
| Walk-forward backtesting with mandatory baselines and a selection rule stored before the run; the registry refuses a model that did not beat its baselines | [`backtest.py`](research/model_hub/backtest.py), [`register.py`](research/model_hub/register.py), `test_backtest.py`, `test_register.py` |
| Data leakage defenses: as-of features, splits validated as strictly earlier than the test (by week and by kickoff time), leaking splits refused before training | [`features.py`](research/model_hub/features.py), `test_features.py`, `test_backtest.py`, case study section 4 |
| Reproducibility: content-addressed raw data, `build_id` from data, code and parameters, byte-reproducible builds | [`acquire.py`](research/model_hub/acquire.py), [`research/model_hub/README.md`](research/model_hub/README.md), `test_acquire.py` |
| Experiment tracking and model registry with MLflow (pinned 3.17.2), champion alias | [`register.py`](research/model_hub/register.py), [ADR-011](docs/adr/011-local-mlflow-tracking.md), [ADR-012](docs/adr/012-model-hub-foundation.md) |
| No pickle: models are JSON parameters plus code, params hash checked on load; tree ensembles exported to JSON and checked against scikit-learn | [`model_code/`](research/model_hub/model_code/), `test_register.py`, `test_fourth.py` |
| Prospective evaluation: champion frozen with a cutoff, a changed champion is refused, game-clustered bootstrap intervals | [`prospective.py`](research/model_hub/prospective.py), [`prospective/freeze.json`](research/model_hub/prospective/freeze.json), `test_prospective.py` |
| Calibration reported next to log loss (ECE, calibration by band) | per-model JSON `backtest`, [model cards](docs/plans/model-hub-v1/cards/) |
| Model cards generated from the registered runs | [`card.py`](research/model_hub/card.py), [cards](docs/plans/model-hub-v1/cards/) |
| Versioned public data contract, validated by the client | [model-hub-contract.md](docs/model-hub-contract.md), [ADR-013](docs/adr/013-model-hub-publication.md), `test_publish.py`, `web-ui/src/services/modelHub.ts` |
| Decisions written down with dates, including where the author broke their own rule | [DECISIONS.md](docs/plans/model-hub-v1/DECISIONS.md), [GUARDRAILS.md](docs/plans/model-hub-v1/GUARDRAILS.md) |
| Operations runbook with failure cases and "never refreeze after the cutoff" | [model-hub-weekly.md](docs/runbooks/model-hub-weekly.md) |
| CI: Model Lab tests on synthetic data, web UI tests, ETL tests | [`.github/workflows/`](.github/workflows/) |

## Run it locally

Python 3.11+, Node 18+. The Model Lab tests need no network, database or API key.

```bash
# Model Lab: environment and tests (offline, synthetic data)
python3.11 -m venv research/model_hub/.venv
research/model_hub/.venv/bin/pip install -r research/model_hub/requirements.lock
research/model_hub/.venv/bin/python -m pytest research/model_hub -q

# Web UI: tests and dev server (the Model Lab pages read the committed JSON)
npm --prefix web-ui ci
npm --prefix web-ui test
npm --prefix web-ui run dev        # http://localhost:5173/models
```

Reproducing the models themselves needs the nflverse data (network, one time) and takes a few minutes per model. From `research/model_hub`, see [its README](research/model_hub/README.md) for each step:

```bash
.venv/bin/python cli.py acquire      # only step that uses the network
.venv/bin/python cli.py build        # feature store
.venv/bin/python cli.py backtest ep  # also: ratings, wp_pregame, fg, fourth, wp_ingame
.venv/bin/python cli.py register ep
```

Weekly refresh of the published numbers (dry run first):

```bash
research/model_hub/.venv/bin/python research/model_hub/cli.py refresh --check --out web-ui/public/data/models
```

The original product (ETL, Spring API, snapshot export) needs Java 21, Maven, a Supabase PostgreSQL and a `.env` copied from `.env.example`. Its commands are in [AGENTS.md](AGENTS.md), for example:

```bash
python3.11 -m venv etl-pipeline/.venv && source etl-pipeline/.venv/bin/activate
pip install -e "etl-pipeline[test]" && python -m pytest etl-pipeline
(cd core-api && mvn -o clean verify)
```

## Repository layout

```text
research/model_hub/    Model Lab: acquisition, features, backtest, registry, freeze, publish, tests
research/              older QB-risk research labs (separate from the six models)
web-ui/                React 18 + Vite site; /models reads web-ui/public/data/models
etl-pipeline/          Python ETL for the matchup product
core-api/              Spring Boot API and snapshot exporter for the matchup product
supabase/              versioned database schema
docs/                  specs, contracts, ADRs, runbooks, plans, case study (Portuguese except the case study)
```

## Limitations and what's next

- The prospective evidence is thin: 30 games for three models, 14 for expected field goal, none yet for the other two. The backtest is the main evidence today, and part of it was chosen looking at the test seasons in one case (the EP recency weights; the model card says so).
- The market beats both game-level models (pre-game WP and ratings), and nflverse's `vegas_wp` beats the in-game model. This is a study of method and calibration, not of beating the market.
- Known biases are published, not patched: expected field goal underpredicts long kicks since 2020, expected points has a level bias, pre-game WP overrates the home team by about 2.5 points.
- The fourth-down layer is a descriptive tool. Its reality check cannot observe the option a team did not choose.
- Publishing is manual (a commit after reviewing the diff); the weekly refresh command exists but is not scheduled in CI. In-game WP and fourth-down grading will only have a few weeks of 2026 data.
- No player-level models, injury or quarterback information, or drift monitoring yet.

Details: [case study, sections 7 and 8](docs/portfolio/model-lab-case-study.md).

## License

[MIT](LICENSE). Data comes from nflverse; see [NOTICE.md](NOTICE.md).
