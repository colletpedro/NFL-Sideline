# NFL Sideline Model Lab: a case study in honest ML engineering

Live site: https://nfl-sideline.vercel.app/models

## TL;DR

1. Six models trained on public NFL data (nflverse): expected points, team ratings, pre-game win probability, expected field goal, fourth-down conversion and in-game win probability, plus a hand-written decision layer on top of some of them. Sections 3 to 7 detail the first five; the sixth (added 2026-12-07, frozen before week 16) is summarized in the table below and in `docs/plans/model-hub-v1/cards/wp_ingame.md`.
2. The point of the project is the process: content-addressed data, a feature store with leakage tests, a walk-forward harness that forces baselines, selection rules written before the test, and models served as JSON with no pickle.
3. Each model was frozen in a registry before the games it is graded on were played, and is evaluated in public, week by week, with game-clustered bootstrap intervals.
4. Early prospective samples are small or empty (16 games for three models, none yet for field goals and fourth downs), and the page says so. None of this is betting advice.
5. The deep dive: the fourth-down reality check caught a one-point error in my own design formula, which I fixed as a definition before freezing, keeping the old variant as a sensitivity run.

## 1. The problem and the constraints

I wanted a portfolio piece that shows ML engineering, not a leaderboard screenshot. Three constraints shaped it.

- **Public data only.** All data comes from nflverse through `nflreadpy`: play-by-play and schedules, 2011 to the current season. The acquisition pulls 16 seasons (2011-2026) in 39.7 seconds [S4].
- **One person.** There is no review team, so the guardrails had to be mechanical: tests, hashes, refusals in code, and decisions written down before results (DECISIONS.md has 18 numbered entries, H-D1 to H-D18) [S2, S3].
- **No model server.** Production is a static site on Vercel that reads JSON files only. Models run offline, and a publisher writes their results to `web-ui/public/data/models/` [S7, S8]. That forced a clean split between training, serving and publication.

The scope rule I set early: the system matters as much as any single model, so every model goes through the same path [S1].

## 2. Architecture

```
nflverse (nflreadpy)
   |
   v
acquire.py        content-addressed Parquet cache (sha256 file names, never overwritten)
   |              manifest written only after every file validates
   v
features.py       feature store, build_id = sha256(acquisition_id, code hash, params)
   |              plays / games / team_game / team_asof (as-of features)
   v
backtest.py       walk-forward splits as data, mandatory baselines,
   |              rule fixed before the run, parent + child runs in MLflow
   v
register.py       MLflow Model Registry, alias "champion",
   |              pyfunc from code + params.json + params.sha256, no pickle
   v
prospective.py    freeze.json (version, params hash, cutoff) -> graded only on later games
   |
   v
publish.py        static JSON contract (schemaVersion 1) -> web-ui/public/data/models/
   |
   v
static site       /models and /models/:key on Vercel, GET-only
```

Sources: [S1, S4, S5, S6, S7, S8].

A few design choices are worth explaining.

**Content-addressed acquisition (H-D10).** Raw files live at `raw/{pbp,schedules}/season=YYYY/<sha256>.parquet` and are never overwritten. A code review found that a refresh could invalidate older acquisitions and that a failure halfway left an inconsistent manifest. Now the manifest is written last, and an old manifest still rebuilds after a refresh that changes the data. A refresh that shrinks a table by more than 1% fails unless I pass `--allow-shrink` [S3, S4].

**Reproducible builds.** `build_id` hashes the acquisition, the feature code and the parameters. The build is byte-reproducible, and a test checks that two builds in different homes match [S4, S9].

**One harness for every model.** A model implements `fit`, `predict` and `params`. Splits are declared as data. The harness fingerprints the data and the model code, so an edit to either re-runs the backtest rather than silently reusing old metrics (H-D11) [S3].

**Serving without pickle (H-D5).** Models persist as parameters in JSON plus a pyfunc defined in code. A test fails if any `.pkl`, `.pickle`, `.joblib` or `.cloudpickle` file appears in a registered model. Another test edits `params.json` after registration and confirms the load is refused because the sha256 no longer matches [S5, S9].

## 3. The models

All metrics are pooled over the walk-forward test (2018 to 2026 so far): predictions from all splits are concatenated and the metric is computed once. The nflverse and market rows are references outside the selection rule, not opponents I claim to beat.

