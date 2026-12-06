"""H10 - Conversão de 4ª descida (`hub-fourth`): P(converter) numa tentativa de 4ª descida, antes do snap.

Primeira peça da decisão de 4ª descida (desenho aprovado: `docs/plans/model-hub-v1/fourth-down-design.md`, H-D17).
A camada de decisão (tentar × field goal × punt) combina este modelo com os champions congelados de EP e FG e não
aprende nada; fica em outro módulo.

Linhas: 3ªs e 4ªs descidas com passe ou corrida (sem ajoelhar nem spike), REG+POST, 2011+. As 4ªs são PONTUADAS
(`scored` = 1); as 3ªs só entram no treino dos candidatos `*_3rd` (`Task.score_column`). Alvo `converted` =
`fourth_down_converted` (4ª) ou `third_down_converted` (3ª), lidos do PBP bruto da aquisição do build (sha256
conferido; o feature store não tem essas colunas e `features.py` não muda). Situação (campo, tempo, placar, timeouts,
mando, domo) vem de `plays`; força dos times vem de `team_asof` (ewm4 ANTES do jogo: ataque do `posteam`, defesa do
`defteam`). Linha com feature nula sai e é contada (só os primeiros jogos de 2011 não têm histórico).

VAZAMENTO: tudo é conhecido antes do snap; `team_asof` só usa jogos com kickoff anterior. Splits walk-forward por
temporada (teste 2018..última, treino 2011..temporada−1). Corte próprio (H-D17): só jogadas com kickoff < corte entram
no backtest, na seleção e no ajuste final.

Candidatos e regra fixados no desenho, antes de qualquer ajuste: `logit_ctx`, `logit_ctx_3rd`, `gbm_ctx_3rd` e
`logit_dist`; baselines `league_rate` e `ydstogo_table`; menor log loss pooled nas 4ªs de teste, batendo o melhor
baseline.
"""
from __future__ import annotations

import importlib.util
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
from mlflow import MlflowClient
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

import backtest as B
import hubtrack
import metrics as M

MODEL_KEY = "fourth"
MODULE_PATH = Path(__file__).resolve()
CODE_PATH = MODULE_PATH.parent.parent / "model_code" / "fourth_pyfunc.py"
_spec = importlib.util.spec_from_file_location("hub_fourth_pyfunc", CODE_PATH)
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)

TASK = B.Task(key="fourth", target="converted", kind="binary", primary_metric="log_loss",
              metrics=("log_loss", "brier", "ece", "auc"), score_column="scored")
EXP_KEY = TASK.key
SEED = 0
FIRST_TRAIN_SEASON = 2011
TEST_SEASONS_FROM = 2018
LOGIT_C = 1.0
MAX_ITER = 2000
YDS_EDGES = (1, 2, 3, 4, 6, 10, 11)  # faixas [1], [2], [3], [4-5], [6-9], [10], [11+]
GBM_PARAMS = {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 15, "min_samples_leaf": 100,
              "l2_regularization": 1.0, "early_stopping": False, "random_state": 0}
GBM_FEATURES = list(pf.RAW_COLUMNS)
GBM_EQUIV_TOL = 1e-9

CTX = ["log_ydstogo", "dist_steps", "yardline_100", "goal_to_go", "half_seconds_remaining", "score_differential",
       "posteam_timeouts_remaining", "posteam_home_field", "indoor", "season",
       "off_epa", "off_success", "def_epa", "def_success"]
TERMS = {
    "logit_dist": ["log_ydstogo", "dist_steps"],
    "logit_ctx": CTX,
    "logit_ctx_3rd": [*CTX, "is_fourth", "fourth_x_log_ydstogo"],
}
ONLY_FOURTH = {"logit_dist": True, "logit_ctx": True, "logit_ctx_3rd": False}
CANDIDATES = ("logit_dist", "logit_ctx", "logit_ctx_3rd", "gbm_ctx_3rd")

RAW_PBP_COLUMNS = ("game_id", "play_id", "qb_kneel", "qb_spike", "third_down_converted", "fourth_down_converted")
PLAY_COLUMNS = ("game_id", "play_id", "season", "week", "season_type", "posteam", "defteam", "down", "ydstogo",
                "yardline_100", "goal_to_go", "half_seconds_remaining", "score_differential",
                "posteam_timeouts_remaining", "posteam_home_field", "roof", "play_type", "qtr",
                "game_seconds_remaining")
