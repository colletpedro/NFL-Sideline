"""H9 - FG esperado: probabilidade de um field goal ser convertido por um kicker MÉDIO da liga.

Tarefa binária (`made`; log_loss primária; brier, ece, auc). Uma linha por tentativa real de field goal
(`play_type == "field_goal"`, REG+POST, 2011+); errado ou bloqueado = 0. Splits walk-forward por temporada: treina em
2011..s-1 e testa em s, de 2018 até a última temporada com chutes antes do corte (H-D16). Toda a matemática da previsão
mora em `model_code/fg_pyfunc.py`.

DADOS: o feature store compartilhado (`features.py`) não traz distância, resultado do chute nem clima por texto, e
mudá-lo trocaria o `build_id` de todos os modelos congelados. O FG lê as colunas de que precisa dos MESMOS arquivos
brutos da aquisição do build (sha256 conferido contra o manifesto) e junta `kickoff_utc` da tabela `games` do build.
`data_id` = `build_id`, como nos outros modelos.

VAZAMENTO: cada linha só usa informação do próprio chute (distância, clima e estádio do jogo, placar e relógio no
momento); nada é agregado entre linhas, então as features são calculadas uma vez para todo o dataset. Os splits do
harness garantem treino estritamente anterior ao teste (temporada e kickoff).

CORTE (H-D16): o FG entrou no hub depois do corte H-D15. Nada é escolhido nem ajustado com chutes de kickoff >=
`prospective.cutoff_for("fg")` (antes do 1º jogo da semana 13 de 2026); esses chutes são só a avaliação prospectiva.

Candidatos (logística sklearn com intercepto, C=1, colunas padronizadas pelo treino; hiperparâmetros fixos antes do
backtest): `logit_hinge` (só distância, por partes), `logit_hinge_ctx` (+ ambiente, temporada, final apertado,
playoff), `logit_hinge_ctx_dw` (+ distância × vento e frio). Baselines: `league_rate` e `distance_logit` (distância
linear). Regra fixada antes: menor log_loss pooled entre candidatos, precisando bater o melhor baseline.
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
from sklearn.linear_model import LogisticRegression

import backtest as B
import hubtrack
import metrics as M

MODEL_KEY = "fg"
MODULE_PATH = Path(__file__).resolve()
CODE_PATH = MODULE_PATH.parent.parent / "model_code" / "fg_pyfunc.py"
_spec = importlib.util.spec_from_file_location("hub_fg_pyfunc", CODE_PATH)
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)

TASK = B.Task(key="fg", target="made", kind="binary", primary_metric="log_loss",
              metrics=("log_loss", "brier", "ece", "auc"))
EXP_KEY = TASK.key
SEED = 0
FIRST_TRAIN_SEASON = 2011
TEST_SEASONS_FROM = 2018
LOGIT_C = 1.0
MAX_ITER = 2000

FG_RESULTS = ("made", "missed", "blocked")
MIN_DISTANCE, MAX_DISTANCE = 15.0, 80.0  # real: 76 jardas, 2008_04_SD_OAK (fora de 2011+, mas o limite fica)
INDOOR_ROOFS = ("dome", "closed")
HIGH_ALTITUDE_STADIUMS = ("DEN00", "MEX00")
INDOOR_TEMP, OUTDOOR_TEMP_FILL, OUTDOOR_WIND_FILL = 70.0, 60.0, 8.0
#: colunas lidas do PBP bruto (todas existem nas aquisições do hub; conferido na leitura)
PBP_COLUMNS = ("game_id", "play_id", "season", "week", "season_type", "posteam", "defteam", "play_type",
               "kicker_player_id", "kicker_player_name", "kick_distance", "field_goal_result", "roof", "surface",
               "temp", "wind", "weather", "stadium_id", "qtr", "game_seconds_remaining", "score_differential")

TERMS = {
    "distance_logit": ["distance"],
    "logit_hinge": ["distance", "hinge"],
    "logit_hinge_ctx": ["distance", "hinge", "indoor", "grass", "high_altitude", "temp", "wind", "weather_missing",
                        "season", "late_close", "postseason"],
    "logit_hinge_ctx_dw": ["distance", "hinge", "indoor", "grass", "high_altitude", "temp", "wind", "weather_missing",
                           "season", "late_close", "postseason", "distance_x_wind", "cold"],
}
CANDIDATES = ("logit_hinge", "logit_hinge_ctx", "logit_hinge_ctx_dw")
ID_COLUMNS = ["game_id", "play_id", "season", "week", "kickoff_utc", "posteam", "kicker_player_id",
              "kicker_player_name", "field_goal_result"]
DATA_COLUMNS = [*ID_COLUMNS, "made", *pf.RAW_COLUMNS]
EXTRA_COLUMNS = ["made", "game_id", "play_id"]


class FgError(RuntimeError):
    pass


# ------------------------------------------------------------------ dados

def parsed_weather(weather: pl.Expr) -> tuple[pl.Expr, pl.Expr]:
    """(temp, vento) do texto livre `weather` ("Temp: 67° F, ... Wind: NE 1 mph"); "Calm" = 0; faixa usa o 1º número.
    Em 2026 a coluna numérica `temp` vem nula em ~2/3 dos jogos ao ar livre, mas o texto traz o valor."""
    temp = weather.str.extract(r"Temp:\s*(-?\d+)", 1).cast(pl.Float64, strict=False)
    wind_text = weather.str.extract(r"Wind:\s*([^,]*?mph)", 1)
    wind = (pl.when(wind_text.str.contains("(?i)calm")).then(pl.lit(0.0))
            .otherwise(wind_text.str.extract(r"(\d+)", 1).cast(pl.Float64, strict=False)))
    return temp, wind


def extract_attempts(pbp: pl.DataFrame) -> pl.DataFrame:
    """Tentativas reais de field goal com rótulo `made` (erro claro para esquema ou valores inesperados)."""
    miss = [c for c in PBP_COLUMNS if c not in pbp.columns]
    if miss:
        raise FgError(f"colunas ausentes no PBP: {miss}")
    d = pbp.filter((pl.col("play_type") == "field_goal") & pl.col("field_goal_result").is_not_null()
                   & pl.col("kick_distance").is_not_null())
    d = d.select([
        pl.col("game_id").cast(pl.String), pl.col("play_id").cast(pl.Int64), pl.col("season").cast(pl.Int64),
        pl.col("week").cast(pl.Int64), pl.col("season_type").cast(pl.String), pl.col("posteam").cast(pl.String),
        pl.col("defteam").cast(pl.String), pl.col("kicker_player_id").cast(pl.String),
        pl.col("kicker_player_name").cast(pl.String), pl.col("kick_distance").cast(pl.Float64),
        pl.col("field_goal_result").cast(pl.String), pl.col("roof").cast(pl.String), pl.col("surface").cast(pl.String),
        pl.col("temp").cast(pl.Float64), pl.col("wind").cast(pl.Float64), pl.col("weather").cast(pl.String),
        pl.col("stadium_id").cast(pl.String), pl.col("qtr").cast(pl.Int64),
        pl.col("game_seconds_remaining").cast(pl.Float64), pl.col("score_differential").cast(pl.Float64)])
    unknown = set(d["field_goal_result"].unique().to_list()) - set(FG_RESULTS)
    if unknown:
        raise FgError(f"resultados de field goal desconhecidos: {sorted(unknown)}")
    if d.select(pl.struct("game_id", "play_id").is_duplicated().any()).item():
        raise FgError("tentativa de field goal duplicada por (game_id, play_id)")
    bad = d.filter((pl.col("kick_distance") < MIN_DISTANCE) | (pl.col("kick_distance") > MAX_DISTANCE)).height
    if bad:
        raise FgError(f"{bad} tentativa(s) com distância fora de [{MIN_DISTANCE}, {MAX_DISTANCE}]")
    return d.with_columns((pl.col("field_goal_result") == "made").cast(pl.Int64).alias("made"))


def add_features(d: pl.DataFrame) -> pl.DataFrame:
    """Colunas brutas do pyfunc (`pf.RAW_COLUMNS`), determinísticas e por linha (sem olhar o rótulo)."""
    indoor = pl.col("roof").is_in(INDOOR_ROOFS).fill_null(False)
    t_text, w_text = parsed_weather(pl.col("weather"))
    d = d.with_columns(pl.coalesce(pl.col("temp"), t_text).alias("temp_raw"),
                       pl.coalesce(pl.col("wind"), w_text).alias("wind_raw"))
    missing = (~indoor) & (pl.col("temp_raw").is_null() | pl.col("wind_raw").is_null())
    return d.with_columns(
        pl.col("kick_distance").alias("distance"),
        indoor.cast(pl.Float64).alias("indoor"),
        (pl.col("surface").str.strip_chars().str.to_lowercase() == "grass").fill_null(False).cast(pl.Float64)
        .alias("grass"),
        pl.col("stadium_id").is_in(HIGH_ALTITUDE_STADIUMS).fill_null(False).cast(pl.Float64).alias("high_altitude"),
        pl.when(indoor).then(pl.lit(INDOOR_TEMP)).otherwise(pl.col("temp_raw").fill_null(OUTDOOR_TEMP_FILL)).alias("temp"),
        pl.when(indoor).then(pl.lit(0.0)).otherwise(pl.col("wind_raw").fill_null(OUTDOOR_WIND_FILL)).alias("wind"),
        missing.cast(pl.Float64).alias("weather_missing"),
        ((pl.col("qtr") >= 4) & (pl.col("game_seconds_remaining") <= 120) & (pl.col("score_differential").abs() <= 3))
        .fill_null(False).cast(pl.Float64).alias("late_close"),
        (pl.col("season_type") == "POST").fill_null(False).cast(pl.Float64).alias("postseason"),
    ).drop("temp_raw", "wind_raw")


def read_raw_pbp(build_id: str | None, home: Path, columns=None) -> tuple[pl.DataFrame, pl.DataFrame, str]:
    """(PBP bruto 2011+ só com `columns` (padrão PBP_COLUMNS), tabela `games` do build, build_id). Lê os arquivos da
    aquisição do build, conferindo o sha256 de cada um contra o manifesto."""
    columns = tuple(columns or PBP_COLUMNS)
    import acquire as acq
    import features
    bdir = features.resolve_build(build_id, home)
    bman = json.loads((bdir / "manifest.json").read_text())
    man = acq.resolve_acquisition(bman["acquisition_id"], home)
    parts = []
    for season, entries in sorted(man["seasons"].items(), key=lambda kv: int(kv[0])):
        e = entries.get("pbp")
        if not e or int(season) < FIRST_TRAIN_SEASON:
            continue
        path = home / e["path"]
        if acq.sha256_file(path) != e["sha256"]:
            raise FgError(f"sha256 divergente do manifesto: {e['path']}")
        cols = pl.read_parquet_schema(path)
        miss = [c for c in columns if c not in cols]
        if miss:
            raise FgError(f"PBP {season} sem colunas {miss}")
        parts.append(pl.read_parquet(path, columns=list(columns)))
    if not parts:
        raise FgError("aquisição sem PBP de 2011+")
    games = features.load_tables(bdir.name, home)["games"]
    return pl.concat(parts, how="vertical_relaxed"), games, bdir.name


def attempts_frame(pbp: pl.DataFrame, games: pl.DataFrame) -> pd.DataFrame:
    """Tentativas com features e `kickoff_utc`, ordenadas por (kickoff, game_id, play_id)."""
    d = add_features(extract_attempts(pbp))
    d = d.join(games.select("game_id", "kickoff_utc"), on="game_id", how="left")
    nok = d.filter(pl.col("kickoff_utc").is_null())["game_id"].unique().to_list()
    if nok:
        raise FgError(f"{len(nok)} jogo(s) com chute e sem kickoff_utc em `games`: {sorted(nok)[:10]}")
    df = d.to_pandas()
    df["season"] = df["season"].astype("int64")  # o harness usa season/week inteiros; o pyfunc converte para float
    df["week"] = df["week"].astype("int64")
    return df.sort_values(["kickoff_utc", "game_id", "play_id"], kind="mergesort").reset_index(drop=True)


def nflverse_fg_prob(build_id: str | None = None, home=None) -> pd.DataFrame:
    """`fg_prob` do nflverse em cada tentativa (game_id, play_id, fg_prob): REFERÊNCIA para a publicação, fora da regra
    e fora do treino (o modelo do nflverse foi ajustado em temporadas que se sobrepõem ao teste). Lido à parte para não
    mudar os dados do backtest nem a impressão digital do champion congelado."""
    from hubpaths import hub_home
    home = Path(home) if home else hub_home()
    pbp, _games, _bid = read_raw_pbp(build_id, home, ("game_id", "play_id", "play_type", "fg_prob"))
    d = pbp.filter(pl.col("play_type") == "field_goal").select(
        "game_id", pl.col("play_id").cast(pl.Int64), pl.col("fg_prob").cast(pl.Float64)).to_pandas()
    if d["fg_prob"].isna().any():
        raise FgError(f"{int(d['fg_prob'].isna().sum())} tentativa(s) sem fg_prob do nflverse")
    if d.duplicated(["game_id", "play_id"]).any():
        raise FgError("tentativa duplicada no fg_prob do nflverse")
    return d


def load_attempts(build_id: str | None = None, home=None) -> tuple[pd.DataFrame, dict]:
    from hubpaths import hub_home
    home = Path(home) if home else hub_home()
    pbp, games, bid = read_raw_pbp(build_id, home)
    df = attempts_frame(pbp, games)
    return df, info_for(df, bid)


def info_for(df: pd.DataFrame, build_id: str) -> dict:
    import prospective as PR
    cut = PR.cutoff_for(MODEL_KEY)
    post = PR.after_cutoff(df["kickoff_utc"], cut).to_numpy()
    return {"build_id": build_id, "attempts": int(len(df)), "seasons": [int(df["season"].min()), int(df["season"].max())],
            "cutoff_utc": cut, "attempts_before_cutoff": int((~post).sum()), "attempts_after_cutoff": int(post.sum()),
            "weather_missing_outdoor": int(((df["indoor"] == 0) & (df["weather_missing"] == 1)).sum()),
            "outdoor": int((df["indoor"] == 0).sum()), "make_rate": float(df["made"].mean())}


def modeled(df: pd.DataFrame, cutoff: str | None = None) -> pd.DataFrame:
    """Chutes do backtest e do ajuste final: kickoff ANTES do corte do FG (H-D16)."""
    import prospective as PR
    keep = ~PR.after_cutoff(df["kickoff_utc"], cutoff or PR.cutoff_for(MODEL_KEY)).to_numpy()
    return df[keep].reset_index(drop=True)


def splits_for(df: pd.DataFrame) -> list:
    last = int(df["season"].max())
    return B.walk_forward_seasons(range(TEST_SEASONS_FROM, last + 1), FIRST_TRAIN_SEASON)


# ------------------------------------------------------------------ modelos

class _Fitted:
    def __init__(self, params):
        self._p = params

    def predict(self, df):
        return pf.predict_params(self._p, df)

    def to_json(self):
        return self._p


class LeagueRate:
    """Baseline `league_rate`: taxa de conversão do treino para todo chute."""
    name = "league_rate"

    def params(self):
        return {"kind": "constant", "estimate": "média de made no treino"}

    def columns(self):
        return ["made"]

    def fit(self, train):
        p = float(train["made"].mean())
        return _Fitted({"format": pf.FORMAT, "kind": "constant", "p": p, "train_rate": p, "n_train": int(len(train))})


def fit_logit(train: pd.DataFrame, terms: list, c: float = LOGIT_C) -> dict:
    """Logística sklearn com intercepto sobre `pf.design(train, terms)` padronizado pelo treino. JSON puro."""
    X = pf.design(train, terms)
    y = train["made"].to_numpy(dtype="int64")
    if len(y) < 50 or len(np.unique(y)) < 2:
        raise FgError("poucos chutes (ou uma só classe) para ajustar")
    mean, scale = X.mean(axis=0), X.std(axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    lr = LogisticRegression(C=c, solver="lbfgs", max_iter=MAX_ITER).fit((X - mean) / scale, y)
    if lr.n_iter_[0] >= MAX_ITER:
        raise FgError(f"logística não convergiu em {MAX_ITER} iterações ({terms})")
    names = pf.term_names(terms)
    return {"format": pf.FORMAT, "kind": "logit", "terms": list(terms), "columns": names,
            "mean": [float(v) for v in mean], "scale": [float(v) for v in scale],
            "coef": [float(v) for v in lr.coef_[0]], "intercept": float(lr.intercept_[0]), "C": float(c),
            "n_train": int(len(y)), "train_rate": float(y.mean())}


class LogitModel:
    """Logística sobre `TERMS[name]`; `distance_logit` é baseline, os demais são candidatos."""

    def __init__(self, name: str):
        self.name, self.terms = name, TERMS[name]

    def params(self):
        return {"kind": "logit", "terms": self.terms, "C": LOGIT_C, "fit_intercept": True,
                "hinge_knots": list(pf.HINGE_KNOTS), "cold_f": pf.COLD_F,
                "scaling": "média e desvio-padrão do treino", "nulls": "erro (o treino preenche clima antes)"}

    def columns(self):
        return list(pf.RAW_COLUMNS)

    def fit(self, train):
        return _Fitted(fit_logit(train, self.terms))


def make_models():
    return [LogitModel(n) for n in CANDIDATES], [LeagueRate(), LogitModel("distance_logit")]


# ------------------------------------------------------------------ artefatos do backtest

def attempt_ids(df: pd.DataFrame) -> list:
    return (df["game_id"].astype(str) + ":" + df["play_id"].astype("int64").astype(str)).tolist()


def fg_artifacts(test: pd.DataFrame, pred) -> dict:
    """Por modelo, sobre os testes concatenados: métricas por temporada, calibração por decis e a previsão walk-forward
    de cada chute (`oos_pred.json`, chave `game_id:play_id`)."""
    pred = np.asarray(pred, dtype="float64")
    rows = []
    for s in sorted(test["season"].unique()):
        m = (test["season"] == s).to_numpy()
        y = test.loc[m, "made"].to_numpy()
        rows.append({"season": int(s), "n": int(m.sum()), "log_loss": M.log_loss_binary(y, pred[m]),
                     "brier": M.brier_binary(y, pred[m]), "make_rate": float(y.mean()),
                     "pred_mean": float(pred[m].mean())})
    cal = M.calibration_table(pred, test["made"].to_numpy(dtype="float64"), bins=10, strategy="quantile")
    return {"by_season.json": {"rows": rows}, "calibration.json": {"rows": cal.to_dict("records")},
            "oos_pred.json": {"id": attempt_ids(test), "p": [float(v) for v in pred]}}


def code_paths() -> list:
    return [CODE_PATH, MODULE_PATH]


def run(df: pd.DataFrame, data_id: str, force: bool = False, splits=None) -> B.BacktestResult:
    candidates, baselines = make_models()
    return B.run_backtest(TASK, candidates, baselines, splits or splits_for(df), df,
                          B.SelectionRule(metric="log_loss", min_improvement=0.0), data_id, SEED, code_paths(),
                          force=force, extra_artifacts=fg_artifacts, data_columns=EXTRA_COLUMNS)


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
        raise FgError("nenhum backtest FINISHED" + (" que bateu os baselines" if only_beating else "")
                      + (f" para o build {data_id[:12]}" if data_id else "") + " em hub-fg; rode `backtest fg`")
    return runs[0]


# ------------------------------------------------------------------ registro e previsão

def selected_model(selected: str):
    match = [c for c in make_models()[0] if c.name == selected]
    if not match:
        raise FgError(f"modelo selecionado {selected!r} não é um candidato")
    return match[0]


def register(df: pd.DataFrame, info: dict, source_run_id: str | None = None) -> dict:
    import register as R
    src = source_run_id or latest_parent(only_beating=True).info.run_id
    run_ = MlflowClient().get_run(src)
    if run_.data.tags.get("data_id") != info["build_id"]:
        raise FgError(f"o backtest {src[:8]} usou data_id {run_.data.tags.get('data_id')!r}, o build atual é "
                      f"{info['build_id']!r}: rode `backtest fg` de novo")
    selected = run_.data.tags.get("selected_model")
    model = selected_model(selected)
    params = model.fit(df).to_json()
    out = R.register_json_model(EXP_KEY, CODE_PATH, params, pf.raw_frame(df.tail(5)), src, model_name=selected,
                                hyperparams=model.params(), train_data_sha256=B.data_fingerprint(df, DATA_COLUMNS))
    out["selected_model"] = selected
    return out


def champion_params():
    """(params.json do champion `hub-fg@champion`, versão do modelo registrado)."""
    import tempfile

    import mlflow
    hubtrack.configure()
    name = hubtrack.experiment_name(EXP_KEY)
    mv = MlflowClient().get_model_version_by_alias(name, "champion")
    with tempfile.TemporaryDirectory(prefix="hub-fg-") as tmp:
        local = mlflow.artifacts.download_artifacts(artifact_uri=f"models:/{name}@champion", dst_path=tmp)
        found = [Path(r) / f for r, _d, fs in os.walk(local) for f in fs if f == "params.json"]
        if len(found) != 1:
            raise FgError(f"params.json do champion: {len(found)} arquivos")
        return json.loads(found[0].read_text()), mv


def oos_predictions(parent_run_id: str, model: str) -> dict:
    path = MlflowClient().download_artifacts(parent_run_id, f"extras/{model}/oos_pred.json")
    d = json.loads(Path(path).read_text())
    return dict(zip(d["id"], d["p"]))


def attempts_with_p(df: pd.DataFrame, params: dict, oos: dict) -> pd.DataFrame:
    """Uma linha por chute com `p` e `p_source`: `walk_forward` (dobra do backtest, fora da amostra),
    `champion_prospective` (kickoff >= corte: champion congelado, fora da amostra) ou `champion_in_sample`."""
    import prospective as PR
    ids = attempt_ids(df)
    p = pf.predict_params(params, df)
    is_oos = np.array([i in oos for i in ids])
    p[is_oos] = np.array([oos[i] for i, o in zip(ids, is_oos) if o], dtype="float64")
    post = PR.after_cutoff(df["kickoff_utc"], PR.cutoff_for(MODEL_KEY)).to_numpy()
    source = np.where(is_oos, "walk_forward", np.where(post, "champion_prospective", "champion_in_sample"))
    out = df[ID_COLUMNS + ["made", "kick_distance"]].copy()
    out["p"], out["p_source"] = p, source
    return out.reset_index(drop=True)


def predict_all(df: pd.DataFrame, info: dict, home) -> Path:
    """Grava `HUB/predictions/fg/<build_id>/{attempts_fg.parquet,meta.json}`."""
    params, mv = champion_params()
    selected = mv.tags.get("selected_model")
    if hubtrack.sha256_json(selected_model(selected).params()) != mv.tags.get("hyperparams_sha256"):
        raise FgError("hiperparâmetros do código diferem dos do champion: rode `register fg` de novo")
    src = mv.tags.get("source_run_id")
    out = attempts_with_p(df, params, oos_predictions(src, selected))
    d = Path(home) / "predictions" / MODEL_KEY / info["build_id"]
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "attempts_fg.parquet.tmp"
    out.to_parquet(tmp, index=False)
    os.replace(tmp, d / "attempts_fg.parquet")
    meta = {"build_id": info["build_id"], "model": f"{hubtrack.experiment_name(EXP_KEY)}@{mv.version}",
            "selected_model": selected, "source_run_id": src, "rows": int(len(out)),
            "by_source": {k: int(v) for k, v in out["p_source"].value_counts().items()},
            "cutoff_utc": info["cutoff_utc"]}
    (d / "meta.json").write_text(json.dumps(meta, indent=2))
    return d / "attempts_fg.parquet"


# ------------------------------------------------------------------ avaliação prospectiva (H-D16)

def prospective_eval(build_id, home, cutoff) -> dict:
    """Champion congelado nos chutes com kickoff >= `cutoff`. Referência (fora da regra): a taxa de conversão do
    treino do champion aplicada a todo chute."""
    from hubpaths import hub_home
    import prospective as PR
    home = Path(home) if home else hub_home()
    df, info = load_attempts(build_id, home)
    post = df[PR.after_cutoff(df["kickoff_utc"], cutoff).to_numpy()].reset_index(drop=True)
    out = {"n": int(len(post)), "unit": "chutes", "build_id": info["build_id"], "metrics": {}, "reference": {},
           "data_fingerprint": None}
    if len(post) == 0:
        return out
    params, _mv = champion_params()
    p = pf.predict_params(params, post)
    y = post["made"].to_numpy(dtype="float64")
    out["metrics"] = {"log_loss": M.log_loss_binary(y, p), "brier": M.brier_binary(y, p), "ece": M.ece_binary(y, p)}
    out["reference"] = {"train_rate.log_loss": M.log_loss_binary(y, np.full(len(y), params["train_rate"]))}
    out["data_fingerprint"] = B.data_fingerprint(post, ["game_id", "play_id", "made", *pf.RAW_COLUMNS])
    return out


# ------------------------------------------------------------------ cartão

PURPOSE = ("Estimar a probabilidade de um field goal ser convertido por um kicker MÉDIO da liga, dado o chute "
           "(distância), o ambiente (domo, grama, altitude, temperatura, vento), a temporada e o momento do jogo. A soma "
           "dessas probabilidades nos chutes de um kicker é o esperado dele; convertidos menos esperados é o FGOE "
           "(field goals acima do esperado). Não usa a identidade do kicker e não prevê resultado de jogo.")


def limitations(info: dict) -> list:
    return [
        "Sem identidade do kicker, snapper ou holder nas features: o modelo descreve o chutador médio. O FGOE de um "
        "kicker é a diferença entre o que ele fez e esse médio, com incerteza binomial (soma de p(1-p)).",
        "Clima é por JOGO, não por jogada, e parte vem do texto livre `weather` (em 2026 a coluna numérica `temp` vem "
        f"nula em ~2/3 dos jogos ao ar livre). Chutes ao ar livre ainda sem clima: {info['weather_missing_outdoor']} de "
        f"{info['outdoor']} (marcados por `weather_missing`, preenchidos com {OUTDOOR_TEMP_FILL:g} °F e "
        f"{OUTDOOR_WIND_FILL:g} mph).",
        "Altitude só para Denver e Cidade do México. Gramado molhado, chuva e neve não entram.",
        "`season` entra linear: a tendência de melhora dos kickers é extrapolada para a temporada seguinte.",
        "Chutes de desespero (> 60 jardas) são raros; as previsões lá têm pouca informação.",
        f"Corte próprio (H-D16): {info['cutoff_utc']}, antes do 1º jogo da semana 13 de 2026. Backtest, seleção e ajuste "
        "final usam só chutes anteriores; os posteriores são a avaliação prospectiva do champion congelado.",
        "Desenho dos candidatos herdado de um protótipo (branch `ml/fg-model`, spline + gradient boosting) avaliado só "
        "até 2025; no hub a distância usa hinges fixos (como o EP) e o gradient boosting ficou fora (o hub não guarda "
        "modelos em pickle e, no protótipo, ele perdeu para a logística).",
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
    cols = [m for m in (sel if sel != "none" else None, "distance_logit") if m and m in models]
    series = {c: {r["season"]: r for r in (_artifact(client, parent_run_id, c, "by_season.json") or [])} for c in cols}
    if cols and all(series.values()):
        extra += ["## Por temporada de teste", "",
                  "| temporada | n | taxa real | " + " | ".join(f"`{c}` previsto | `{c}` log loss" for c in cols) + " |",
                  "|---|---|---|" + "---|---|" * len(cols)]
        for s in sorted(series[cols[0]]):
            r0 = series[cols[0]][s]
            extra.append(f"| {s} | {r0['n']} | {r0['make_rate']:.3f} | " + " | ".join(
                f"{series[c][s]['pred_mean']:.3f} | {series[c][s]['log_loss']:.4f}" for c in cols) + " |")
        extra.append("")
    if sel != "none":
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
        extra += [f"## Coeficientes do champion (`{name}@{mv.version}`)", "",
                  "Log-odds de converter por desvio-padrão do treino de cada coluna.", "",
                  "| coluna | média | desvio | coeficiente |", "|---|---|---|---|"]
        extra += [f"| `{c}` | {m:.3f} | {s:.3f} | {b:+.4f} |"
                  for c, m, s, b in zip(params["columns"], params["mean"], params["scale"], params["coef"])]
        extra += ["", f"Intercepto {params['intercept']:+.4f}; chutes no ajuste: {params['n_train']}.", ""]
    except Exception:
        extra += ["## Registro", "", "- nenhuma versão `champion` registrada ainda.", ""]
    return card.render_card(parent_run_id, PURPOSE, limitations(info), "\n".join(extra))


# ------------------------------------------------------------------ comandos do CLI

def _data(args):
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    df, info = load_attempts(getattr(args, "build", None), home)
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
        print(f"  {name:20s} {res.roles[name]:9s} n={int(d['n'])} " + " ".join(f"{k}={v:.5f}" for k, v in d.items() if k != "n"))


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
    print(f"{len(df)} chutes -> {path} ({time.time() - t0:.1f}s)")


def cmd_card(args):
    df, info, _ = _data(args)
    parent = (MlflowClient().get_run(args.run_id) if getattr(args, "run_id", None)
              else latest_parent(data_id=info["build_id"]))
    text = card_text(parent.info.run_id, info)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"cartão em {out} (pai {parent.info.run_id})")