| Model | Question | Target | Champion | Best baseline | Backtest metric (lower is better) |
|---|---|---|---|---|---|
| EP (`hub-ep`) | How many points is this drive worth? | Next score in the half, 7 classes | `logit_hinge_hl4` | `freq_field_down` | log loss 1.2822 vs 1.4265; nflverse reference 1.2678 |
| Ratings (`hub-ratings`) | How many points better is each team? | Home margin | `elo` | `hfa` | RMSE 13.077 vs 14.232; closing spread 12.696 |
| WP pre-game (`hub-wp-pregame`) | Who wins before kickoff? | Home win (ties out) | `logit_combo` | `home_rate` | log loss 0.6334 vs 0.6907; closing market 0.6089 |
| Expected FG (`hub-fg`) | Will an average kicker make this kick? | Kick made | `logit_hinge` | `distance_logit` | log loss 0.3680 vs 0.3694 |
| Fourth-down conversion (`hub-fourth`) | Will this attempt convert? | Converted | `gbm_ctx_3rd` | `ydstogo_table` | log loss 0.6392 vs 0.6454 |

| In-game WP (`hub-wp-ingame`) | Mid-game, who wins? | Home win, per play | `logit_state` | `formula_prior` | log loss 0.4616 vs 0.5027; nflverse `wp` (no betting line) 0.4837, nflverse `vegas_wp` (with line) 0.4446 |

Sources: [S10 to S14], `docs/plans/model-hub-v1/cards/wp_ingame.md` and the published JSON [S15]. The in-game model beats the nflverse model that has no betting line and loses to the one that does; its test has 349,407 plays and it has no prospective games yet (cutoff 2026-12-25). Test sizes are 350,829 plays (EP), 2,390 games (ratings), 2,381 games (WP), 9,368 kicks (FG) and 6,554 fourth-down attempts (fourth).

Three honest readings of that table.

- Beating a baseline is not beating the market. The closing spread and closing moneyline are better than my models, and I keep them as references so the gap stays visible. I never use them as features (H-D12), because a model fed the market becomes a copy of it.
- Some gains are tiny. In the FG model the winner beats a plain distance line by about 0.0014 log loss. The candidates that added weather, roof, surface and game state had better calibration error (ECE 0.011 vs 0.019) but lost on the pre-declared rule, so the simpler curve won [S11, S15].
- In WP, the five candidates sit within about 0.003 log loss of each other. A bootstrap by week showed the gap between my selected model and an unfitted Elo-to-probability conversion includes zero. The card says so: in practice plain Elo is equivalent [S14].

## 4. Guarding against leakage

Temporal leakage is the failure mode that makes sports models look good for the wrong reason. The repository treats it as a critical defect (GUARDRAILS) [S2]. The defenses are layered.

- **As-of features.** `team_asof` holds each team's form before each game, built only from games with an earlier kickoff. A test changes the EPA and the score of one game, rebuilds, and asserts that no `team_asof` row at or before that kickoff changes while later rows do [S9: `test_no_leakage_when_a_game_changes`].
- **Online Elo.** The pre-game Elo is computed in kickoff order. A test checks that changing game X does not alter features for any game with kickoff at or before X [S3, CHECKPOINTS H7].
- **Splits as data, validated before training.** Every split is checked so that training data is strictly earlier than test data, by both (season, week) and `kickoff_utc`. A leaking split is refused before any model trains, and nothing is written to MLflow. Overlapping test splits are also refused [S9: `test_leaked_split_is_refused_before_training`, `test_leak_detected_by_kickoff_even_if_week_order_is_ok`].
- **Season splits for plays, weekly splits for games.** Play-level models (EP, FG, fourth) train on all seasons before the test season. Game-level models (ratings, WP) use 184 weekly splits, one per week from 2018 week 1 to 2026 week 11, because that is how they would be used in practice (H-D13). Games on the same week do not train each other, including Thursday before Sunday [S3, S12].
- **Hyperparameters from a pilot, not the test.** Elo and ridge settings were fixed on a 2013-2017 walk-forward pilot. A test proves that results from 2018 on cannot change the pilot output. Even so, the review found that only k = 0.07 matched the pilot optimum, and the card says that [S3, S12].
- **A bug the tests caught.** Schedules used historical team codes (OAK, SD, STL) while play-by-play used current ones, which inverted 160 `team_game` rows. It was fixed with a single alias table (H-D9) and now a build fails if any row has a team outside its game [S3, S4].
- **Test volume.** The hub has 274 test functions across 18 test modules, some parametrized; real-data tests skip when the local cache is absent [S9].