ID_COLUMNS = ["game_id", "play_id", "season", "week", "kickoff_utc", "posteam", "defteam", "down", "qtr",
              "game_seconds_remaining"]
DATA_COLUMNS = [*ID_COLUMNS, "converted", "scored", *pf.RAW_COLUMNS]
EXTRA_COLUMNS = ["converted", "game_id", "play_id"]
INDOOR_ROOFS = ("dome", "closed")


class FourthError(RuntimeError):
    pass


# ------------------------------------------------------------------ dados

def read_inputs(build_id: str | None, home: Path):
    """(plays de 3ª/4ª com rótulos brutos, team_asof, games, build_id)."""
    import features
    from models import fg as F  # leitor das colunas brutas do PBP com sha256 conferido
    raw, games, bid = F.read_raw_pbp(build_id, home, RAW_PBP_COLUMNS)
    tables = features.load_tables(bid, home)
    plays = tables["plays"].select(PLAY_COLUMNS)
    return plays, raw, tables["team_asof"], games, bid


def build_rows(plays: pl.DataFrame, raw: pl.DataFrame, team_asof: pl.DataFrame, games: pl.DataFrame,
               downs=(3, 4), play_types=("pass", "run"), extra=()) -> tuple[pd.DataFrame, dict]:
    """Linhas de 3ª e 4ª descida com alvo, features e kickoff. Devolve (df, contagens).

    Com `play_types` incluindo punt e field_goal (camada de decisão), `converted` fica nulo nessas linhas (-1) e só
    as tentativas exigem rótulo. `extra`: colunas de `plays` a manter na saída."""
    p = plays.filter((pl.col("season") >= FIRST_TRAIN_SEASON) & pl.col("season_type").is_in(["REG", "POST"])
                     & pl.col("down").is_in(list(downs)) & pl.col("play_type").is_in(list(play_types)))
    p = p.with_columns(pl.col("play_id").cast(pl.Int64))
    r = raw.with_columns(pl.col("play_id").cast(pl.Int64))
    if r.select(pl.struct("game_id", "play_id").is_duplicated().any()).item():
        raise FourthError("PBP bruto com (game_id, play_id) duplicado")
    d = p.join(r, on=["game_id", "play_id"], how="left", validate="1:1")
    if d["qb_kneel"].null_count():
        raise FourthError(f"{d['qb_kneel'].null_count()} jogada(s) de `plays` sem linha no PBP bruto")
    n0 = d.height
    d = d.filter((pl.col("qb_kneel") == 0) & (pl.col("qb_spike") == 0))
    counts = {"kneel_or_spike": n0 - d.height}
    d = d.with_columns(
        pl.when(pl.col("down") == 4).then(pl.col("fourth_down_converted")).otherwise(pl.col("third_down_converted"))
        .alias("converted"),
        (pl.col("down") == 4).cast(pl.Int64).alias("is_fourth"),
        pl.col("roof").is_in(list(INDOOR_ROOFS)).cast(pl.Float64).alias("indoor"),
        pl.col("posteam_home_field").cast(pl.Float64),
    ).with_columns(pl.col("is_fourth").alias("scored"))
    attempt = pl.col("play_type").is_in(["pass", "run"])
    if d.filter(attempt)["converted"].null_count():
        raise FourthError(f"{d.filter(attempt)['converted'].null_count()} jogada(s) sem rótulo de conversão")
    d = d.with_columns(pl.when(attempt).then(pl.col("converted")).otherwise(pl.lit(-1.0)).alias("converted"))
    off = team_asof.select("game_id", pl.col("team").alias("posteam"), pl.col("ewm4_off_epa").alias("off_epa"),
                           pl.col("ewm4_off_success").alias("off_success"))
    dfn = team_asof.select("game_id", pl.col("team").alias("defteam"), pl.col("ewm4_def_epa").alias("def_epa"),
                           pl.col("ewm4_def_success").alias("def_success"))
    d = d.join(off, on=["game_id", "posteam"], how="left").join(dfn, on=["game_id", "defteam"], how="left")
    d = d.join(games.select("game_id", "kickoff_utc"), on="game_id", how="left")
    if d["kickoff_utc"].null_count():
        raise FourthError("jogada sem kickoff_utc em `games`")
    need = [c for c in pf.RAW_COLUMNS if c != "is_fourth"] + ["is_fourth"]
    null_any = pl.any_horizontal([pl.col(c).is_null() for c in need])
    counts["null_features"] = int(d.select(null_any.sum()).item())
    counts["null_features_by_column"] = {c: int(d[c].null_count()) for c in need if d[c].null_count()}
    d = d.filter(~null_any)
    df = d.select([*dict.fromkeys([*ID_COLUMNS, "play_type", "converted", "scored", *pf.RAW_COLUMNS, *extra])]).to_pandas()
    for c in ("season", "week", "down", "converted", "scored"):
        df[c] = df[c].astype("int64")
    df["is_fourth"] = df["is_fourth"].astype("float64")
    return df.sort_values(["kickoff_utc", "game_id", "play_id"], kind="mergesort").reset_index(drop=True), counts


