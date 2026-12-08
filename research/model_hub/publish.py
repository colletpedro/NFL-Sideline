"""Exporter público do hub de modelos (ADR-013): grava `index.json`, `wp_pregame.json`, `ratings.json`, `ep.json`,
`fg.json`, `fourth.json` e `wp_ingame.json` (mais `fourth_games/<ano>.json`, que não é um modelo).

Contrato: `docs/model-hub-contract.md` (`contract: "model-hub"`, `schemaVersion: 1`, independente dos snapshots).
Lê só o feature store, os champions e o backtest de origem de cada champion no MLflow local; sem rede, banco ou Gemini.
Textos públicos em inglês (o site é em inglês). Escrita atômica: diretório irmão temporário + troca; se só o
`generatedAt` mudaria, os arquivos ficam intocados.

Regras públicas (GUARDRAILS do hub): modelo − mercado nunca é edge/vantagem/valor e sai sempre com `MARKET_NOTICE`;
sem probabilidade justa válida o mercado é `null`; nada de caminhos locais, IDs de execução do MLflow ou segredos.

    cli.py publish --out web-ui/public/data/models [--build ID]
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from mlflow import MlflowClient

import hubtrack
import prospective as PR

SCHEMA_VERSION = 1
CONTRACT = "model-hub"
FILES = ("index.json", "wp_pregame.json", "ratings.json", "ep.json", "fg.json", "fourth.json", "wp_ingame.json")
# Um arquivo por temporada em `fourth_games/<ano>.json` (JSON compacto); as temporadas saem de `index.json`.
GAMES_DIR = "fourth_games"
MODEL_ORDER = ("wp_pregame", "ratings", "ep", "fg", "fourth", "wp_ingame")
# Intervalo pareado da manchete de cada modelo: chave em `prospective` com o mesmo par modelo x referência do
# `headline`. Modelo novo sem entrada aqui publica `pairedInterval: null` (o site mostra "sem jogos comparáveis").
HEADLINE_INTERVAL = {"wp_pregame": "vsMarket", "ratings": "vsMarket", "ep": "vsNflverse", "fg": "vsNflverse",
                     "fourth": "vsTable", "wp_ingame": "vsNflverse"}
# Unidade e dígitos da métrica do `headline` (o intervalo e os números do cartão usam a mesma escala).
METRIC_DISPLAY = {"logLoss": ("log loss", 3), "rmse": ("pts RMSE", 2)}
BOOTSTRAP_B = 2000
BOOTSTRAP_SEED = 20261125
DIGITS = 6
HASH_PREFIX = 12
LARGE_GAP_PP = 10.0  # = models.wp_pregame.LARGE_DISAGREEMENT_PP (testado)
Z90 = 1.6448536269514722
MIN_SIGNAL_KICKS = 10  # abaixo disso o kicker não recebe rótulo (aproximação normal grosseira demais)

MARKET_NOTICE = (
    "Model minus market is not a betting edge or value. The model overrates the home team by about 2.5 percentage "
    "points (2018+) and does not see injuries, the starting quarterback, weather or late news; the closing market "
    "does. Gaps above 10 points most likely reflect information the model does not have.")
LARGE_GAP_NOTE = "Likely information the model does not have"
SMALL_SAMPLE_NOTE = ("Prospective samples are small: an interval that crosses zero means the data cannot tell the "
                     "model and the reference apart yet.")


class PublishError(RuntimeError):
    pass


# ------------------------------------------------------------------ utilidades

def _r(v, digits: int = DIGITS):
    """Arredonda para JSON estável; NaN/inf/None viram null."""
    if v is None:
        return None
    v = float(v)
    return round(v, digits) if np.isfinite(v) else None


def _iso(ts) -> str | None:
    if ts is None or pd.isna(ts):
        return None
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _short(h) -> str | None:
    return h[:HASH_PREFIX] if h else None


def cluster_bootstrap(model_loss, ref_loss, clusters, transform: str = "mean", b: int = BOOTSTRAP_B,
                      seed: int = BOOTSTRAP_SEED) -> dict:
    """IC de 95% da diferença (modelo − referência) por bootstrap pareado reamostrando CLUSTERS (jogos) com reposição.

    `model_loss`/`ref_loss`: perda por unidade (jogo ou jogada), alinhadas. `transform="mean"` compara perdas médias
    (log loss); `"sqrt"` compara a raiz da média (RMSE a partir de erros quadráticos). Negativo = modelo melhor."""
    m = np.asarray(model_loss, dtype="float64")
    r = np.asarray(ref_loss, dtype="float64")
    c = pd.Series(np.asarray(clusters)).reset_index(drop=True)
    if not (len(m) == len(r) == len(c)) or len(m) == 0:
        raise PublishError("bootstrap: tamanhos diferentes ou vazios")
    if not (np.isfinite(m).all() and np.isfinite(r).all()):
        raise PublishError("bootstrap: perda não finita")
    codes, uniq = pd.factorize(c, sort=True)
    k = len(uniq)
    sm = np.bincount(codes, weights=m, minlength=k)
    sr = np.bincount(codes, weights=r, minlength=k)
    n = np.bincount(codes, minlength=k).astype("float64")
    f = np.sqrt if transform == "sqrt" else (lambda x: x)
    point = float(f(sm.sum() / n.sum()) - f(sr.sum() / n.sum()))
    rng = np.random.default_rng(seed)
    w = rng.multinomial(k, np.full(k, 1.0 / k), size=b).astype("float64")
    nn = w @ n
    diffs = f((w @ sm) / nn) - f((w @ sr) / nn)
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return {"diff": _r(point), "lo": _r(lo), "hi": _r(hi), "resamples": b, "clusters": int(k)}


def binary_log_loss(y, p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype="float64"), 1e-15, 1 - 1e-15)
    y = np.asarray(y, dtype="float64")
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def multiclass_log_loss(y_idx, P) -> np.ndarray:
    P = np.clip(np.asarray(P, dtype="float64"), 1e-15, 1.0)
    P = P / P.sum(axis=1, keepdims=True)
    return -np.log(P[np.arange(len(P)), np.asarray(y_idx, dtype="int64")])


def weekly(frame: pd.DataFrame, cols: dict, transform: str = "mean") -> list:
    """Uma linha por (season, week): n e a métrica de cada coluna de perda em `cols` ({nome público: coluna})."""
    f = np.sqrt if transform == "sqrt" else (lambda x: x)
    rows = []
    for (s, w), g in frame.groupby(["season", "week"], sort=True):
        row = {"season": int(s), "week": int(w), "n": int(len(g))}
        for name, col in cols.items():
            v = g[col].dropna()
            row[name] = _r(f(v.mean())) if len(v) else None
        rows.append(row)
    return rows


# ------------------------------------------------------------------ MLflow

def champion_info(exp_key: str) -> tuple[object, dict]:
    """(versão do modelo, dados públicos do champion)."""
    hubtrack.configure()
    mv = MlflowClient().get_model_version_by_alias(hubtrack.experiment_name(exp_key), "champion")
    return mv, {"version": int(mv.version), "algorithm": mv.tags.get("selected_model"),
                "paramsSha256": _short(mv.tags.get("params_sha256")),
                "codeSha256": _short(mv.tags.get("model_code_sha256"))}


def _artifact_json(client: MlflowClient, run_id: str, path: str):
    """Artefato JSON do backtest; ausente ou ilegível é erro (o contrato publica esses gráficos)."""
    try:
        return json.loads(Path(client.download_artifacts(run_id, path)).read_text())
    except Exception as exc:
        raise PublishError(f"artefato {path} do backtest ausente ou ilegível: {exc}") from exc


def backtest_section(mv, metrics: list, rule: str, labels: dict) -> dict:
    """Tabela pooled do backtest de origem do champion: modelo, papel, n e métricas."""
    client = MlflowClient()
    src = mv.tags.get("source_run_id")
    if not src:
        raise PublishError("champion sem source_run_id")
    run = client.get_run(src)
    cfg = _artifact_json(client, src, "config.json")
    pooled: dict = {}
    for k, v in run.data.metrics.items():
        name, metric = k.split(".", 1)
        pooled.setdefault(name, {})[metric] = v
    selected = run.data.tags.get("selected_model")
    rank = {"candidate": 0, "reference": 1, "baseline": 2}
    rows = []
    for m in sorted(cfg["models"], key=lambda m: (rank.get(m["role"], 3), m["name"])):
        p = pooled.get(m["name"], {})
        rows.append({"model": m["name"], "label": labels.get(m["name"]), "role": m["role"],
                     "selected": m["name"] == selected, "n": int(p.get("n", 0)),
                     "metrics": {k: _r(p.get(k)) for k in metrics}})
    seasons = sorted({int(s["test"][0]) if s["test_kind"] != "seasons" else int(t)
                      for s in cfg["splits"] for t in ([s["test"][0]] if s["test_kind"] != "seasons" else s["test"])})
    return {"testSeasons": [seasons[0], seasons[-1]], "splits": len(cfg["splits"]), "selectionRule": rule,
            "selected": selected, "beatsBaselines": run.data.tags.get("beats_baselines") == "true",
            "dataSha256": _short(run.data.tags.get("data_id")), "metrics": metrics, "rows": rows}


def by_season(mv, models: dict, metric: str) -> list:
    """Métrica por temporada (`by_season.json`) de cada modelo em `models` ({nome do artefato: chave pública})."""
    client = MlflowClient()
    src = mv.tags["source_run_id"]
    out: dict = {}
    for name, key in models.items():
        d = _artifact_json(client, src, f"extras/{name}/by_season.json")
        for row in d["rows"]:
            out.setdefault(int(row["season"]), {"season": int(row["season"])})[key] = _r(row.get(metric))
    return [out[s] for s in sorted(out)]


def calibration(mv, models: dict, artifact: str) -> dict:
    """Curvas de calibração (decis) do backtest: {chave pública: [{pred, actual, n}]}."""
    client = MlflowClient()
    src = mv.tags["source_run_id"]
    out = {}
    for name, key in models.items():
        d = _artifact_json(client, src, f"extras/{name}/{artifact}")
        out[key] = [{"pred": _r(r["pred_mean"]), "actual": _r(r["actual_mean"]), "n": int(r["n"])} for r in d["rows"]]
    return out


# ------------------------------------------------------------------ WP pré-jogo

WP_LABELS = {"logit_combo": "Elo + context + team form", "logit_elo": "Elo + home field", "logit_elo_ctx": "Elo + context",
             "logit_asof": "Team form only", "elo_direct": "Elo, no fitting", "coin": "Coin flip (50%)",
             "home_rate": "Home win rate", "market": "Closing market"}


def wp_section(build_id, home) -> tuple[dict, dict]:
    from models import wp_pregame as WP
    allg, info = WP.load_games(build_id, home)
    mv, champ = champion_info(WP.EXP_KEY)
    params, _ = WP.champion_params()
    p_all = WP.predict_rows(params, allg)
    mk_all = WP.pf.market_prob(allg["home_moneyline"], allg["away_moneyline"])
    g = allg.assign(p_model=p_all, p_market=mk_all)

    post = g[g["completed"] & ~g["tie"] & PR.after_cutoff(g["kickoff_utc"]).to_numpy()].reset_index(drop=True)
    if not np.isfinite(post["p_model"]).all():
        raise PublishError("WP: jogo prospectivo sem previsão do champion")
    y = post["home_win"].to_numpy(dtype="float64")
    post["ll_model"] = binary_log_loss(y, post["p_model"])
    post["ll_coin"] = binary_log_loss(y, np.full(len(post), 0.5))
    has_mk = np.isfinite(post["p_market"].to_numpy(dtype="float64"))
    post["ll_market"] = np.where(has_mk, binary_log_loss(y, np.where(has_mk, post["p_market"], 0.5)), np.nan)
    on_mk = post[has_mk]
    hit = ((post["p_model"] > 0.5) == (y == 1)).to_numpy()
    mk_hit = ((on_mk["p_market"] > 0.5) == (on_mk["home_win"] == 1)).to_numpy()
    prospective = {
        "cutoffUtc": PR.CUTOFF_UTC, "unit": "games", "n": int(len(post)), "nWithMarket": int(has_mk.sum()),
        "metrics": {"logLoss": _r(post["ll_model"].mean()), "accuracy": _r(hit.mean()) if len(post) else None,
                    "hits": int(hit.sum())},
        "references": {"market": {"logLoss": _r(on_mk["ll_market"].mean()) if len(on_mk) else None,
                                  "modelLogLossSameGames": _r(on_mk["ll_model"].mean()) if len(on_mk) else None,
                                  "hits": int(mk_hit.sum()), "n": int(len(on_mk))},
                       "coin": {"logLoss": _r(post["ll_coin"].mean())}},
        "vsMarket": cluster_bootstrap(on_mk["ll_model"], on_mk["ll_market"], on_mk["game_id"]) if len(on_mk) else None,
        "vsCoin": cluster_bootstrap(post["ll_model"], post["ll_coin"], post["game_id"]) if len(post) else None,
        "weekly": weekly(post.assign(ll_model_mk=post["ll_model"].where(has_mk)),
                         {"model": "ll_model", "modelSameGames": "ll_model_mk", "market": "ll_market", "coin": "ll_coin"}),
        "games": [_wp_game(r) for r in post.sort_values(["kickoff_utc", "game_id"]).itertuples()],
        "note": SMALL_SAMPLE_NOTE}

    nxt = info["next_week"]
    upcoming = None
    if nxt:
        u = g[(g["season"] == nxt[0]) & (g["week"] == nxt[1]) & ~g["completed"]].sort_values(["kickoff_utc", "game_id"])
        upcoming = {"season": nxt[0], "week": nxt[1], "games": [_wp_game(r) for r in u.itertuples()]}

    detail = {"key": "wp_pregame", "name": "Pre-game win probability",
              "question": "Before kickoff, how likely is the home team to win?",
              "summary": ("A logistic regression on pre-game Elo (in points of margin, updated game by game), home field, "
                          "rest, division games and recent team form (EPA and point differential). Ties are excluded. "
                          "The fitted coefficients are frozen; the Elo and form inputs keep updating with each result, "
                          "using only games already played. The closing market is a reference, never an input."),
              "target": "Home team wins (ties excluded)", "champion": champ,
              "backtest": {**backtest_section(mv, ["log_loss", "brier", "accuracy", "auc"],
                                              "Lowest pooled log loss among candidates, required to beat the best baseline. "
                                              "Fixed before the backtest; the market is a reference outside the rule.",
                                              WP_LABELS),
                           "bySeason": by_season(mv, {params_selected(mv): "model", "market": "market", "coin": "coin"},
                                                 "log_loss"),
                           "calibration": calibration(mv, {params_selected(mv): "model", "market": "market"},
                                                      "calibration.json")},
              "prospective": prospective, "upcoming": upcoming,
              "marketNotice": MARKET_NOTICE, "largeGapThresholdPp": WP.LARGE_DISAGREEMENT_PP,
              "limitations": [
                  "The model does not see injuries, the starting quarterback, weather, travel or roster moves.",
                  "It overrates the home team by about 2.5 percentage points since 2018.",
                  "Elo starts at zero for every team in 2011; early seasons are burn-in for training.",
                  "Hyperparameters were fixed on a 2013-2017 pilot and never tuned on test data."]}
    mk = prospective["references"]["market"]
    head = {"metric": "logLoss", "label": "Log loss since the freeze", "value": mk["modelLogLossSameGames"],
            "reference": {"label": "Closing market", "value": mk["logLoss"]},
            "n": mk["n"], "unit": "games with a market line", "lowerIsBetter": True}
    return detail, head


def params_selected(mv) -> str:
    return mv.tags.get("selected_model")


def _wp_game(r) -> dict:
    pm = _r(r.p_model, 4)
    pk = _r(r.p_market, 4)
    gap = _r(100.0 * (r.p_model - r.p_market), 2) if pm is not None and pk is not None else None
    done = bool(r.completed)
    return {"gameId": r.game_id, "season": int(r.season), "week": int(r.week), "kickoffUtc": _iso(r.kickoff_utc),
            "home": r.home_team, "away": r.away_team, "neutral": bool(r.neutral),
            "homeScore": int(r.home_score) if done else None, "awayScore": int(r.away_score) if done else None,
            "homeWon": (bool(r.home_win == 1) if done and not bool(r.tie) else None),
            "pHomeModel": pm, "pHomeMarket": pk, "modelMinusMarketPp": gap,
            "largeGap": bool(gap is not None and abs(gap) > LARGE_GAP_PP)}


# ------------------------------------------------------------------ ratings

RATINGS_LABELS = {"elo": "Elo (margin points)", "ridge_decay_hl17": "Ridge, 17-week half-life",
                  "ridge_decay_hl34": "Ridge, 34-week half-life", "asof_linear": "Team form regression",
                  "hfa": "Home field only", "zero": "Pick'em (0)", "market": "Closing spread"}


def ratings_section(build_id, home) -> tuple[dict, dict]:
    import features
    from models import ratings as RT
    from models import wp_pregame as WP
    mv, champ = champion_info(RT.MODEL_KEY)
    params, _ = RT.champion_params(home)
    bdir = features.resolve_build(build_id, home)
    games = features.load_tables(bdir.name, home)["games"].to_pandas()
    games = games[games["season"] >= RT.FIRST_TRAIN_SEASON].copy()
    games["neutral"] = games["location"].eq("Neutral")
    games["completed"] = games["completed"].astype(bool) & games["result"].notna()
    pred = RT.pf.predict_frame(params, RT.pf.input_frame(games, with_season=True))["pred_margin"].to_numpy()
    g = games.assign(pred=pred)

    post = g[g["completed"] & PR.after_cutoff(g["kickoff_utc"]).to_numpy()].sort_values(["kickoff_utc", "game_id"])
    post = post.reset_index(drop=True)
    y = post["result"].to_numpy(dtype="float64")
    post["se_model"] = (y - post["pred"]) ** 2
    post["se_zero"] = y ** 2
    has_sp = post["spread_line"].notna().to_numpy()
    post["se_market"] = np.where(has_sp, (y - post["spread_line"].fillna(0)) ** 2, np.nan)
    on_sp = post[has_sp]
    hit = (np.sign(post["pred"]) == np.sign(y)) & (y != 0)
    prospective = {
        "cutoffUtc": PR.CUTOFF_UTC, "unit": "games", "n": int(len(post)), "nWithMarket": int(has_sp.sum()),
        "metrics": {"rmse": _r(np.sqrt(post["se_model"].mean())), "mae": _r((y - post["pred"]).__abs__().mean()),
                    "winnerAccuracy": _r(hit[y != 0].mean()) if (y != 0).any() else None, "hits": int(hit.sum())},
        "references": {"market": {"rmse": _r(np.sqrt(on_sp["se_market"].mean())) if len(on_sp) else None,
                                  "modelRmseSameGames": _r(np.sqrt(on_sp["se_model"].mean())) if len(on_sp) else None,
                                  "n": int(len(on_sp))},
                       "zero": {"rmse": _r(np.sqrt(post["se_zero"].mean()))}},
        "vsMarket": cluster_bootstrap(on_sp["se_model"], on_sp["se_market"], on_sp["game_id"], "sqrt") if len(on_sp) else None,
        "vsZero": cluster_bootstrap(post["se_model"], post["se_zero"], post["game_id"], "sqrt") if len(post) else None,
        "weekly": weekly(post.assign(se_model_mk=post["se_model"].where(has_sp)),
                         {"model": "se_model", "modelSameGames": "se_model_mk", "market": "se_market", "zero": "se_zero"},
                         "sqrt"),
        "games": [_rt_game(r) for r in post.itertuples()], "note": SMALL_SAMPLE_NOTE}

    # ranking: Elo online até o último jogo completo (mesma matemática e hiperparâmetros do champion) × ratings congelados
    allg, info = WP.load_games(build_id, home)
    state = info["elo_state"]
    season = int(state["last_season"])
    frozen = RT.pf.team_ratings(params, season)
    cur = g[(g["season"] == season) & g["completed"]]
    rec = {}
    for r in cur.itertuples():
        for team, m in ((r.home_team, r.result), (r.away_team, -r.result)):
            w, l, t = rec.get(team, (0, 0, 0))
            rec[team] = (w + (m > 0), l + (m < 0), t + (m == 0))
    teams = sorted(state["ratings"], key=lambda t: (-state["ratings"][t], t))
    teams = [t for t in teams if t in rec or t in frozen]
    ranking = [{"rank": i + 1, "team": t, "rating": _r(state["ratings"][t], 2),
                "ratingAtFreeze": _r(frozen.get(t), 2), "wins": rec.get(t, (0, 0, 0))[0],
                "losses": rec.get(t, (0, 0, 0))[1], "ties": rec.get(t, (0, 0, 0))[2]} for i, t in enumerate(teams)]

    nxt = info["next_week"]
    upcoming = None
    if nxt:
        u = g[(g["season"] == nxt[0]) & (g["week"] == nxt[1]) & ~g["completed"]].sort_values(["kickoff_utc", "game_id"])
        upcoming = {"season": nxt[0], "week": nxt[1], "games": [_rt_game(r) for r in u.itertuples()]}

    detail = {"key": "ratings", "name": "Team ratings",
              "question": "How many points better is each team, and what margin should we expect?",
              "summary": ("Each team gets a rating in points. Predicted home margin = home field (2.0) + home rating − "
                          "away rating. The champion is an Elo in margin points (k = 0.07, margin capped at 28, one third "
                          "regression to the mean between seasons). The closing spread is a reference, never an input."),
              "target": "Home margin (home points − away points)", "champion": champ,
              "backtest": {**backtest_section(mv, ["rmse", "mae", "winner_acc"],
                                              "Lowest pooled RMSE among candidates, required to beat the best baseline. "
                                              "Fixed before the backtest; the closing spread is a reference outside the rule.",
                                              RATINGS_LABELS),
                           "bySeason": by_season(mv, {params_selected(mv): "model", "market": "market", "zero": "zero"},
                                                 "rmse")},
              "ranking": {"season": season, "asOfUtc": _iso(cur["kickoff_utc"].max()) if len(cur) else None,
                          "note": ("Ratings updated game by game with the champion's Elo settings through the latest "
                                   "completed game; 'At freeze' is the frozen champion used in the prospective evaluation."),
                          "teams": ranking},
              "prospective": prospective, "upcoming": upcoming,
              "limitations": [
                  "Ratings only see final scores: no injuries, quarterback changes, weather or travel.",
                  "The frozen champion does not update after the freeze; the ranking table does.",
                  "Hyperparameters were fixed on a 2013-2017 pilot; only k = 0.07 matched the pilot optimum."]}
    mk = prospective["references"]["market"]
    head = {"metric": "rmse", "label": "Margin RMSE since the freeze", "value": mk["modelRmseSameGames"],
            "reference": {"label": "Closing spread", "value": mk["rmse"]},
            "n": mk["n"], "unit": "games with a market line", "lowerIsBetter": True}
    return detail, head


def _rt_game(r) -> dict:
    done = bool(r.completed)
    return {"gameId": r.game_id, "season": int(r.season), "week": int(r.week), "kickoffUtc": _iso(r.kickoff_utc),
            "home": r.home_team, "away": r.away_team, "neutral": bool(r.neutral),
            "homeScore": int(r.home_score) if done else None, "awayScore": int(r.away_score) if done else None,
            "predMargin": _r(r.pred, 2), "spread": _r(r.spread_line, 1) if pd.notna(r.spread_line) else None,
            "actualMargin": int(r.result) if done else None}


# ------------------------------------------------------------------ EP

EP_LABELS = {"logit_hinge_hl4": "Logistic, hinges, 4-season half-life", "logit_hinge_hl2": "Logistic, hinges, 2-season half-life",
             "logit_hinge": "Logistic with hinges", "logit_basic": "Logistic, linear terms", "logit_state": "Logistic, game state",
             "freq": "Class frequencies", "freq_field_down": "Frequencies by field zone and down",
             "nflverse": "nflverse EP model"}


def ep_section(build_id, home) -> tuple[dict, dict]:
    import features
    import mlflow
    from models import ep as EP
    mv, champ = champion_info(EP.MODEL_KEY)
    df, info = EP.load_data(build_id, home)
    games = features.load_tables(info["build_id"], home)["games"].select(["game_id", "kickoff_utc"]).to_pandas()
    kick = df["game_id"].map(games.set_index("game_id")["kickoff_utc"])
    model = mlflow.pyfunc.load_model(f"models:/{hubtrack.experiment_name(EP.MODEL_KEY)}@champion")
    season = int(df["season"].max())
    cur = df[df["season"] == season].reset_index(drop=True)
    cur_kick = kick[df["season"] == season].reset_index(drop=True)
    raw = EP.pf.raw_frame(cur)
    P = model.predict(raw)[[f"p_{c}" for c in EP.CLASSES]].to_numpy(dtype="float64")
    ref = cur[EP.NFLVERSE_COLUMNS].to_numpy(dtype="float64")
    y = EP._target_index(cur)
    cur = cur.assign(ll_model=multiclass_log_loss(y, P), ll_nflverse=multiclass_log_loss(y, ref),
                     ep_model=P @ EP.POINTS, ep_nflverse=ref @ EP.POINTS)
    post = cur[PR.after_cutoff(cur_kick).to_numpy()].reset_index(drop=True)
    resid = post["next_score_points"] - post["ep_model"]
    prospective = {
        "cutoffUtc": PR.CUTOFF_UTC, "unit": "plays", "n": int(len(post)), "games": int(post["game_id"].nunique()),
        "metrics": {"logLoss": _r(post["ll_model"].mean()), "epBias": _r(resid.mean())},
        "references": {"nflverse": {"logLoss": _r(post["ll_nflverse"].mean()),
                                    "epBias": _r((post["next_score_points"] - post["ep_nflverse"]).mean())}},
        "vsNflverse": cluster_bootstrap(post["ll_model"], post["ll_nflverse"], post["game_id"]) if len(post) else None,
        "weekly": weekly(post, {"model": "ll_model", "nflverse": "ll_nflverse"}), "note": SMALL_SAMPLE_NOTE}

    # curva do EP em 1ª e 10 por faixa de 10 jardas (descritiva: saída do champion nas jogadas da temporada)
    fd = cur[(cur["down"] == 1) & (cur["ydstogo"] == 10)].copy()
    fd["zone"] = (np.minimum(fd["yardline_100"], 99) // 10 * 10).astype(int)
    curve = [{"yardsToGoal": int(z) + 5, "model": _r(g["ep_model"].mean(), 3), "nflverse": _r(g["ep_nflverse"].mean(), 3),
              "n": int(len(g))} for z, g in fd.groupby("zone", sort=True)]

    detail = {"key": "ep", "name": "Expected points",
              "question": "From this down, distance and field position, how many points is the drive worth?",
              "summary": ("A multinomial logistic regression over the seven possible next scores in the half (touchdown, "
                          "field goal, safety, the same three for the opponent, or no score), with hinge terms for field "
                          "position and time, and recent seasons weighted more (4-season half-life). Expected points is "
                          "the probability-weighted sum of those outcomes. The nflverse EP model is the reference."),
              "target": "Next score in the half (7 classes)", "champion": champ,
              "backtest": {**backtest_section(mv, ["log_loss", "brier", "ep_mae", "ep_bias"],
                                              "Lowest pooled log loss among candidates, required to beat the best baseline. "
                                              "Fixed before the backtest; the nflverse model is a reference outside the rule.",
                                              EP_LABELS),
                           "calibration": calibration(mv, {params_selected(mv): "model", "nflverse": "nflverse"},
                                                      "ep_calibration.json")},
              "curve": {"season": season, "situation": "1st and 10", "points": curve},
              "prospective": prospective,
              "limitations": [
                  "Trained on 2011+ plays; scoring has drifted up over time, which recency weights only partly absorb.",
                  "No team strength, weather or player information: it describes an average offense.",
                  "Plays are clustered in games and drives, so play counts overstate the effective sample size."]}
    head = {"metric": "logLoss", "label": "Log loss since the freeze", "value": prospective["metrics"]["logLoss"],
            "reference": {"label": "nflverse EP", "value": prospective["references"]["nflverse"]["logLoss"]},
            "n": prospective["n"], "unit": "plays", "lowerIsBetter": True}
    return detail, head


# ------------------------------------------------------------------ FG esperado

FG_LABELS = {"logit_hinge": "Distance curve (hinges)", "logit_hinge_ctx": "Distance curve + venue, weather, game state",
             "logit_hinge_ctx_dw": "Distance curve + context + wind × distance, cold",
             "distance_logit": "Distance, straight line", "league_rate": "League make rate"}
FG_BINS = (15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 81)
NFLVERSE_FG_NOTE = ("nflverse's field goal model was fit on seasons that overlap this test, so its numbers here are "
                    "in-sample: a reference, not a fair contest.")


def kicker_line(made: float, expected: float, var: float, attempts: int) -> dict:
    """FGOE (convertidos − esperados) com intervalo de 90% pela soma de Bernoullis; rótulo só com >= MIN_SIGNAL_KICKS."""
    fgoe = made - expected
    sd = float(np.sqrt(var))
    lo, hi = fgoe - Z90 * sd, fgoe + Z90 * sd
    signal = ("few_kicks" if attempts < MIN_SIGNAL_KICKS else "above" if lo > 0 else "below" if hi < 0
              else "inconclusive")
    return {"attempts": int(attempts), "made": int(made), "expected": _r(expected, 2), "fgoe": _r(fgoe, 2),
            "fgoeLow90": _r(lo, 2), "fgoeHigh90": _r(hi, 2), "signal": signal}


def fg_kickers(season_rows: pd.DataFrame) -> dict:
    """Kickers da temporada: tabela da temporada (todos os times somados) e, por time, totais ACUMULADOS por semana
    (`throughWeek`); a página de um jogo da semana W usa só a última entrada com throughWeek < W."""
    s = season_rows.assign(pq=season_rows["p"] * (1 - season_rows["p"]))
    names = s.groupby("kicker_player_id")["kicker_player_name"].agg(lambda x: x.mode().iloc[0])
    rows = []
    for kid, g in s.groupby("kicker_player_id", sort=True):
        teams = g.sort_values("kickoff_utc")["posteam"].drop_duplicates().tolist()
        rows.append({"kickerId": kid, "kicker": names[kid], "teams": teams,
                     **kicker_line(g["made"].sum(), g["p"].sum(), g["pq"].sum(), len(g))})
    rows.sort(key=lambda r: (-(r["fgoe"] or 0), r["kicker"]))
    by_team: dict = {}
    for (team, kid), g in s.groupby(["posteam", "kicker_player_id"], sort=True):
        w = g.groupby("week").agg(n=("made", "size"), made=("made", "sum"), expected=("p", "sum"),
                                  pq=("pq", "sum")).sort_index().cumsum()
        by_week = [{"throughWeek": int(wk), **kicker_line(r["made"], r["expected"], r["pq"], int(r["n"]))} for wk, r in w.iterrows()]
        by_team.setdefault(team, []).append({"kickerId": kid, "kicker": names[kid], "byWeek": by_week})
    for team in by_team:
        by_team[team].sort(key=lambda k: (-k["byWeek"][-1]["attempts"], k["kicker"]))
    return {"season": int(s["season"].iloc[0]), "throughWeek": int(s["week"].max()), "minSignalAttempts": MIN_SIGNAL_KICKS,
            "interval": "90%", "rows": rows, "byTeam": dict(sorted(by_team.items()))}


def fg_section(build_id, home) -> tuple[dict, dict]:
    from models import fg as F
    mv, champ = champion_info(F.EXP_KEY)
    params, _ = F.champion_params()
    df, info = F.load_attempts(build_id, home)
    selected = params_selected(mv)
    a = F.attempts_with_p(df, params, F.oos_predictions(mv.tags["source_run_id"], selected))
    ref = F.nflverse_fg_prob(info["build_id"], home)
    a = a.merge(ref, on=["game_id", "play_id"], how="left", validate="1:1")
    if a["fg_prob"].isna().any():
        raise PublishError("FG: tentativa sem fg_prob do nflverse")
    y = a["made"].to_numpy(dtype="float64")
    a["ll_model"] = binary_log_loss(y, a["p"])
    a["ll_nflverse"] = binary_log_loss(y, a["fg_prob"])
    a["br_model"] = (y - a["p"]) ** 2
    a["br_nflverse"] = (y - a["fg_prob"]) ** 2
    cutoff = PR.cutoff_for(F.MODEL_KEY)

    post = a[a["p_source"] == "champion_prospective"].reset_index(drop=True)
    if not PR.after_cutoff(post["kickoff_utc"], cutoff).all():
        raise PublishError("FG: previsão prospectiva antes do corte")
    prospective = {
        "cutoffUtc": cutoff, "unit": "kicks", "n": int(len(post)), "games": int(post["game_id"].nunique()),
        "metrics": {"logLoss": _r(post["ll_model"].mean()) if len(post) else None,
                    "brier": _r(post["br_model"].mean()) if len(post) else None,
                    "made": int(post["made"].sum()), "expected": _r(post["p"].sum(), 2)},
        "references": {"nflverse": {"logLoss": _r(post["ll_nflverse"].mean()) if len(post) else None,
                                    "brier": _r(post["br_nflverse"].mean()) if len(post) else None,
                                    "expected": _r(post["fg_prob"].sum(), 2)}},
        "vsNflverse": cluster_bootstrap(post["ll_model"], post["ll_nflverse"], post["game_id"]) if len(post) else None,
        "weekly": weekly(post, {"model": "ll_model", "nflverse": "ll_nflverse"}),
        "note": SMALL_SAMPLE_NOTE}

    wf = a[a["p_source"] == "walk_forward"].reset_index(drop=True)
    bins = pd.cut(wf["kick_distance"], FG_BINS, right=False)
    curve = [{"from": int(iv.left), "to": int(iv.right) - 1, "n": int(len(g)), "actual": _r(g["made"].mean(), 4),
              "model": _r(g["p"].mean(), 4), "nflverse": _r(g["fg_prob"].mean(), 4)}
             for iv, g in wf.groupby(bins, observed=True, sort=True)]
    bt_ref = {"label": "nflverse fg_prob", "n": int(len(wf)), "logLoss": _r(wf["ll_nflverse"].mean()),
              "brier": _r(wf["br_nflverse"].mean()), "modelLogLoss": _r(wf["ll_model"].mean()),
              "note": NFLVERSE_FG_NOTE}

    season = int(a["season"].max())
    cur = a[a["season"] == season]
    if not cur["p_source"].isin(["walk_forward", "champion_prospective"]).all():
        raise PublishError(f"FG: temporada {season} com previsão dentro da amostra")

    detail = {"key": "fg", "name": "Expected field goal",
              "question": "How likely is an average NFL kicker to make this kick?",
              "summary": ("A logistic regression on kick distance, drawn as a curve that bends at 30, 40, 50 and 55 "
                          "yards. Candidates that also knew the stadium, roof, surface, weather, altitude, season and "
                          "game situation were tested and lost on log loss, so the rule kept the simpler curve. "
                          "Made minus expected, kick by kick, gives each kicker's field goals over expected (FGOE). "
                          "nflverse's own fg_prob is the reference."),
              "target": "Field goal made (blocked or missed = 0)", "champion": champ,
              "backtest": {**backtest_section(mv, ["log_loss", "brier", "ece", "auc"],
                                              "Lowest pooled log loss among candidates, required to beat the best baseline. "
                                              "Fixed before the backtest; nflverse's fg_prob is a reference outside the rule.",
                                              FG_LABELS),
                           "bySeason": by_season(mv, {selected: "model", "distance_logit": "distance",
                                                      "league_rate": "league"}, "log_loss"),
                           "calibration": calibration(mv, {selected: "model"}, "calibration.json"),
                           "reference": bt_ref},
              "curve": {"seasons": [int(wf["season"].min()), int(wf["season"].max())], "points": curve},
              "kickers": fg_kickers(cur),
              "prospective": prospective,
              "limitations": [
                  "It describes an average kicker: it does not know who is kicking, so kicker skill shows up only in FGOE.",
                  "Since 2020 it predicts about 2 to 4 percentage points too low, mostly from 50 yards and beyond: kickers "
                  "keep getting better and the frozen curve does not follow them, so most kickers look slightly above "
                  "expected.",
                  "Weather comes from the nflverse game record (a numeric field, then the free-text description); it is "
                  "game-level, not the conditions at the moment of the kick.",
                  "FGOE intervals assume kicks are independent; a kicker is labeled only after "
                  f"{MIN_SIGNAL_KICKS} attempts and when the 90% interval excludes zero.",
                  "It joined the lab after the other three models, so it has its own freeze: before week 13 of 2026."]}
    head = {"metric": "logLoss", "label": "Log loss since the freeze", "value": prospective["metrics"]["logLoss"],
            "reference": {"label": "nflverse fg_prob", "value": prospective["references"]["nflverse"]["logLoss"]},
            "n": prospective["n"], "unit": "kicks", "lowerIsBetter": True}
    return detail, head


# ------------------------------------------------------------------ decisão de 4ª descida

FOURTH_LABELS = {"gbm_ctx_3rd": "Gradient boosting, 3rd and 4th downs", "logit_ctx_3rd": "Logistic, 3rd and 4th downs",
                 "logit_ctx": "Logistic, 4th downs, game state + team form", "logit_dist": "Logistic, distance only",
                 "ydstogo_table": "Yards-to-go table", "league_rate": "League conversion rate"}
ACTION_LABEL = {"go": "Go for it", "fg": "Field goal", "punt": "Punt"}


def _opt(v, digits=3):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else _r(float(v), digits)


def games_file(season: int) -> str:
    return f"{GAMES_DIR}/{int(season)}.json"


def is_games_file(name: str) -> bool:
    return name.startswith(f"{GAMES_DIR}/")


def fourth_games_section(dec: pd.DataFrame, season: int) -> dict:
    """4ªs descidas por jogo de UMA temporada, na ordem do jogo (play_id). Arquivo à parte (`fourth_games/<ano>.json`)
    para não pesar a página do modelo; sai do MESMO `dec` de `fourth_section`. Só há jogos já disputados."""
    cur = dec[dec["season"] == season].copy()
    cur["_pid"] = pd.to_numeric(cur["play_id"])
    cur = cur.sort_values(["game_id", "_pid"], kind="stable")
    games: dict[str, list] = {}
    for r in cur.itertuples(index=False):
        games.setdefault(r.game_id, []).append({
            "quarter": int(r.qtr), "clock": int(round(float(r.game_seconds_remaining))), "team": r.posteam,
            "toGo": int(r.ydstogo), "yardsToGoal": int(r.yardline_100), "chosen": r.chosen,
            "recommended": r.recommended, "go": _opt(r.v_go, 2), "fg": _opt(r.v_fg, 2), "punt": _opt(r.v_punt, 2),
            "pConvert": _opt(r.p_convert, 3), "pointsLeft": _opt(r.left_on_table, 2),
            "close": bool(r.close_call), "late": bool(r.late_game),
            "converted": (None if r.chosen != "go" or pd.isna(r.converted) else bool(r.converted))})
    return {"season": int(season), "throughWeek": int(cur["week"].max()), "games": games}


def fourth_section(build_id, home) -> tuple[dict, dict, dict]:
    from models import fourth as F4
    from models import fourth_decision as D
    mv, champ = champion_info(F4.EXP_KEY)
    selected = params_selected(mv)
    report, dec = D.build_report(build_id, home, require_frozen=True, log=lambda *_a: None)
    cutoff = PR.cutoff_for(F4.MODEL_KEY)
    if not report["tables_frozen"] or not report["fourth_frozen"]:
        raise PublishError("4ª descida: modelo ou tabelas não congelados")

    # prospectiva da conversão: tentativas depois do corte, champion congelado contra a tabela por jardas
    att = dec[(dec["source"] == "prospective") & dec["play_type"].isin(["pass", "run"])].reset_index(drop=True)
    if len(att):
        df, _info = F4.load_rows(build_id, home)
        pre = df[~PR.after_cutoff(df["kickoff_utc"], cutoff).to_numpy()]
        ref_p = F4.YdsTable().fit(pre).predict(att.assign(**{c: 0.0 for c in F4.pf.RAW_COLUMNS if c not in att})
                                                .assign(ydstogo=att["ydstogo"]))
        y = att["converted"].to_numpy(dtype="float64")
        att = att.assign(ll_model=binary_log_loss(y, att["p_convert"]), ll_table=binary_log_loss(y, ref_p))
    prospective = {
        "cutoffUtc": cutoff, "unit": "attempts", "n": int(len(att)), "games": int(att["game_id"].nunique()) if len(att) else 0,
        "metrics": {"logLoss": _r(att["ll_model"].mean()) if len(att) else None,
                    "converted": int(att["converted"].sum()) if len(att) else 0,
                    "expected": _r(att["p_convert"].sum(), 2) if len(att) else None},
        "references": {"ydstogo_table": {"logLoss": _r(att["ll_table"].mean()) if len(att) else None}},
        "vsTable": cluster_bootstrap(att["ll_model"], att["ll_table"], att["game_id"]) if len(att) else None,
        "weekly": weekly(att, {"model": "ll_model", "table": "ll_table"}) if len(att) else [],
        "note": SMALL_SAMPLE_NOTE}

    rc = report["reality_check"]
    reality = {"seasons": [int(dec.loc[dec["source"] == "walk_forward", "season"].min()),
                           int(dec.loc[dec["source"] == "walk_forward", "season"].max())],
               "unit": "fourth downs", "rows": [
                   {"action": a, "label": ACTION_LABEL.get(a, "All choices"), "n": r["n"],
                    "predicted": _r(r["predicted"], 3), "realized": _r(r["realized"], 3), "bias": _r(r["bias"], 3),
                    "lo": _r(r["bias_ci95"][0], 3), "hi": _r(r["bias_ci95"][1], 3)}
                   for a, r in rc["by_action"].items()],
               "goByPredicted": [{"predicted": _r(b["predicted"], 3), "realized": _r(b["realized"], 3), "n": b["n"]}
                                 for b in rc.get("go_by_predicted", [])]}
    trend = [{"season": r["season"], "n": r["n"], "agree": _r(r["agree"], 4), "goClear": r["go_recommended_clear"],
              "wentForIt": _opt(r["went_for_it_when_go_clear"], 4), "leftPerPlay": _r(r["left_on_table_mean"], 3)}
             for r in report["agreement"]["by_season"]]
    m = report["map"]
    st = m["state"]
    decision_map = {"season": m["season"], "closeMargin": D.CLOSE_MARGIN,
                    "state": ("1st quarter, 10:00 left in the quarter, tied, 3 timeouts each, neutral field, outdoors on "
                              f"turf, {st['fg_temp']:.0f}°F and {st['fg_wind']:.0f} mph wind, league-median offense and defense"),
                    "cells": [{"yardsToGoal": c["yardline_100"], "toGo": c["ydstogo"], "recommended": c["recommended"],
                               "margin": c["margin"], "go": c["v_go"], "fg": c["v_fg"], "punt": c["v_punt"],
                               "pConvert": c["p_convert"]} for c in m["cells"]]}
    season = report["teams"]["season"]
    cur = dec[(dec["season"] == season)]
    teams = {"season": season, "throughWeek": int(cur["week"].max()),
             "rows": [{"team": r["team"], "fourthDowns": r["fourth_downs"], "wentForIt": r["went_for_it"],
                       "clearMisses": r["clear_misses"], "pointsLeft": _r(r["points_left"], 2),
                       "perGame": _r(r["points_left_per_game"], 3)} for r in report["teams"]["rows"]]}
    calls = {"season": season, "rows": [
        {"gameId": c["game_id"], "week": c["week"], "team": c["posteam"], "opponent": c["defteam"], "quarter": c["qtr"],
         "toGo": int(c["ydstogo"]), "yardsToGoal": int(c["yardline_100"]), "chosen": c["chosen"],
         "recommended": c["recommended"], "go": _opt(c["v_go"]), "fg": _opt(c["v_fg"]), "punt": _opt(c["v_punt"]),
         "pConvert": _opt(c["p_convert"]), "pointsLeft": _opt(c["left_on_table"])} for c in report["biggest_calls"]["rows"][:10]]}

    detail = {"key": "fourth", "name": "Fourth-down decisions",
              "question": "Go for it, kick or punt: how many points is each choice worth?",
              "summary": ("A gradient-boosted model, trained on third and fourth downs, gives the chance of converting. "
                          "A decision layer then combines it with the frozen expected points and field goal models: each "
                          "option is worth the expected points of where it leaves the game, weighted by its chances. "
                          "The decision layer learns nothing; it is the rules of the game written by hand plus measured "
                          "punt, kickoff and gain tables. It is graded the only way possible without a counterfactual: "
                          "the predicted value of what teams actually chose against the points that followed."),
              "target": "Fourth down converted (run or pass attempts)", "champion": champ,
              "backtest": {**backtest_section(mv, ["log_loss", "brier", "ece", "auc"],
                                              "Lowest pooled log loss on fourth-down attempts among candidates, required to "
                                              "beat the best baseline. Third downs train the *_3rd candidates but are never "
                                              "scored. Fixed before the backtest.", FOURTH_LABELS),
                           "bySeason": by_season(mv, {selected: "model", "ydstogo_table": "table", "league_rate": "league"},
                                                 "log_loss"),
                           "calibration": calibration(mv, {selected: "model"}, "calibration.json")},
              "reality": reality, "trend": trend, "map": decision_map, "teams": teams, "calls": calls,
              "sensitivity": {"changedShare": _r(report["sensitivity_net"]["changed_share"], 4),
                              "note": ("Counting a score as 3 or 7 minus the opponent's next drive instead changes "
                                       f"{report['sensitivity_net']['changed_share'] * 100:.0f}% of recommendations, "
                                       "nearly all from field goal to go for it.")},
              "prospective": prospective,
              "limitations": [
                  "Expected points ignore the score, so with under 10 minutes left in the 4th quarter, and in overtime, "
                  "the right call depends on win probability. Those plays are left out of every total here.",
                  "Selection bias: teams go for it when they expect to convert, so the conversion chance is conditional on "
                  "trying. Where almost nobody tries (4th and 8 deep in your own end), it rests on little data.",
                  "No players, injuries or play call. Team strength is recent form (EPA and success rate).",
                  "The grading can only check what teams chose, never what would have happened with the other option.",
                  "The expected points and field goal models were fit on seasons that overlap this test; only the "
                  "conversion model and the transition tables are refit season by season.",
                  "Calls under half a point apart are close calls: either choice is reasonable, and none counts as a miss.",
                  "Frozen before week 15 of 2026, after the other models: its own graded sample is small this season."]}
    head = {"metric": "logLoss", "label": "Conversion log loss since the freeze", "value": prospective["metrics"]["logLoss"],
            "reference": {"label": "Yards-to-go table", "value": prospective["references"]["ydstogo_table"]["logLoss"]},
            "n": prospective["n"], "unit": "attempts", "lowerIsBetter": True}
    # uma temporada por arquivo: da temporada do corte em diante (o painel só descreve a era prospectiva)
    first = int(PR.cutoff_for(F4.MODEL_KEY)[:4])
    games = {int(s): fourth_games_section(dec, int(s)) for s in sorted(dec["season"].unique()) if int(s) >= first}
    return detail, head, games


# ------------------------------------------------------------------ WP dentro do jogo

WPI_LABELS = {"logit_state": "Logistic, full game state", "logit_score_time": "Logistic, score and clock",
              "gbm_state_mono": "Boosted trees, monotone", "gbm_state_free": "Boosted trees, unconstrained",
              "prior_only": "Pre-game chance only", "formula": "Score and clock formula",
              "formula_prior": "Score and clock formula + pre-game chance",
              "market_prior": "Formula with the closing moneyline",
              "nflverse_wp": "nflverse wp (no betting line)", "nflverse_vegas_wp": "nflverse vegas_wp (with betting line)"}
WPI_BAND_TEXT = {">2700": "Over 45 min left", "1800-2700": "30 to 45 min", "900-1800": "15 to 30 min",
                 "600-900": "10 to 15 min", "300-600": "5 to 10 min", "120-300": "2 to 5 min", "<=120": "Last 2 min"}
WPI_BAND_MODELS = {"logit_state": "model", "formula_prior": "formulaPrior", "nflverse_wp": "nflverse",
                   "nflverse_vegas_wp": "vegas", "market_prior": "marketPrior"}
WPI_REFERENCES = ("prior_only", "formula", "formula_prior", "market_prior", "nflverse_wp", "nflverse_vegas_wp")
WPI_FOURTH_QUARTER_BANDS = ("600-900", "300-600", "120-300", "<=120")
WPI_NFLVERSE_NOTE = ("nflverse's wp does not use the betting line, but nflverse fit it on seasons that overlap this test; "
                      "its vegas_wp is the same model with the point spread as an input.")
WPI_SAMPLE_NOTE = ("Plays in a game are not independent, so intervals resample whole games. The sample after the freeze "
                   "is a few weeks of games: it can only expose gross miscalibration, not rank close models.")


def _wpi_interval(d: dict) -> dict:
    """Intervalo do bootstrap de `design_selection.json` (point/lo/hi/games) no formato público."""
    return {"diff": _r(d["point"], 4), "lo": _r(d["lo"], 4), "hi": _r(d["hi"], 4), "resamples": BOOTSTRAP_B,
            "clusters": int(d["games"])}


def ingame_prospective(post: pd.DataFrame, p, cutoff: str) -> dict:
    """Champion congelado nas jogadas de jogos com kickoff >= corte (`post`, `p` alinhados). Referências nas MESMAS jogadas:
    `wp` e `vegas_wp` do nflverse (linhas sem valor ficam de fora da comparação) e a fórmula com o prior. Vazio é válido."""
    from models import wp_ingame as WI
    n = int(len(post))
    post = post.reset_index(drop=True)
    p = np.asarray(p, dtype="float64")
    y = post["won"].to_numpy(dtype="float64")
    post["ll_model"] = binary_log_loss(y, p) if n else np.array([])
    refs = {"nflverse": post["nflverse_wp"].to_numpy(dtype="float64") if n else np.array([]),
            "vegas": post["nflverse_vegas_wp"].to_numpy(dtype="float64") if n else np.array([]),
            "formulaPrior": WI.FormulaPrior().fit(post).predict(post) if n else np.array([])}
    refs_out, intervals = {}, {}
    for name, q in refs.items():
        ok = np.isfinite(q)
        post[f"ll_{name}"] = np.where(ok, binary_log_loss(y, np.where(ok, q, 0.5)), np.nan) if n else np.array([])
        post[f"ll_model_{name}"] = post["ll_model"].where(ok) if n else np.array([])
        sub = post[ok]
        refs_out[name] = {"logLoss": _r(sub[f"ll_{name}"].mean()) if len(sub) else None,
                          "modelLogLossSameGames": _r(sub["ll_model"].mean()) if len(sub) else None, "n": int(len(sub))}
        intervals[name] = cluster_bootstrap(sub["ll_model"], sub[f"ll_{name}"], sub["game_id"]) if len(sub) else None
    return {
        "cutoffUtc": cutoff, "unit": "plays", "n": n, "games": int(post["game_id"].nunique()) if n else 0,
        "metrics": {"logLoss": _r(post["ll_model"].mean()) if n else None},
        "references": refs_out,
        "vsNflverse": intervals["nflverse"], "vsVegas": intervals["vegas"], "vsFormulaPrior": intervals["formulaPrior"],
        "weekly": weekly(post, {"model": "ll_model", "modelSameGames": "ll_model_nflverse", "nflverse": "ll_nflverse",
                                "vegas": "ll_vegas", "formulaPrior": "ll_formulaPrior"}) if n else [],
        "note": WPI_SAMPLE_NOTE}


def ingame_example(plays: pd.DataFrame, games: pd.DataFrame, season: int, week: int) -> dict | None:
    """Curva de chance de vitória do mandante em UM jogo real da última semana publicada: o de maior oscilação do modelo
    (máximo − mínimo de P(mandante vence)), entre os que terminaram a favor do lado que o modelo dava como favorito no
    último lance de regulação (descarta quase todo jogo que foi à prorrogação). Previsões sempre fora da amostra."""
    cur = plays[(plays["season"] == season) & (plays["week"] == week)]
    cur = cur[cur["p_source"] != "champion_in_sample"]
    gm = games.set_index("game_id")
    best = None
    for gid, g in cur.groupby("game_id", sort=True):
        if gid not in gm.index or not bool(gm.loc[gid, "completed"]) or bool(gm.loc[gid, "tie"]):
            continue
        g = g.sort_values("play_id")
        home_won = bool(gm.loc[gid, "home_score"] > gm.loc[gid, "away_score"])
        if (g["p_home"].iloc[-1] > 0.5) != home_won:
            continue
        swing = float(g["p_home"].max() - g["p_home"].min())
        if best is None or swing > best[0]:
            best = (swing, gid, g)
    if best is None:
        return None
    _, gid, g = best
    row = gm.loc[gid]
    g = g.assign(vegas_home=np.where(g["pos_is_home"] == 1.0, g["nflverse_vegas_wp"], 1 - g["nflverse_vegas_wp"]),
                 wp_home=np.where(g["pos_is_home"] == 1.0, g["nflverse_wp"], 1 - g["nflverse_wp"]),
                 lead_home=np.where(g["pos_is_home"] == 1.0, g["score_differential"], -g["score_differential"]))
    return {"gameId": gid, "season": int(season), "week": int(week), "kickoffUtc": _iso(row["kickoff_utc"]),
            "home": row["home_team"], "away": row["away_team"], "homeScore": int(row["home_score"]),
            "awayScore": int(row["away_score"]),
            "selection": ("The game of the latest week covered by the backtest or the prospective test where the model's home win chance swung the most. "
                          "Every probability is out of sample: the model had not seen this game when it was fitted."),
            "points": [{"clock": int(round(r.game_seconds_remaining)), "model": _r(r.p_home, 4), "nflverse": _r(r.wp_home, 4),
                        "vegas": _r(r.vegas_home, 4), "homeLead": int(r.lead_home)} for r in g.itertuples()]}


def ingame_section(build_id, home) -> tuple[dict, dict]:
    from models import wp_ingame as WI
    mv, champ = champion_info(WI.EXP_KEY)
    selected = params_selected(mv)
    src = mv.tags["source_run_id"]
    client = MlflowClient()
    ds = _artifact_json(client, src, "design_selection.json")
    cmp_ = ds["comparisons"]
    if cmp_["model"] != selected:
        raise PublishError(f"WP no jogo: comparações do backtest são de {cmp_['model']}, o champion é {selected}")
    df, info = WI.load_rows(build_id, home)
    from models import wp_pregame as WP
    allg, _ginfo = WP.load_games(build_id, home)
    cutoff = PR.cutoff_for(WI.MODEL_KEY)
    params, _mv = WI.champion_params()
    mdf = WI.modeled(df)
    oos = WI.oos_predictions(src, selected, mdf, home)
    plays = WI.plays_with_p(df, params, oos, cutoff)

    post_mask = PR.after_cutoff(df["kickoff_utc"], cutoff).to_numpy()
    post = df[post_mask].reset_index(drop=True)
    p_post = plays.loc[post_mask, "p_pos"].to_numpy()
    prospective = ingame_prospective(post, p_post, cutoff)

    pooled = [{"reference": name, "label": WPI_LABELS[name], "role": "baseline" if name in WI.BASELINES else "reference",
               "logLoss": _wpi_interval(cmp_["pooled"][name]["log_loss"]), "brier": _wpi_interval(cmp_["pooled"][name]["brier"])}
              for name in WPI_REFERENCES]
    games_n = int(ds["test_games"])
    band_art = {name: {r["band"]: r for r in _artifact_json(client, src, f"extras/{name}/by_time_band.json")["rows"]}
                for name in WPI_BAND_MODELS}
    bands = []
    for label, lo, hi in WI.BANDS:
        row = band_art["logit_state"][label]
        bands.append({
            "band": label, "label": WPI_BAND_TEXT[label], "fromExclusive": lo, "toInclusive": hi, "n": int(row["n"]),
            "logLoss": {key: _r(band_art[name][label]["log_loss"], 4) for name, key in WPI_BAND_MODELS.items()},
            "ece": {key: _r(band_art[name][label]["ece"], 4) for name, key in WPI_BAND_MODELS.items()
                    if name in ("logit_state", "nflverse_wp", "nflverse_vegas_wp")},
            "vs": {key: _wpi_interval(cmp_["by_band"][name][label]["log_loss"])
                   for name, key in (("formula_prior", "formulaPrior"), ("nflverse_wp", "nflverse"),
                                     ("nflverse_vegas_wp", "vegas"), ("market_prior", "marketPrior"))}})
    cal_band = _artifact_json(client, src, "extras/logit_state/calibration_by_band.json")
    cal_bands = [{"band": b["band"], "label": WPI_BAND_TEXT[b["band"]],
                  "points": [{"pred": _r(r["pred_mean"], 4), "actual": _r(r["actual_mean"], 4), "n": int(r["n"])}
                             for r in b["rows"]]}
                 for b in cal_band["bands"] if b["band"] in WPI_FOURTH_QUARTER_BANDS]
    alerts = [{"band": a["band"], "label": WPI_BAND_TEXT[a["band"]], "decile": int(a["decile"]), "n": int(a["n"]),
               "pred": _r(a["pred_mean"], 4), "actual": _r(a["actual_mean"], 4), "diff": _r(a["diff"], 4)}
              for a in cal_band["alerts"]]

    # a curva é de uma semana coberta pelo backtest ou pela prospectiva (jogos entre o build do backtest e o corte não são)
    covered = plays["p_source"] != "champion_in_sample"
    cur_season = int(df["season"].max())
    last = int(df.loc[(df["season"] == cur_season).to_numpy() & covered.to_numpy(), "week"].max())
    example = ingame_example(plays.assign(pos_is_home=df["pos_is_home"].to_numpy(), nflverse_wp=df["nflverse_wp"].to_numpy(),
                                          nflverse_vegas_wp=df["nflverse_vegas_wp"].to_numpy()),
                             allg, int(df["season"].max()), last)

    detail = {"key": "wp_ingame", "name": "In-game win probability",
              "question": "Mid-game, how likely is the team with the ball to win?",
              "summary": ("A logistic regression on the state of the game before each snap: the score margin and the time "
                          "left (scaled by how likely a lead is to hold), field position, down and distance, timeouts and "
                          "home field, plus the team's pre-game win chance from the pre-game model. It never sees the "
                          "betting line: that is the point of the comparison with nflverse's two models. It grades finished "
                          "games and draws their win-probability curves; it does not forecast games."),
              "target": "Team with the ball wins the game (regulation plays; ties excluded)", "champion": champ,
              "backtest": {**backtest_section(mv, ["log_loss", "brier", "ece", "auc"],
                                              "Lowest pooled log loss among candidates that pass a monotonicity check (more "
                                              "lead or a stronger pre-game chance never lowers the win chance), required to beat "
                                              "the best baseline. If boosted trees win by under 0.001 and the paired interval "
                                              "includes zero, the logistic wins. Fixed before the backtest; nflverse's two "
                                              "models and the closing-moneyline formula are references outside the rule.",
                                              WPI_LABELS),
                           "bySeason": by_season(mv, {selected: "model", "formula_prior": "formulaPrior",
                                                      "nflverse_wp": "nflverse", "nflverse_vegas_wp": "vegas"}, "log_loss"),
                           "calibration": calibration(mv, {selected: "model", "nflverse_wp": "nflverse",
                                                           "nflverse_vegas_wp": "vegas"}, "calibration.json"),
                           "comparisons": {"model": selected, "unit": "log loss and Brier per play, model minus reference; "
                                                                      "negative means the model is better",
                                           "games": games_n, "rows": pooled, "note": WPI_NFLVERSE_NOTE}},
              "bands": {"unit": "log loss per play by time left in the game, 2018 on", "rows": bands},
              "calibrationByBand": {"alertRule": ("Last 15 minutes: observed minus predicted beyond 3 percentage points in a "
                                                  "decile of at least 1,000 plays"),
                                    "decilesChecked": 10 * len(cal_bands), "bands": cal_bands, "alerts": alerts},
              "example": example, "prospective": prospective,
              "limitations": [
                  f"Regulation plays of games with a winner, 2013 on. Left out and counted: {info['tie_games']} tied games, "
                  f"{info['overtime_plays']:,} overtime plays and the 2011 and 2012 seasons, which only fit the pre-game "
                  "chance. It publishes nothing for overtime, and overtime games are labeled by the final winner.",
                  "It is beaten by nflverse's vegas_wp in every season and every time band: that model uses the betting "
                  "line, ours uses only a team-strength prior. The model never uses the market as an input.",
                  "It beats nflverse's wp (no betting line) mostly early in the game, where the pre-game prior helps; "
                  "in the last 10 minutes it is level with it, and in the last 2 minutes it is worse. nflverse fit wp "
                  "on seasons that overlap this test.",
                  "In the last 2 minutes it underrates the team with the ball: the 4th-quarter alerts above list where.",
                  "The pre-game chance comes from the pre-game model refit each week on earlier games only; after the "
                  "freeze it is the frozen pre-game champion. That model's form was picked looking at the same 2018+ years.",
                  "Plays in a game are strongly dependent, so every interval resamples whole games, and gaps of a few "
                  "thousandths show up only in the paired comparison.",
                  "It does not see injuries, who is playing quarterback or the coach's choices. Kneel-downs, spikes and "
                  "no-plays count like any play, and the end-game clock enters only through the numbers in the state.",
                  "Rule and pace changes (kickoff rules in 2024 and 2025, fewer plays per game) show up in the by-season "
                  "calibration.",
                  "Frozen before week 16 of 2026, after the other models: its graded sample is about 60 games, enough "
                  "only to catch gross miscalibration."]}
    ref = prospective["references"]["nflverse"]
    head = {"metric": "logLoss", "label": "Log loss since the freeze", "value": ref["modelLogLossSameGames"],
            "reference": {"label": "nflverse wp (no betting line)", "value": ref["logLoss"]},
            "n": prospective["n"], "unit": "plays", "lowerIsBetter": True}
    return detail, head


# ------------------------------------------------------------------ montagem e escrita

def freeze_week(games: pd.DataFrame, season: int, cutoff: str) -> int | None:
    """Semana (da temporada `season`) do primeiro jogo com kickoff >= corte: o modelo foi congelado antes dela."""
    g = games[games["season"] == season]
    after = g[PR.after_cutoff(g["kickoff_utc"], cutoff).to_numpy()]
    return int(after["week"].min()) if len(after) else None


def index_entry(d: dict, headline: dict, games: pd.DataFrame, season: int) -> dict:
    """Item de `index.models`. Campos aditivos (schemaVersion 1): `pairedInterval`, `metricUnit`, `digits`,
    `frozenBeforeWeek`; o site monta cartões e textos de congelamento só com o índice."""
    unit, digits = METRIC_DISPLAY.get(headline["metric"], (headline["metric"], 3))
    ci_key = HEADLINE_INTERVAL.get(d["key"])
    cutoff = d["prospective"]["cutoffUtc"]
    return {"key": d["key"], "name": d["name"], "question": d["question"], "champion": d["champion"],
            "cutoffUtc": cutoff, "headline": headline,
            "pairedInterval": d["prospective"].get(ci_key) if ci_key else None,
            "metricUnit": unit, "digits": digits, "frozenBeforeWeek": freeze_week(games, season, cutoff)}


def build_payloads(build_id=None, home=None) -> dict:
    """{nome do arquivo: dict} sem `generatedAt` (preenchido na escrita)."""
    import features
    from hubpaths import hub_home
    home = Path(home) if home else hub_home()
    freeze = PR.load_freeze()
    for key in MODEL_ORDER:
        PR.check_frozen(key, freeze, PR.current_champion(key))
    bdir = features.resolve_build(build_id, home)
    build_id = bdir.name
    games = features.load_tables(build_id, home)["games"].to_pandas()
    done = games[games["completed"].astype(bool) & games["result"].notna()]
    last = done.sort_values(["kickoff_utc", "game_id"]).iloc[-1]
    through = {"season": int(last["season"]), "week": int(last["week"]), "lastGameUtc": _iso(last["kickoff_utc"])}

    wp, wp_head = wp_section(build_id, home)
    rt, rt_head = ratings_section(build_id, home)
    ep, ep_head = ep_section(build_id, home)
    fg, fg_head = fg_section(build_id, home)
    fo, fo_head, fo_seasons = fourth_section(build_id, home)
    wi, wi_head = ingame_section(build_id, home)
    sections = ((wp, wp_head), (rt, rt_head), (ep, ep_head), (fg, fg_head), (fo, fo_head), (wi, wi_head))
    common = {"contract": CONTRACT, "schemaVersion": SCHEMA_VERSION, "dataThrough": through,
              "buildSha256": _short(build_id)}
    out = {f"{d['key']}.json": {**common, **d} for d, _h in sections}
    for season, section in fo_seasons.items():
        out[games_file(season)] = {**common, **section}
    out["index.json"] = {
        **common,
        "fourthGamesSeasons": sorted(fo_seasons),
        "prospective": {"cutoffUtc": PR.CUTOFF_UTC,
                        "rule": ("Champions were frozen before the first kickoff of week 12, 2026; expected field goal "
                                 "joined later and was frozen before week 13, fourth-down decisions before week 15 and in-game "
                                 "win probability before week 16. Nothing was chosen with games played after a model's cutoff.")},
        "models": [index_entry(d, h, games, through["season"]) for d, h in sections]}
    return out


def _dump(obj, compact: bool = False) -> str:
    if compact:  # fourth_games/<ano>.json: milhares de jogadas, sem indentação para ficar pequeno
        return json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n"
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _without_generated(text: str) -> dict:
    d = json.loads(text)
    d.pop("generatedAt", None)
    return d


def check_payload_names(payloads: dict) -> None:
    """Os arquivos fixos de `FILES` mais um `fourth_games/<ano>.json` por temporada listada em `index.json`."""
    games = {games_file(s) for s in payloads["index.json"].get("fourthGamesSeasons", [])} if "index.json" in payloads else set()
    expected = set(FILES) | games
    if set(payloads) != expected:
        raise PublishError(f"arquivos esperados {sorted(expected)}, recebidos {sorted(payloads)}")


def existing_files(out_dir) -> set[str]:
    """Caminhos (relativos, com `/`) de todos os arquivos de `out_dir`."""
    out_dir = Path(out_dir)
    return {p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*")
            if p.is_file() and not p.name.startswith(".")}


def write(payloads: dict, out_dir, now: str | None = None) -> bool:
    """Escreve atomicamente. Devolve False (nada muda) se só o `generatedAt` mudaria."""
    out_dir = Path(out_dir)
    check_payload_names(payloads)
    if out_dir.exists():
        same = (existing_files(out_dir) == set(payloads) and
                all(_without_generated((out_dir / f).read_text()) == json.loads(_dump(payloads[f])) for f in payloads))
        if same:
            return False
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        for f in payloads:
            (tmp / f).parent.mkdir(parents=True, exist_ok=True)
            (tmp / f).write_text(_dump({"generatedAt": now, **payloads[f]}, compact=is_games_file(f)))
        backup = None
        if out_dir.exists():
            backup = out_dir.parent / f".{out_dir.name}-old"
            if backup.exists():
                shutil.rmtree(backup)
            os.replace(out_dir, backup)
        try:
            os.replace(tmp, out_dir)
        except BaseException:
            if backup is not None:
                os.replace(backup, out_dir)
            raise
        if backup is not None:
            shutil.rmtree(backup)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    return True


def cmd_publish(args) -> None:
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    payloads = build_payloads(args.build, home)
    changed = write(payloads, args.out)
    idx = payloads["index.json"]
    print(f"{'gravado' if changed else 'sem mudança (só generatedAt)'}: {args.out} · dados até "
          f"{idx['dataThrough']['season']} semana {idx['dataThrough']['week']}")