## 5. Honest evaluation

**The rule comes before the test.** For each model, the selection rule is a fixed string stored on the parent MLflow run: minimum pooled primary metric among candidates, and it must beat the best baseline by more than zero. The registry refuses to register a model that did not beat its baselines, and a test covers that refusal [S9: `test_refuses_model_that_did_not_beat_baselines`].

**Where I broke my own rule, and said so.** The EP recency-weighted candidates (`hl2`, `hl4`) were created after I saw the bias of the first EP in 2018-2026, and the same test then chose among them. The log-loss gain was 1.2830 to 1.2827, about 0.0003, which is the size of the noise. The model card states this as "choice made looking at the test" and says the clean evaluation is prospective [S10, S3 H-D15].

**Prospective freeze (H-D15).** The champion of each model is recorded in `prospective/freeze.json` with its version, `params_sha256` and a cutoff. Freezing is refused if data past the cutoff already exists, and a changed champion is refused at evaluation time [S16, S9]. Cutoffs:

- EP, ratings, WP: 2026-11-25T00:00:00Z, before the first kickoff of week 12.
- Expected FG: 2026-12-04T00:00:00Z (H-D16). It was designed after the first cutoff, so using the global one would have let "prospective" data leak into the design.
- Fourth down: 2026-12-18T00:00:00Z (H-D17), before week 15.

**Intervals that respect the data.** The published prospective intervals come from a paired bootstrap that resamples games, not plays, with replacement (2,000 resamples). Plays within a game and drive are correlated, so a play-level interval would be too tight [S7, S15].

**What the prospective numbers say today.** Almost nothing, and the site shows it.

| Model | n | Metric | Model | Reference | 95% interval of the difference |
|---|---|---|---|---|---|
| WP | 16 games | log loss | 0.602 | market 0.621 | -0.018 (-0.117 to 0.093) |
| Ratings | 16 games | RMSE | 11.36 | spread 11.41 | -0.055 (-1.47 to 1.78) |
| EP | 2,312 plays in 16 games | log loss | 1.318 | nflverse 1.308 | +0.010 (-0.005 to 0.025) |
| Expected FG | 0 kicks | none yet | none | none | none |
| Fourth down | 0 attempts | none yet | none | none | none |

Source: [S15]. Every interval crosses zero. In the backtest of 2,381 games the market was better than my WP model, so I do not read 16 games as a win. The 2,312 EP plays come from only 16 games.

**Reality check without a counterfactual.** For the decision layer, I cannot observe what would have happened after the option a team did not pick. What I can do is compare the value the layer predicted for the option the team did choose with the points that actually followed. That is a calibration check of the layer, not proof that its recommendations win. Section 6 shows what it caught.

## 6. Deep dive: fourth-down decisions

The question: on fourth down, should a team go for it, kick a field goal or punt, and how many expected points did it leave on the table? This is the first product in the lab that combines models.

```
situation --+-- hub-fourth (trained)   P(convert | situation)
            +-- hub-fg (frozen)        P(make the kick | distance, weather)
            +-- hub-ep (frozen)        value of each resulting field position
            +-- frozen tables          net punt, yards past the marker
                        |
                        v
        V_go, V_fg, V_punt -> recommendation, margin, points left on the table
```

**Design first, approved before any training (H-D17).** `fourth-down-design.md` fixed the candidates, baselines, GBM hyperparameters, the selection rule, the cutoff and the validation plan before a model was fit. The data it measured: 9,946 conversion attempts converted 51.8% of the time, from 66% at one yard to 20% at 11 or more [S6].