def load_rows(build_id: str | None = None, home=None) -> tuple[pd.DataFrame, dict]:
    from hubpaths import hub_home
    home = Path(home) if home else hub_home()
    plays, raw, asof, games, bid = read_inputs(build_id, home)
    df, counts = build_rows(plays, raw, asof, games)
    return df, info_for(df, bid, counts)


def info_for(df: pd.DataFrame, build_id: str, counts: dict | None = None) -> dict:
    import prospective as PR
    cut = PR.cutoff_for(MODEL_KEY)
    post = PR.after_cutoff(df["kickoff_utc"], cut).to_numpy()
    four = df["scored"].to_numpy() == 1
    return {"build_id": build_id, "rows": int(len(df)), "fourth_attempts": int(four.sum()),
            "third_downs": int((~four).sum()), "seasons": [int(df["season"].min()), int(df["season"].max())],
            "cutoff_utc": cut, "fourth_before_cutoff": int((four & ~post).sum()), "fourth_after_cutoff": int((four & post).sum()),
            "fourth_conversion_rate": float(df.loc[four, "converted"].mean()), **(counts or {})}


def modeled(df: pd.DataFrame, cutoff: str | None = None) -> pd.DataFrame:
    """Linhas do backtest e do ajuste final: kickoff ANTES do corte (H-D17)."""
    import prospective as PR
    keep = ~PR.after_cutoff(df["kickoff_utc"], cutoff or PR.cutoff_for(MODEL_KEY)).to_numpy()
    return df[keep].reset_index(drop=True)


def splits_for(df: pd.DataFrame) -> list:
    return B.walk_forward_seasons(range(TEST_SEASONS_FROM, int(df["season"].max()) + 1), FIRST_TRAIN_SEASON)


def fourth_only(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["scored"].to_numpy() == 1].reset_index(drop=True)


# ------------------------------------------------------------------ modelos

class _Fitted:
    def __init__(self, params):
        self._p = params

    def predict(self, df):
        return pf.predict_params(self._p, df)

    def to_json(self):
        return self._p


def _y(df) -> np.ndarray:
    return df["converted"].to_numpy(dtype="int64")


class LeagueRate:
    """Baseline `league_rate`: taxa de conversão das 4ªs do treino."""
    name = "league_rate"

    def params(self):
        return {"kind": "constant", "rows": "só 4ªs do treino"}

    def columns(self):
        return ["converted", "scored", *pf.RAW_COLUMNS]

    def fit(self, train):
        t = fourth_only(train)
        p = float(_y(t).mean())
        return _Fitted({"format": pf.FORMAT, "kind": "constant", "p": p, "train_rate": p, "n_train": int(len(t))})


class YdsTable:
    """Baseline `ydstogo_table`: taxa das 4ªs do treino por faixa de jardas para o 1º down."""
    name = "ydstogo_table"

    def params(self):
        return {"kind": "table", "edges": list(YDS_EDGES), "rows": "só 4ªs do treino", "empty_bin": "taxa geral"}

    def columns(self):
        return ["converted", "scored", *pf.RAW_COLUMNS]

    def fit(self, train):
        t = fourth_only(train)
        y, d = _y(t), t["ydstogo"].to_numpy(dtype="float64")
        idx = np.searchsorted(np.asarray(YDS_EDGES, dtype="float64"), d, side="right") - 1
        overall = float(y.mean())
        rates = [float(y[idx == i].mean()) if (idx == i).any() else overall for i in range(len(YDS_EDGES))]
        return _Fitted({"format": pf.FORMAT, "kind": "table", "edges": [float(e) for e in YDS_EDGES] + [1e9],
                        "rates": rates, "fallback": overall, "train_rate": overall, "n_train": int(len(t))})