**A trained model plus a deterministic layer.**
- The trained part is conversion. Candidates: a distance-only logistic, a logistic with game state and team form, the same trained on third and fourth downs, and a gradient-boosted model. The 110,556 third downs are 11 times more data about "does the play gain X yards", so they are used for training only. I added `Task.score_column` to the harness so those rows train a model and never enter the test or the metrics. A test makes sure the task dictionary for the other models did not change [S6, S9].
- The decision layer learns nothing. It is the rules of the game written by hand, using the frozen EP and FG champions and measured tables for punts, yards past the marker and kickoff starts. It carries hand-computed tests such as fourth-and-1 at midfield going for it, and a made kick being a score [S6, S9].

**Gradient boosting without pickle.** ADR-012 originally left tree models out until a pickle-free format existed [S5]. For `gbm_ctx_3rd` (300 trees, learning rate 0.05, 15 leaves, 100 samples per leaf, fixed in the design), the trees of scikit-learn's `HistGradientBoostingClassifier` are exported to JSON (nodes, thresholds, leaves, binning) and evaluated in plain numpy. A test requires the pyfunc to match scikit-learn within 1e-9 on rows it has not seen, and the equivalence is checked again at every fit. The card reports a maximum difference of 0.0 on the 120,065 rows of the final fit [S6, S9, S13]. The design also said that if the GBM lost, the exporter would stay tested and a logistic would be champion. It won on the rule: 0.6392 vs 0.6454 for the best baseline, with a better-calibrated curve (ECE 0.012) [S13].

**H-D18: the check that caught my own formula.** My first design discounted the opponent's next drive only on branches that score: a touchdown was worth 7 minus the expected points of the kickoff that follows, a made field goal 3 minus the same. But the EP model looks one score ahead, so after a made field goal the next score is that field goal. Discounting the next drive only on scoring branches mixes two definitions.

The reality check exposed it. The predicted value of choosing a field goal sat 0.97 points below what actually followed (95% interval 0.91 to 1.03), while go-for-it and punt already matched. I did not fit anything to the data. I changed the definition: a touchdown is 7 and a made field goal is 3, the unit EP uses everywhere. Then, over 2018-2026 fourth downs, the bias per option was [S2 H-D18, S6, S15]:

| Option | n | Bias (realized minus predicted) | 95% interval |
|---|---|---|---|
| Go for it | 3,972 | -0.113 | -0.289 to 0.058 |
| Field goal | 6,846 | +0.009 | -0.050 to 0.069 |
| Punt | 16,004 | -0.028 | -0.088 to 0.027 |

All three intervals contain zero. A negative bias means the layer predicted slightly more than what followed (for going for it, 1.944 predicted against 1.831 realized), so the layer may be a little optimistic about going for it, but the data cannot separate that from zero. The old formula stays in the output as a sensitivity run (`v_*_net`, `recommended_net`). It changes 11.4% of recommendations, almost all from field goal to go for it [S15].

Two caveats I put in the write-up rather than leave for a reader to find:
1. I made the correction after seeing the check on the design-phase data, so the check is not blind. The clean evidence is the prospective sample, which starts at the 2026-12-18 cutoff and is empty today.
2. The EP and FG champions were fit on seasons that overlap this test; only the conversion model and the transition tables are refit season by season [S15].

Everything was frozen before the cutoff: `hub-fourth` v1 and the transition tables (`fourth_tables.json`, with a tamper-detection test) [S2, S16, S9].

**What the layer shows, descriptively.** Teams went for it on 26.4% of fourth downs in 2018 and 49.3% in 2025. The share of calls that agree with the layer rose from 61% to 69%, and points left per play fell from 0.281 to 0.186. Those are the layer's own estimates, and calls within 0.5 points of each other count as close, not misses. Plays with under 10 minutes left in the fourth quarter and overtime are excluded from every total, because EP ignores the score [S15].

## 7. What did not work, and limitations