def fit_logit(train: pd.DataFrame, terms: list, c: float = LOGIT_C) -> dict:
    X = pf.design(train, terms)
    y = _y(train)
    if len(y) < 100 or len(np.unique(y)) < 2:
        raise FourthError("poucas jogadas (ou uma só classe) para ajustar")
    mean, scale = X.mean(axis=0), X.std(axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    lr = LogisticRegression(C=c, solver="lbfgs", max_iter=MAX_ITER).fit((X - mean) / scale, y)
    if lr.n_iter_[0] >= MAX_ITER:
        raise FourthError(f"logística não convergiu em {MAX_ITER} iterações ({terms})")
    return {"format": pf.FORMAT, "kind": "logit", "terms": list(terms), "columns": pf.term_names(terms),
            "mean": [float(v) for v in mean], "scale": [float(v) for v in scale],
            "coef": [float(v) for v in lr.coef_[0]], "intercept": float(lr.intercept_[0]), "C": float(c),
            "n_train": int(len(y)), "train_rate": float(fourth_only(train)["converted"].mean())}


class LogitModel:
    """Logística sobre `TERMS[name]`; `ONLY_FOURTH[name]` decide se as 3ªs entram no treino."""

    def __init__(self, name: str):
        self.name, self.terms, self.only_fourth = name, TERMS[name], ONLY_FOURTH[name]

    def params(self):
        return {"kind": "logit", "terms": self.terms, "C": LOGIT_C, "fit_intercept": True,
                "dist_steps": list(pf.DIST_STEPS), "train_rows": "só 4ªs" if self.only_fourth else "3ªs e 4ªs",
                "scaling": "média e desvio-padrão do treino"}

    def columns(self):
        return ["converted", "scored", *pf.RAW_COLUMNS]

    def fit(self, train):
        return _Fitted(fit_logit(fourth_only(train) if self.only_fourth else train, self.terms))


def export_gbm(clf: HistGradientBoostingClassifier, features: list) -> dict:
    """Árvores do HistGradientBoostingClassifier (binário) em JSON puro, avaliadas por `pf.gbm_raw_score`."""
    if clf.n_trees_per_iteration_ != 1:
        raise FourthError("exportador só cobre classificação binária")
    trees = []
    for (pred,) in clf._predictors:
        n = pred.nodes
        if n["is_categorical"].any():
            raise FourthError("nó categórico não suportado")
        trees.append({"feature": [int(v) for v in n["feature_idx"]], "threshold": [float(v) for v in n["num_threshold"]],
                      "left": [int(v) for v in n["left"]], "right": [int(v) for v in n["right"]],
                      "is_leaf": [bool(v) for v in n["is_leaf"]], "value": [float(v) for v in n["value"]]})
    return {"format": pf.FORMAT, "kind": "gbm", "features": list(features),
            "baseline": float(np.ravel(clf._baseline_prediction)[0]), "trees": trees}


def fit_gbm(train: pd.DataFrame, features: list = GBM_FEATURES, check_rows: int = 2000) -> dict:
    X = pf.raw_frame(train)[features].to_numpy()
    y = _y(train)
    clf = HistGradientBoostingClassifier(**GBM_PARAMS).fit(X, y)
    params = export_gbm(clf, features)
    sample = train.iloc[np.linspace(0, len(train) - 1, min(check_rows, len(train))).astype(int)]
    got = pf.predict_params(params, sample)
    want = clf.predict_proba(pf.raw_frame(sample)[features].to_numpy())[:, 1]
    gap = float(np.max(np.abs(got - want)))
    if gap > GBM_EQUIV_TOL:
        raise FourthError(f"GBM exportado difere do sklearn em {gap:.2e} (> {GBM_EQUIV_TOL:g})")
    params.update({"n_train": int(len(y)), "train_rate": float(fourth_only(train)["converted"].mean()),
                   "hyperparams": GBM_PARAMS, "equivalence_max_abs_diff": gap})
    return params


class GbmModel:
    """`gbm_ctx_3rd`: HistGradientBoostingClassifier com hiperparâmetros fixos, 3ªs e 4ªs, exportado para JSON."""
    name = "gbm_ctx_3rd"

    def params(self):
        return {"kind": "gbm", "features": GBM_FEATURES, **GBM_PARAMS, "train_rows": "3ªs e 4ªs",
                "export": "árvores em JSON, avaliadas em numpy; equivalência <= 1e-9 conferida a cada ajuste"}

    def columns(self):
        return ["converted", "scored", *pf.RAW_COLUMNS]

    def fit(self, train):
        return _Fitted(fit_gbm(train))


def make_models():
    candidates = [LogitModel("logit_dist"), LogitModel("logit_ctx"), LogitModel("logit_ctx_3rd"), GbmModel()]
    return candidates, [LeagueRate(), YdsTable()]


def selected_model(selected: str):
    match = [c for c in make_models()[0] if c.name == selected]
    if not match:
        raise FourthError(f"modelo selecionado {selected!r} não é um candidato")
    return match[0]


# ------------------------------------------------------------------ backtest

def attempt_ids(df: pd.DataFrame) -> list:
    return (df["game_id"].astype(str) + ":" + df["play_id"].astype("int64").astype(str)).tolist()


def fourth_artifacts(test: pd.DataFrame, pred) -> dict:
    """Sobre as 4ªs de teste concatenadas: por temporada, calibração por decis, por faixa de jardas e a previsão
    walk-forward de cada tentativa (`oos_pred.json`)."""
    pred = np.asarray(pred, dtype="float64")
    y = test["converted"].to_numpy(dtype="float64")
    rows = []
    for s in sorted(test["season"].unique()):
        m = (test["season"] == s).to_numpy()
        rows.append({"season": int(s), "n": int(m.sum()), "log_loss": M.log_loss_binary(y[m], pred[m]),
                     "brier": M.brier_binary(y[m], pred[m]), "conversion_rate": float(y[m].mean()),
                     "pred_mean": float(pred[m].mean())})
    cal = M.calibration_table(pred, y, bins=10, strategy="quantile")
    d = test["ydstogo"].to_numpy(dtype="float64")
    idx = np.searchsorted(np.asarray(YDS_EDGES, dtype="float64"), d, side="right") - 1
    by_yds = [{"from": int(YDS_EDGES[i]), "n": int((idx == i).sum()), "conversion_rate": float(y[idx == i].mean()),
               "pred_mean": float(pred[idx == i].mean())} for i in range(len(YDS_EDGES)) if (idx == i).any()]
    return {"by_season.json": {"rows": rows}, "calibration.json": {"rows": cal.to_dict("records")},
            "by_ydstogo.json": {"rows": by_yds}, "oos_pred.json": {"id": attempt_ids(test), "p": [float(v) for v in pred]}}


def code_paths() -> list:
    return [CODE_PATH, MODULE_PATH]


def run(df: pd.DataFrame, data_id: str, force: bool = False, splits=None) -> B.BacktestResult:
    candidates, baselines = make_models()
    return B.run_backtest(TASK, candidates, baselines, splits or splits_for(df), df,
                          B.SelectionRule(metric="log_loss", min_improvement=0.0), data_id, SEED, code_paths(),
                          force=force, extra_artifacts=fourth_artifacts, data_columns=EXTRA_COLUMNS + ["ydstogo"])


def latest_parent(only_beating: bool = False, data_id: str | None = None):
    hubtrack.configure()
    exp_id = hubtrack.experiment(EXP_KEY)
    flt = "tags.role = 'parent' and attributes.status = 'FINISHED'"
    if only_beating:
        flt += " and tags.beats_baselines = 'true'"
    if data_id is not None:
        flt += f" and tags.data_id = '{data_id}'"
    runs = MlflowClient().search_runs([exp_id], filter_string=flt, order_by=["attributes.start_time DESC"], max_results=1)
    if not runs:
        raise FourthError("nenhum backtest FINISHED" + (" que bateu os baselines" if only_beating else "")
                          + (f" para o build {data_id[:12]}" if data_id else "") + " em hub-fourth; rode `backtest fourth`")
    return runs[0]


# ------------------------------------------------------------------ registro e previsão

def register(df: pd.DataFrame, info: dict, source_run_id: str | None = None) -> dict:
    import register as R
    src = source_run_id or latest_parent(only_beating=True).info.run_id
    run_ = MlflowClient().get_run(src)
    if run_.data.tags.get("data_id") != info["build_id"]:
        raise FourthError(f"o backtest {src[:8]} usou data_id {run_.data.tags.get('data_id')!r}, o build atual é "
                          f"{info['build_id']!r}: rode `backtest fourth` de novo")
    selected = run_.data.tags.get("selected_model")
    model = selected_model(selected)
    params = model.fit(df).to_json()
    example = pf.raw_frame(fourth_only(df).tail(5))
    out = R.register_json_model(EXP_KEY, CODE_PATH, params, example, src, model_name=selected,
                                hyperparams=model.params(), train_data_sha256=B.data_fingerprint(df, DATA_COLUMNS))
    out["selected_model"] = selected
    return out


def champion_params():
    import tempfile

    import mlflow
    hubtrack.configure()
    name = hubtrack.experiment_name(EXP_KEY)
    mv = MlflowClient().get_model_version_by_alias(name, "champion")
    with tempfile.TemporaryDirectory(prefix="hub-fourth-") as tmp:
        local = mlflow.artifacts.download_artifacts(artifact_uri=f"models:/{name}@champion", dst_path=tmp)
        found = [Path(r) / f for r, _d, fs in os.walk(local) for f in fs if f == "params.json"]
        if len(found) != 1:
            raise FourthError(f"params.json do champion: {len(found)} arquivos")
        return json.loads(found[0].read_text()), mv


def oos_predictions(parent_run_id: str, model: str) -> dict:
    path = MlflowClient().download_artifacts(parent_run_id, f"extras/{model}/oos_pred.json")
    d = json.loads(Path(path).read_text())
    return dict(zip(d["id"], d["p"]))


def attempts_with_p(df: pd.DataFrame, params: dict, oos: dict) -> pd.DataFrame:
    """Uma linha por tentativa de 4ª com `p` e `p_source`: `walk_forward`, `champion_prospective` (kickoff >= corte)
    ou `champion_in_sample`."""
    import prospective as PR
    four = fourth_only(df)
    ids = attempt_ids(four)
    p = pf.predict_params(params, four)
    is_oos = np.array([i in oos for i in ids])
    p[is_oos] = np.array([oos[i] for i, o in zip(ids, is_oos) if o], dtype="float64")
    post = PR.after_cutoff(four["kickoff_utc"], PR.cutoff_for(MODEL_KEY)).to_numpy()
    source = np.where(is_oos, "walk_forward", np.where(post, "champion_prospective", "champion_in_sample"))
    out = four[ID_COLUMNS + ["converted", "ydstogo", "yardline_100"]].copy()
    out["p"], out["p_source"] = p, source
    return out.reset_index(drop=True)


def predict_all(df: pd.DataFrame, info: dict, home) -> Path:
    params, mv = champion_params()
    selected = mv.tags.get("selected_model")
    if hubtrack.sha256_json(selected_model(selected).params()) != mv.tags.get("hyperparams_sha256"):
        raise FourthError("hiperparâmetros do código diferem dos do champion: rode `register fourth` de novo")
    src = mv.tags.get("source_run_id")
    out = attempts_with_p(df, params, oos_predictions(src, selected))
    d = Path(home) / "predictions" / MODEL_KEY / info["build_id"]
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "attempts_fourth.parquet.tmp"
    out.to_parquet(tmp, index=False)
    os.replace(tmp, d / "attempts_fourth.parquet")
    meta = {"build_id": info["build_id"], "model": f"{hubtrack.experiment_name(EXP_KEY)}@{mv.version}",
            "selected_model": selected, "source_run_id": src, "rows": int(len(out)),
            "by_source": {k: int(v) for k, v in out["p_source"].value_counts().items()}, "cutoff_utc": info["cutoff_utc"]}
    (d / "meta.json").write_text(json.dumps(meta, indent=2))
    return d / "attempts_fourth.parquet"


# ------------------------------------------------------------------ avaliação prospectiva (H-D17)

def prospective_eval(build_id, home, cutoff) -> dict:
    """Champion congelado nas tentativas de 4ª com kickoff >= `cutoff`. Referência: `ydstogo_table` ajustada nas 4ªs
    anteriores ao corte (fora da regra)."""
    from hubpaths import hub_home
    import prospective as PR
    home = Path(home) if home else hub_home()
    df, info = load_rows(build_id, home)
    four = fourth_only(df)
    after = PR.after_cutoff(four["kickoff_utc"], cutoff).to_numpy()
    post = four[after].reset_index(drop=True)
    out = {"n": int(len(post)), "unit": "tentativas de 4ª", "build_id": info["build_id"], "metrics": {}, "reference": {},
           "data_fingerprint": None}
    if len(post) == 0:
        return out
    params, _mv = champion_params()
    p = pf.predict_params(params, post)
    y = post["converted"].to_numpy(dtype="float64")
    ref = YdsTable().fit(df[~PR.after_cutoff(df["kickoff_utc"], cutoff).to_numpy()]).predict(post)
    out["metrics"] = {"log_loss": M.log_loss_binary(y, p), "brier": M.brier_binary(y, p), "ece": M.ece_binary(y, p)}
    out["reference"] = {"ydstogo_table.log_loss": M.log_loss_binary(y, ref)}
    out["data_fingerprint"] = B.data_fingerprint(post, ["game_id", "play_id", "converted", *pf.RAW_COLUMNS])
    return out


# ------------------------------------------------------------------ cartão

PURPOSE = ("Estimar a probabilidade de um time converter uma 4ª descida QUANDO tenta (passe ou corrida), dada a "
           "situação antes do snap: jardas para o 1º down, posição no campo, tempo, placar, timeouts, mando, domo, "
           "temporada e a forma recente do ataque e da defesa. É a peça treinada da decisão de 4ª descida "
           "(tentar × field goal × punt), que combina este modelo com os champions congelados de EP e FG.")


def limitations(info: dict) -> list:
    return [
        "Viés de seleção: os times tentam quando acham que vão converter. O modelo estima P(converter | tentou), não a "
        "chance numa 4ª descida qualquer; em situações em que quase ninguém tenta (4ª e 15 no próprio campo) há pouca "
        "informação.",
        "Sem jogadores (quarterback, lesões) e sem a jogada chamada; a força dos times é a média exponencial de EPA e "
        "sucesso dos jogos anteriores (ewm4), que começa vazia em 2011 "
        f"({info.get('null_features', 0)} jogadas sem histórico ficaram fora).",
        "As 3ªs descidas entram só no treino dos candidatos `*_3rd`; a nota é sempre nas 4ªs (`Task.score_column`).",
        "O rótulo é o `fourth_down_converted` do nflverse, sem correção; penalidades que dão 1º down contam como o "
        "nflverse conta.",
        f"Corte próprio (H-D17): {info['cutoff_utc']}, antes do 1º jogo da semana 15 de 2026. Backtest, seleção e ajuste "
        "final usam só jogadas anteriores; as posteriores são a avaliação prospectiva do champion congelado.",
    ]


def _artifact(client, parent_run_id: str, model: str, name: str):
    try:
        return json.loads(Path(client.download_artifacts(parent_run_id, f"extras/{model}/{name}")).read_text())["rows"]
    except Exception:
        return None


def card_text(parent_run_id: str, info: dict) -> str:
    import card
    client = MlflowClient()
    run_ = client.get_run(parent_run_id)
    sel = run_.data.tags.get("selected_model", "none")
    cfg = json.loads(Path(client.download_artifacts(parent_run_id, "config.json")).read_text())
    models = {m["name"]: m for m in cfg["models"]}
    extra = ["## Hiperparâmetros fixos", "", "| modelo | papel | parâmetros |", "|---|---|---|"]
    for n, m in sorted(models.items(), key=lambda kv: (kv[1]["role"], kv[0])):
        extra.append(f"| `{n}` | {m['role']} | `{json.dumps(m['params'], ensure_ascii=False, sort_keys=True)}` |")
    extra.append("")
    cols = [m for m in (sel if sel != "none" else None, "ydstogo_table") if m and m in models]
    series = {c: {r["season"]: r for r in (_artifact(client, parent_run_id, c, "by_season.json") or [])} for c in cols}
    if cols and all(series.values()):
        extra += ["## Por temporada de teste (4ªs descidas)", "",
                  "| temporada | n | taxa real | " + " | ".join(f"`{c}` previsto | `{c}` log loss" for c in cols) + " |",
                  "|---|---|---|" + "---|---|" * len(cols)]
        for s in sorted(series[cols[0]]):
            r0 = series[cols[0]][s]
            extra.append(f"| {s} | {r0['n']} | {r0['conversion_rate']:.3f} | " + " | ".join(
                f"{series[c][s]['pred_mean']:.3f} | {series[c][s]['log_loss']:.4f}" for c in cols) + " |")
        extra.append("")
    if sel != "none":
        yds = _artifact(client, parent_run_id, sel, "by_ydstogo.json")
        if yds:
            extra += [f"## Por jardas para o 1º down: `{sel}` (pooled)", "",
                      "| a partir de | n | taxa real | previsto |", "|---|---|---|---|"]
            extra += [f"| {r['from']} | {r['n']} | {r['conversion_rate']:.3f} | {r['pred_mean']:.3f} |" for r in yds]
            extra.append("")
        cal = _artifact(client, parent_run_id, sel, "calibration.json")
        if cal:
            extra += [f"## Calibração por decis: `{sel}` (pooled)", "",
                      "| decil | n | previsto médio | observado | observado − previsto |", "|---|---|---|---|---|"]
            extra += [f"| {r['bin'] + 1} | {r['n']} | {r['pred_mean']:.3f} | {r['actual_mean']:.3f} | {r['diff']:+.3f} |"
                      for r in cal]
            extra.append("")
    try:
        name = hubtrack.experiment_name(EXP_KEY)
        mv = client.get_model_version_by_alias(name, "champion")
        params, _ = champion_params()
        extra += [f"## Champion (`{name}@{mv.version}`, `{mv.tags.get('selected_model')}`)", ""]
        if params["kind"] == "logit":
            extra += ["Log-odds de converter por desvio-padrão do treino de cada coluna.", "",
                      "| coluna | média | desvio | coeficiente |", "|---|---|---|---|"]
            extra += [f"| `{c}` | {m:.3f} | {s:.3f} | {b:+.4f} |"
                      for c, m, s, b in zip(params["columns"], params["mean"], params["scale"], params["coef"])]
        elif params["kind"] == "gbm":
            extra += [f"{len(params['trees'])} árvores em JSON; diferença máxima para o sklearn no ajuste: "
                      f"{params['equivalence_max_abs_diff']:.1e}."]
        extra += ["", f"Linhas no ajuste: {params['n_train']}.", ""]
    except Exception:
        extra += ["## Registro", "", "- nenhuma versão `champion` registrada ainda.", ""]
    return card.render_card(parent_run_id, PURPOSE, limitations(info), "\n".join(extra))


# ------------------------------------------------------------------ comandos do CLI

def _data(args):
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    df, info = load_rows(getattr(args, "build", None), home)
    return df, info, home


def cmd_backtest(args):
    t0 = time.time()
    df, info, _ = _data(args)
    print(f"dados: {info} ({time.time() - t0:.1f}s)")
    t1 = time.time()
    res = run(modeled(df), info["build_id"], force=args.force)
    print(f"backtest {'REUTILIZADO' if res.reused else 'concluído'} em {time.time() - t1:.1f}s; pai {res.parent_run_id}")
    print(f"selecionado: {res.selected_model}; bate baselines: {res.beats_baselines}")
    for name, d in sorted(res.pooled.items(), key=lambda kv: kv[1]["log_loss"]):
        print(f"  {name:16s} {res.roles[name]:9s} n={int(d['n'])} " + " ".join(f"{k}={v:.5f}" for k, v in d.items() if k != "n"))


def cmd_register(args):
    t0 = time.time()
    df, info, _ = _data(args)
    out = register(modeled(df), info, args.run_id)
    print(f"registrado {out['name']} versão {out['version']} (modelo {out['selected_model']}, "
          f"params_sha256 {out['params_sha256'][:12]}) em {time.time() - t0:.1f}s")


def cmd_predict(args):
    t0 = time.time()
    df, info, home = _data(args)
    path = predict_all(df, info, home)
    print(f"{info['fourth_attempts']} tentativas -> {path} ({time.time() - t0:.1f}s)")


def cmd_card(args):
    df, info, _ = _data(args)
    parent = (MlflowClient().get_run(args.run_id) if getattr(args, "run_id", None)
              else latest_parent(data_id=info["build_id"]))
    text = card_text(parent.info.run_id, info)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"cartão em {out} (pai {parent.info.run_id})")