- **Expected FG underpredicts long kicks since 2020.** The frozen curve is 2 to 4 percentage points too low, mostly from 50 yards out, because kickers keep improving while the curve does not follow (the JSON says so). In the 55-59 yard bin the model says 57.1% and the actual rate is 62.5% (n = 541); at 60-64 it says 33.1% against 42.5% (n = 80) [S15]. I kept `season` linear and did not patch the model after seeing this.
- **Weather features did not earn their place.** They lowered ECE but not log loss, so the simple distance curve is the champion. Weather is also per game, not per kick, and in 2026 the numeric temperature is missing in about two thirds of outdoor games [S11].
- **EP has a level bias.** Scoring per play drifted from about 1.58 (2011) to about 2.10 (2026). The unweighted model sits +0.079 below reality; the champion cuts that to +0.049 [S10]. EP also ignores the score and has a 0.3-point discontinuity at the goal-to-go line, documented but not smoothed.
- **WP overrates the home team by about 2.5 percentage points** since 2018, and it does not see injuries, the starting quarterback or weather. Gaps against the market above 10 points are labeled "likely information the model lacks", never as an edge [S2, S14].
- **Selection bias in fourth downs.** Teams go for it when they expect to convert, so the model estimates the chance given an attempt. Where almost nobody tries, it rests on little data [S13].
- **Small and empty prospective samples.** See Section 5. Expected FG and fourth down have no graded games yet.
- **Unfair reference.** The nflverse comparison models may have trained on my test seasons, so I treat them as a ceiling, not a fair opponent [S10].
- **Manual operations.** Publishing is a manual command and review step; numbers on the site age until the next run, and the site shows the week of the data [S5, S8].

## 8. What I would do next

- **In-game win probability.** EP ignores the score, which is why late-game fourth downs are excluded. A win-probability model inside the game would let the decision layer cover them, and it would reuse the same harness, freeze and publish path.
- **Weekly automation.** Today the weekly loop is manual: `acquire --season 2026`, `build`, `prospective <model>`, `publish`, review the diff and commit [S3 CHECKPOINTS, S5]. I would schedule it in CI with the freeze check as a gate, while keeping a human review of the published diff.
- **Grade the fourth-down layer when data arrives.** Weeks 15 to 18 and the playoffs give only a few hundred attempts, so the check will stay small this season and continue in 2027 [S6].
- **Player-level models and drift monitoring** are on the parked list in the original plan [S1].

## 9. Sources

All paths are relative to the repository root.

- [S1] `docs/plans/model-hub-v1/PLAN.md`: goals, phases, conventions, scope rule.
- [S2] `docs/plans/model-hub-v1/GUARDRAILS.md`: leakage rule, no-pickle rule, publication wording rules, H-D15 cutoff rule.
- [S3] `docs/plans/model-hub-v1/DECISIONS.md` (H-D1 to H-D18, including H-D5, H-D9, H-D10, H-D11, H-D12, H-D13, H-D15, H-D16, H-D17, H-D18) and `docs/plans/model-hub-v1/CHECKPOINTS.md` (acquisition timing, pilot results, review findings, prospective week 12).
- [S4] `research/model_hub/acquire.py`, `research/model_hub/features.py`, `research/model_hub/README.md`.
- [S5] `docs/adr/012-model-hub-foundation.md`, `docs/adr/013-model-hub-publication.md`, `research/model_hub/register.py`.
- [S6] `docs/plans/model-hub-v1/fourth-down-design.md`, `research/model_hub/models/fourth.py`, `research/model_hub/models/fourth_decision.py`, `research/model_hub/model_code/fourth_pyfunc.py`, `research/model_hub/prospective/fourth_tables.json`.
- [S7] `research/model_hub/publish.py` (game-clustered bootstrap), `research/model_hub/prospective.py`.
- [S8] `docs/model-hub-contract.md`, `AGENTS.md`.
- [S9] Tests in `research/model_hub/tests/`: `test_features.py`, `test_backtest.py`, `test_register.py`, `test_fourth.py`, `test_fourth_decision.py`, `test_prospective.py`. Count from `grep -c "^def test"` over `research/model_hub/tests/*.py`: 274 functions, 18 test modules.
- [S10] `docs/plans/model-hub-v1/cards/ep.md`.
- [S11] `docs/plans/model-hub-v1/cards/fg.md`.
- [S12] `docs/plans/model-hub-v1/cards/ratings.md`.
- [S13] `docs/plans/model-hub-v1/cards/fourth.md`.
- [S14] `docs/plans/model-hub-v1/cards/wp_pregame.md`.
- [S15] Published results, generated 2026-12-07 with data through week 12 of 2026: `web-ui/public/data/models/index.json`, `ep.json`, `fg.json`, `ratings.json`, `wp_pregame.json`, `fourth.json` (backtest, prospective, `reality`, `trend`, `sensitivity`, limitations).
- [S16] `research/model_hub/prospective/freeze.json`.
