"""H11 - WP dentro do jogo (`hub-wp-ingame`): P(o time com a bola vence o jogo), dado o estado ANTES do snap.

Desenho aprovado: `docs/plans/model-hub-v1/wp-ingame-design.md` (H-D19). Tudo que está fixado lá (linhas, alvo,
features, prior, candidatos, baselines, hiperparâmetros, regra de seleção, desempate e porta de monotonicidade) está
aqui como constante e NÃO foi ajustado depois de ver resultado.

Linhas: jogadas de scrimmage `ep_eligible` de `plays`, só REGULAÇÃO (qtr <= 4) de jogos COM VENCEDOR (empates e
prorrogação fora, contados), de 2013 em diante (2011-2012 só servem para o prior). Alvo `won` = o `posteam` venceu o
jogo (`result` de `games`). Uma jogada, peso 1; nenhuma coluna bruta do PBP é lida (`features.py` não muda).

PRIOR (decisão central, sem vazamento): a chance pré-jogo vem da especificação `logit_combo` do `hub-wp-pregame`
REAJUSTADA a cada (temporada, semana) só com jogos de kickoff ANTERIOR ao 1º kickoff dessa semana (`weekly_prior`); o Elo
é o online (causal). Vale para linhas de treino e de teste, para que o ruído do prior seja o mesmo nos dois. Depois do
corte o prior é o champion congelado `hub-wp-pregame` (`load_rows`). Linha sem prior sai e é contada (nunca imputada).

Splits walk-forward por temporada (teste 2018..última, treino 2013..temporada-1). Corte próprio (H-D19): só jogadas com
kickoff < corte entram no backtest, na seleção e no ajuste final. Intervalos e comparações usam bootstrap por JOGO
(2.000 réplicas, semente 0, pareado): as jogadas de um jogo não são independentes (efeito de desenho ~78).

A regra de seleção do desenho (`choose`: menor log loss pooled entre os candidatos que passam na porta de monotonicidade,
desempate GBM x logística por bootstrap pareado, precisa bater o melhor baseline) é aplicada DEPOIS do harness, sobre as
previsões walk-forward guardadas no pai (`finalize`); o resultado sobrescreve as tags `selected_model` e
`beats_baselines` do pai (a escolha do harness fica em `harness_selected_model`). `backtest.py` não muda.
"""
from __future__ import annotations

import hashlib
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
from models import wp_pregame as WP

MODEL_KEY = "wp_ingame"  # chave do CLI
MODULE_PATH = Path(__file__).resolve()
CODE_PATH = MODULE_PATH.parent.parent / "model_code" / "wp_ingame_pyfunc.py"
_spec = importlib.util.spec_from_file_location("hub_wp_ingame_pyfunc", CODE_PATH)
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)

TASK = B.Task(key="wp-ingame", target="won", kind="binary", primary_metric="log_loss",
              metrics=("log_loss", "brier", "ece", "auc"))
EXP_KEY = TASK.key
SEED = 0
FIRST_PRIOR_SEASON = 2013  # 1ª temporada com prior fora da amostra (ajuste com 2011-2012)
FIRST_TRAIN_SEASON = 2013
TEST_SEASONS_FROM = 2018
SIGMA = pf.SIGMA
LOGIT_C = 1.0
MAX_ITER = 2000
GBM_PARAMS = {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 15, "min_samples_leaf": 200,
              "l2_regularization": 1.0, "early_stopping": False, "random_state": 0}
GBM_FEATURES = ["score_differential", "z", "tau", "half_seconds_remaining", "yardline_100", "down", "ydstogo",
                "goal_to_go", "posteam_timeouts_remaining", "defteam_timeouts_remaining", "posteam_home_field",
                "prior_logit"]
MONOTONIC_FEATURES = ("score_differential", "z", "prior_logit")  # restrição +1 do `gbm_state_mono`
GBM_EQUIV_TOL = 1e-9
SCORE_TIME = ["z", "score_differential", "prior_sqrt_tau", "posteam_home_field"]
STATE = ["yardline_100", "log_ydstogo", "goal_to_go", "down_2", "down_3", "down_4", "posteam_timeouts_remaining",
         "defteam_timeouts_remaining"]
TERMS = {"logit_score_time": SCORE_TIME,
         "logit_state": [*SCORE_TIME, *STATE, *[t + pf.LATE_SUFFIX for t in STATE]]}
LOGITS = ("logit_score_time", "logit_state")
GBMS = ("gbm_state_mono", "gbm_state_free")
CANDIDATES = (*LOGITS, *GBMS)
BASELINES = ("prior_only", "formula", "formula_prior")
REFERENCES = ("nflverse_wp", "nflverse_vegas_wp", "market_prior")
TIE_MARGIN = 0.001  # desempate GBM x logística (log loss pooled)
BOOT_REPS = 2000
BOOT_SEED = 0
MONO_TOL = 0.005  # porta de monotonicidade: queda máxima tolerada entre vizinhos da grade
MONO_SECONDS = (3000, 2400, 1800, 1200, 900, 600, 300, 120)
ALERT_GAP = 0.03
#: emenda 2026-12-07 (H-D19a): era 2.000; os decis da faixa `<=120` têm ~1.846 jogadas e nunca disparavam. Diagnóstico, não regra de seleção.
ALERT_MIN_N = 1000
#: faixas de tempo restante, em segundos de jogo: (rótulo, exclusivo inferior, inclusivo superior)
BANDS = ((">2700", 2700, 3600), ("1800-2700", 1800, 2700), ("900-1800", 900, 1800), ("600-900", 600, 900),
         ("300-600", 300, 600), ("120-300", 120, 300), ("<=120", -1, 120))
FOURTH_QUARTER_BANDS = ("600-900", "300-600", "120-300", "<=120")

PLAY_COLUMNS = ("game_id", "play_id", "season", "week", "posteam", "qtr", "down", "ydstogo", "yardline_100",
                "goal_to_go", "half_seconds_remaining", "game_seconds_remaining", "score_differential",
                "posteam_timeouts_remaining", "defteam_timeouts_remaining", "posteam_home_field", "wp", "vegas_wp")
GAME_COLUMNS = ["game_id", "kickoff_utc", "home_team", "result", "completed", "tie", "home_moneyline", "away_moneyline"]
ID_COLUMNS = ["game_id", "play_id", "season", "week", "kickoff_utc", "posteam", "qtr", "pos_is_home", "prior_source"]
DATA_COLUMNS = [*ID_COLUMNS, "won", *pf.RAW_COLUMNS, "market_logit", "nflverse_wp", "nflverse_vegas_wp"]
EXTRA_COLUMNS = ["won", "game_id", "play_id", "game_seconds_remaining", "qtr"]


class WpIngameError(RuntimeError):
    pass


# ------------------------------------------------------------------ prior pré-jogo fora da amostra

def weekly_prior(allg: pd.DataFrame, first_season: int = FIRST_PRIOR_SEASON, names=None) -> pd.DataFrame:
    """Chance pré-jogo de o MANDANTE vencer, de cada jogo de `allg` (saída de `wp_pregame.load_games`/`with_features`)
    com `season >= first_season`: a logística da especificação `logit_combo`, reajustada para cada (temporada, semana)
    SÓ com os jogos completos, sem empate, de kickoff ANTERIOR ao 1º kickoff dessa semana (a feature `elo_diff` é o
    Elo online, que só usa jogos anteriores). Jogo com feature nula fica com NaN (nunca imputado).

    Colunas: game_id, p_home_prior, prior_train_n (jogos do ajuste)."""
    names = list(names or WP.FEATURE_SETS["logit_combo"])
    g = allg.reset_index(drop=True)
    kick = pd.to_datetime(g["kickoff_utc"], utc=True)
    known = (g["completed"].astype(bool) & ~g["tie"].astype(bool)).to_numpy()
    p = np.full(len(g), np.nan)
    n_train = np.zeros(len(g), dtype="int64")
    for (_s, _w), idx in g[g["season"] >= first_season].groupby(["season", "week"], sort=True).groups.items():
        idx = np.asarray(list(idx))
        t0 = kick.iloc[idx].min()
        tr = g[known & (kick < t0).to_numpy()]
        fit = WP.fit_logit(tr, tr["home_win"].astype("int64"), names)
        feats = g.iloc[idx]
        ok = np.isfinite(feats[names].to_numpy(dtype="float64")).all(axis=1)
        if ok.any():
            p[idx[ok]] = WP.pf.predict_features(fit, feats[ok])
        n_train[idx] = int(fit["n_train"])
    out = pd.DataFrame({"game_id": g["game_id"], "p_home_prior": p, "prior_train_n": n_train})
    return out[(g["season"] >= first_season).to_numpy()].reset_index(drop=True)


def frozen_prior(allg: pd.DataFrame, params: dict) -> pd.DataFrame:
    """Prior dos jogos de `allg` pelo champion congelado do `hub-wp-pregame` (jogos depois do corte)."""
    return pd.DataFrame({"game_id": allg["game_id"].to_numpy(), "p_home_prior": WP.predict_rows(params, allg)})


# ------------------------------------------------------------------ dados

def build_rows(plays: pl.DataFrame, allg: pd.DataFrame, prior: pd.DataFrame, first_season: int = FIRST_TRAIN_SEASON,
               prior_source: str = "weekly_refit") -> tuple[pd.DataFrame, dict]:
    """Jogadas pontuadas (uma linha por jogada), na perspectiva de quem tem a bola. Devolve (df, contagens).

    `plays`: tabela `plays` do feature store (usa só as colunas de `PLAY_COLUMNS` e `ep_eligible`). `allg`: jogos com
    `completed`, `tie`, `result`, `home_team`, `kickoff_utc` e moneylines. `prior`: `game_id`, `p_home_prior` (e,
    opcional, `prior_source`). Saem (e são contadas, nesta ordem): jogo sem resultado, empate, prorrogação (qtr >= 5),
    temporada anterior a `first_season`, jogo sem prior e jogada com feature nula."""
    p = plays.filter(pl.col("ep_eligible")).select(PLAY_COLUMNS).to_pandas()
    if p.duplicated(["game_id", "play_id"]).any():
        raise WpIngameError("`plays` com (game_id, play_id) duplicado")
    p["posteam_home_field"] = p["posteam_home_field"].astype("float64")
    games = allg[GAME_COLUMNS].copy()
    games["completed"] = games["completed"].astype(bool)
    games["tie"] = games["tie"].astype(bool)
    d = p.merge(games, on="game_id", how="left", validate="many_to_one")
    if d["home_team"].isna().any():
        raise WpIngameError(f"{int(d['home_team'].isna().sum())} jogada(s) de jogo ausente em `games`")
    c = {"eligible_plays": int(len(d)), "eligible_games": int(d["game_id"].nunique())}

    def drop(mask, key):
        nonlocal d
        c[f"{key}_plays"] = int(mask.sum())
        c[f"{key}_games"] = int(d.loc[mask, "game_id"].nunique())
        d = d[~mask]

    drop(~d["completed"], "incomplete")
    drop(d["tie"], "tie")
    drop(d["qtr"] >= 5, "overtime")
    drop(d["season"] < first_season, "before_first_season")
    pr = prior[["game_id", "p_home_prior"]].drop_duplicates("game_id")
    d = d.merge(pr, on="game_id", how="left", validate="many_to_one")
    drop(d["p_home_prior"].isna(), "without_prior")
    d["pos_is_home"] = (d["posteam"] == d["home_team"]).astype("float64")
    d["prior_logit"] = pf.prior_logit_for_pos(d["p_home_prior"].to_numpy(), d["pos_is_home"].to_numpy())
    if "prior_source" in prior.columns:
        d = d.merge(prior[["game_id", "prior_source"]].drop_duplicates("game_id"), on="game_id", how="left")
    else:
        d["prior_source"] = prior_source
    mk = WP.pf.market_prob(d["home_moneyline"], d["away_moneyline"])
    d["market_logit"] = np.where(np.isfinite(mk), pf.prior_logit_for_pos(np.nan_to_num(mk, nan=0.5), d["pos_is_home"].to_numpy()), np.nan)
    d["nflverse_wp"] = d["wp"].astype("float64")
    d["nflverse_vegas_wp"] = d["vegas_wp"].astype("float64")
    d["won"] = np.where(d["pos_is_home"] == 1.0, d["result"] > 0, d["result"] < 0).astype("int64")
    need = [x for x in pf.RAW_COLUMNS]
    null_any = d[need].isna().any(axis=1)
    c["null_features_plays"] = int(null_any.sum())
    c["null_features_by_column"] = {x: int(d[x].isna().sum()) for x in need if d[x].isna().any()}
    d = d[~null_any]
    for x in ("season", "week", "qtr", "down", "play_id"):
        d[x] = d[x].astype("int64")
    for x in ("yardline_100", "ydstogo", "goal_to_go", "half_seconds_remaining", "game_seconds_remaining",
              "score_differential", "posteam_timeouts_remaining", "defteam_timeouts_remaining"):
        d[x] = d[x].astype("float64")
    df = d[[*dict.fromkeys([*ID_COLUMNS, "won", *pf.RAW_COLUMNS, "market_logit", "nflverse_wp", "nflverse_vegas_wp"])]]
    return df.sort_values(["kickoff_utc", "game_id", "play_id"], kind="mergesort").reset_index(drop=True), c


def load_vegas_wp(build_id: str, home: Path) -> pl.DataFrame:
    """`vegas_wp` do nflverse (mesma perspectiva do `posteam` que `wp`), lido do PBP bruto da aquisição do build.
    Fica fora do feature store para não mudar o `build_id` dos outros modelos; o sha256 de cada arquivo é conferido."""
    import acquire as acq
    import features
    bdir = features.resolve_build(build_id, home)
    bm = json.loads((bdir / "manifest.json").read_text())
    manifest = acq.resolve_acquisition(bm["acquisition_id"], home)
    parts = []
    for _season, entries in sorted(manifest["seasons"].items()):
        e = entries.get("pbp")
        if not e:
            continue
        path = Path(home) / e["path"]
        if acq.sha256_file(path) != e["sha256"]:
            raise WpIngameError(f"sha256 divergente do manifesto: {e['path']}")
        parts.append(pl.read_parquet(path, columns=["game_id", "play_id", "vegas_wp"]).select(
            pl.col("game_id").cast(pl.String), pl.col("play_id").cast(pl.Int64), pl.col("vegas_wp").cast(pl.Float64)))
    return pl.concat(parts)


def load_rows(build_id: str | None = None, home=None, with_gap: bool = False) -> tuple[pd.DataFrame, dict]:
    """(jogadas pontuadas, info). Prior: refit semanal até o corte; depois do corte, o champion do `hub-wp-pregame`."""
    import features
    import prospective as PR
    from hubpaths import hub_home
    home = Path(home) if home else hub_home()
    allg, ginfo = WP.load_games(build_id, home)
    bid = ginfo["build_id"]
    plays = features.load_tables(bid, home)["plays"]
    plays = plays.join(load_vegas_wp(bid, home), on=["game_id", "play_id"], how="left", validate="1:1")
    cut = PR.cutoff_for(MODEL_KEY)
    prior = weekly_prior(allg)
    prior["prior_source"] = "weekly_refit"
    # só jogos JÁ DISPUTADOS depois do corte precisam do prior congelado (os futuros ainda não têm jogadas)
    post = PR.after_cutoff(allg["kickoff_utc"], cut).to_numpy() & allg["completed"].astype(bool).to_numpy()
    gap = None
    if post.any() or with_gap:
        try:
            champ, _mv = WP.champion_params()
        except Exception:
            champ = None
        if champ is not None:
            fz = frozen_prior(allg, champ)
            if post.any():
                m = prior["game_id"].isin(allg.loc[post, "game_id"])
                prior = pd.concat([prior[~m], fz[fz["game_id"].isin(allg.loc[post, "game_id"])].assign(prior_source="frozen_champion")],
                                  ignore_index=True)
            if with_gap:
                gap = prior_gap(allg, prior, fz, cut)
        elif post.any():
            raise WpIngameError("há jogos depois do corte e `hub-wp-pregame@champion` não está registrado")
    df, counts = build_rows(plays, allg, prior)
    return df, info_for(df, bid, {**counts, "prior_vs_champion": gap, "prior_games_train_n_min": int(weekly_prior_min_train(allg))})


def weekly_prior_min_train(allg: pd.DataFrame) -> int:
    """Menor número de jogos de ajuste do prior (a 1ª semana de 2013: os jogos de 2011-2012)."""
    first = allg[allg["season"] >= FIRST_PRIOR_SEASON]["kickoff_utc"]
    t0 = pd.to_datetime(first, utc=True).min()
    done = allg["completed"].astype(bool) & ~allg["tie"].astype(bool)
    return int((done & (pd.to_datetime(allg["kickoff_utc"], utc=True) < t0)).sum())


def prior_gap(allg: pd.DataFrame, prior: pd.DataFrame, champion_prior: pd.DataFrame, cutoff) -> dict:
    """Diferença (em pontos percentuais) entre o prior do refit semanal e o do champion congelado, nos jogos completos
    da temporada mais recente com kickoff anterior ao corte."""
    import prospective as PR
    last = int(allg["season"].max())
    ok = allg["completed"].astype(bool) & ~allg["tie"].astype(bool) & ~PR.after_cutoff(allg["kickoff_utc"], cutoff).to_numpy() & (allg["season"] == last)
    ids = allg.loc[ok, "game_id"]
    a = prior[prior["game_id"].isin(ids)].drop_duplicates("game_id").set_index("game_id")["p_home_prior"]
    b = champion_prior[champion_prior["game_id"].isin(ids)].drop_duplicates("game_id").set_index("game_id")["p_home_prior"]
    both = pd.concat([a, b], axis=1, keys=["weekly", "champion"]).dropna()
    diff = 100.0 * (both["champion"] - both["weekly"])
    return {"season": last, "games": int(len(both)), "mean_abs_pp": float(diff.abs().mean()), "max_abs_pp": float(diff.abs().max()),
            "mean_signed_pp": float(diff.mean())}


def info_for(df: pd.DataFrame, build_id: str, counts: dict | None = None) -> dict:
    import prospective as PR
    cut = PR.cutoff_for(MODEL_KEY)
    post = PR.after_cutoff(df["kickoff_utc"], cut).to_numpy()
    test = (df["season"] >= TEST_SEASONS_FROM).to_numpy() & ~post
    return {"build_id": build_id, "rows": int(len(df)), "games": int(df["game_id"].nunique()),
            "seasons": [int(df["season"].min()), int(df["season"].max())], "cutoff_utc": cut,
            "rows_before_cutoff": int((~post).sum()), "rows_after_cutoff": int(post.sum()),
            "games_after_cutoff": int(df.loc[post, "game_id"].nunique()), "test_rows": int(test.sum()),
            "test_games": int(df.loc[test, "game_id"].nunique()), "win_rate": float(df["won"].mean()),
            "market_missing_rows": int(df["market_logit"].isna().sum()), **(counts or {})}


def modeled(df: pd.DataFrame, cutoff: str | None = None) -> pd.DataFrame:
    """Linhas do backtest, da seleção e do ajuste final: kickoff ANTES do corte (H-D19)."""
    import prospective as PR
    keep = ~PR.after_cutoff(df["kickoff_utc"], cutoff or PR.cutoff_for(MODEL_KEY)).to_numpy()
    return df[keep].reset_index(drop=True)


def splits_for(df: pd.DataFrame) -> list:
    return B.walk_forward_seasons(range(TEST_SEASONS_FROM, int(df["season"].max()) + 1), FIRST_TRAIN_SEASON)


def test_frame(df: pd.DataFrame, splits=None) -> pd.DataFrame:
    """Linhas de teste na ORDEM em que o harness as concatena (split a split): casa com os `oos_pred.json`."""
    splits = splits or splits_for(df)
    return pd.concat([B.split_frames(df, s)[1] for s in splits], ignore_index=True)


def row_ids(df: pd.DataFrame) -> list:
    return (df["game_id"].astype(str) + ":" + df["play_id"].astype("int64").astype(str)).tolist()


def ids_sha256(ids) -> str:
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()


# ------------------------------------------------------------------ modelos

class _Fitted:
    def __init__(self, params):
        self._p = params

    def predict(self, df):
        return pf.predict_params(self._p, df)

    def to_json(self):
        return self._p


def _y(df) -> np.ndarray:
    return df["won"].to_numpy(dtype="int64")


class _Fixed:
    """Baseline sem ajuste: `kind` do pyfunc com parâmetros fixos."""

    def columns(self):
        return [*pf.RAW_COLUMNS]

    def fit(self, train):
        return _Fitted(self.js())


class PriorOnly(_Fixed):
    """Baseline `prior_only`: a chance pré-jogo de quem tem a bola vencer, sem tempo nem placar."""
    name = "prior_only"

    def params(self):
        return {"kind": "prior_only", "p": "sigmoid(prior_logit)", "fits": "nada"}

    def js(self):
        return {"format": pf.FORMAT, "kind": "prior_only"}


class Formula(_Fixed):
    """Baseline `formula`: Φ(s / (σ√τ_ef)), σ = 13,5, τ_ef = max(τ, 1/3600); sem treino e sem prior."""
    name = "formula"

    def params(self):
        return {"kind": "formula", "sigma": SIGMA, "tau_floor": pf.TAU_FLOOR, "fits": "nada", "prior": "não usa"}

    def js(self):
        return {"format": pf.FORMAT, "kind": "formula", "sigma": SIGMA}


class FormulaPrior(_Fixed):
    """Baseline `formula_prior`: Φ((s + m·τ) / (σ√τ_ef)), m = σ·Φ⁻¹(prior de quem tem a bola); sem treino."""
    name = "formula_prior"

    def params(self):
        return {"kind": "formula_prior", "sigma": SIGMA, "tau_floor": pf.TAU_FLOOR, "fits": "nada",
                "m": "sigma * ppf(sigmoid(prior_logit))"}

    def js(self):
        return {"format": pf.FORMAT, "kind": "formula_prior", "sigma": SIGMA}


class NflverseWp:
    """Referência `nflverse_wp` (FORA da regra): coluna `wp` do nflverse. Esse modelo NÃO usa a linha de aposta (o ganho
    sobre ele vem do prior pré-jogo) e foi ajustado pelo nflverse, possivelmente com as nossas temporadas de teste.
    Nulo na jogada a prever é erro (não se inventa)."""
    name = "nflverse_wp"

    def params(self):
        return {"source": "coluna `wp` de `plays` (nflverse)", "fits": "nada", "note": "não usa a linha de aposta; modelo ajustado pelo nflverse"}

    def columns(self):
        return ["nflverse_wp"]

    def fit(self, train):
        def predict(df):
            p = df["nflverse_wp"].to_numpy(dtype="float64")
            if not np.isfinite(p).all():
                raise WpIngameError(f"{int((~np.isfinite(p)).sum())} jogada(s) sem `wp` do nflverse na referência")
            return p
        return _Fn(predict, {"note": "sem ajuste"})


class NflverseVegasWp:
    """Referência `nflverse_vegas_wp` (FORA da regra): coluna `vegas_wp` do nflverse, a `wp` deles com a linha de aposta
    (spread) como entrada; mesma perspectiva do `posteam`. É a comparação honesta para o prior pré-jogo. Nulo é erro."""
    name = "nflverse_vegas_wp"

    def params(self):
        return {"source": "coluna `vegas_wp` de `pbp` (nflverse)", "fits": "nada", "note": "usa a linha de aposta"}

    def columns(self):
        return ["nflverse_vegas_wp"]

    def fit(self, train):
        def predict(df):
            p = df["nflverse_vegas_wp"].to_numpy(dtype="float64")
            if not np.isfinite(p).all():
                raise WpIngameError(f"{int((~np.isfinite(p)).sum())} jogada(s) sem `vegas_wp` do nflverse na referência")
            return p
        return _Fn(predict, {"note": "sem ajuste"})


class MarketPrior:
    """Referência `market_prior` (FORA da regra): a `formula_prior` com o prior trocado pela probabilidade justa do
    moneyline de fechamento (remoção proporcional da margem). Sem par válido em jogo a prever é erro."""
    name = "market_prior"

    def params(self):
        return {"kind": "formula_prior", "sigma": SIGMA, "prior": "probabilidade justa do moneyline de fechamento",
                "fits": "nada"}

    def columns(self):
        return [*pf.RAW_COLUMNS, "market_logit"]

    def fit(self, train):
        js = {"format": pf.FORMAT, "kind": "formula_prior", "sigma": SIGMA}

        def predict(df):
            m = df["market_logit"].to_numpy(dtype="float64")
            if not np.isfinite(m).all():
                raise WpIngameError(f"{int((~np.isfinite(m)).sum())} jogada(s) sem par válido de moneyline em `market_prior`")
            return pf.predict_params(js, df.assign(prior_logit=m))
        return _Fn(predict, js)


class _Fn:
    def __init__(self, fn, js):
        self._fn, self._js = fn, js

    def predict(self, df):
        return self._fn(df)

    def to_json(self):
        return self._js


def fit_logit(train: pd.DataFrame, terms: list, c: float = LOGIT_C) -> dict:
    X = pf.design(train, terms)
    y = _y(train)
    if len(y) < 1000 or len(np.unique(y)) < 2:
        raise WpIngameError("poucas jogadas (ou uma só classe) para ajustar")
    mean, scale = X.mean(axis=0), X.std(axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    lr = LogisticRegression(C=c, solver="lbfgs", max_iter=MAX_ITER).fit((X - mean) / scale, y)
    if lr.n_iter_[0] >= MAX_ITER:
        raise WpIngameError(f"logística não convergiu em {MAX_ITER} iterações ({terms})")
    return {"format": pf.FORMAT, "kind": "logit", "terms": list(terms), "mean": [float(v) for v in mean],
            "scale": [float(v) for v in scale], "coef": [float(v) for v in lr.coef_[0]],
            "intercept": float(lr.intercept_[0]), "C": float(c), "n_train": int(len(y)), "train_rate": float(y.mean())}


class LogitModel:
    """Logística com intercepto sobre `TERMS[name]` (colunas padronizadas com média e desvio do treino)."""

    def __init__(self, name: str):
        self.name, self.terms = name, TERMS[name]

    def params(self):
        return {"kind": "logit", "terms": self.terms, "C": LOGIT_C, "fit_intercept": True, "max_iter": MAX_ITER,
                "late_suffix": "termo × (1 − τ)", "down": "indicadores de 2ª, 3ª e 4ª (1ª é a base)",
                "scaling": "média e desvio-padrão do treino", "rows": "1 jogada, peso 1"}

    def columns(self):
        return [*pf.RAW_COLUMNS]

    def fit(self, train):
        return _Fitted(fit_logit(train, self.terms))


def export_gbm(clf: HistGradientBoostingClassifier, features: list) -> dict:
    """Árvores do HistGradientBoostingClassifier (binário) em JSON puro, avaliadas por `pf.gbm_raw_score`."""
    if clf.n_trees_per_iteration_ != 1:
        raise WpIngameError("exportador só cobre classificação binária")
    trees = []
    for (pred,) in clf._predictors:
        n = pred.nodes
        if n["is_categorical"].any():
            raise WpIngameError("nó categórico não suportado")
        trees.append({"feature": [int(v) for v in n["feature_idx"]], "threshold": [float(v) for v in n["num_threshold"]],
                      "left": [int(v) for v in n["left"]], "right": [int(v) for v in n["right"]],
                      "is_leaf": [bool(v) for v in n["is_leaf"]], "value": [float(v) for v in n["value"]]})
    return {"format": pf.FORMAT, "kind": "gbm", "features": list(features),
            "baseline": float(np.ravel(clf._baseline_prediction)[0]), "trees": trees}


def monotonic_cst(features=GBM_FEATURES, monotone=MONOTONIC_FEATURES) -> list:
    return [1 if f in monotone else 0 for f in features]


def fit_gbm(train: pd.DataFrame, monotone: bool, features: list = GBM_FEATURES, check_rows: int = 2000) -> dict:
    X = pf.feature_matrix(train, features)
    y = _y(train)
    cst = monotonic_cst(features) if monotone else None
    clf = HistGradientBoostingClassifier(**GBM_PARAMS, monotonic_cst=cst).fit(X, y)
    params = export_gbm(clf, features)
    sample = train.iloc[np.linspace(0, len(train) - 1, min(check_rows, len(train))).astype(int)]
    got = pf.predict_params(params, sample)
    want = clf.predict_proba(pf.feature_matrix(sample, features))[:, 1]
    gap = float(np.max(np.abs(got - want)))
    if gap > GBM_EQUIV_TOL:
        raise WpIngameError(f"GBM exportado difere do sklearn em {gap:.2e} (> {GBM_EQUIV_TOL:g})")
    params.update({"n_train": int(len(y)), "train_rate": float(y.mean()), "hyperparams": GBM_PARAMS,
                   "monotonic_cst": dict(zip(features, cst)) if cst else None, "equivalence_max_abs_diff": gap})
    return params


class GbmModel:
    """`gbm_state_mono` / `gbm_state_free`: HistGradientBoostingClassifier de hiperparâmetros fixos, com ou sem
    restrição monotônica +1 em `score_differential`, `z` e `prior_logit`; exportado para JSON."""

    def __init__(self, name: str):
        self.name, self.monotone = name, name == "gbm_state_mono"

    def params(self):
        return {"kind": "gbm", "features": GBM_FEATURES, **GBM_PARAMS,
                "monotonic_cst": dict(zip(GBM_FEATURES, monotonic_cst())) if self.monotone else None,
                "rows": "1 jogada, peso 1",
                "export": "árvores em JSON, avaliadas em numpy; equivalência <= 1e-9 conferida a cada ajuste"}

    def columns(self):
        return [*pf.RAW_COLUMNS]

    def fit(self, train):
        return _Fitted(fit_gbm(train, self.monotone))


def make_models():
    candidates = [LogitModel("logit_score_time"), LogitModel("logit_state"), GbmModel("gbm_state_mono"), GbmModel("gbm_state_free")]
    return candidates, [PriorOnly(), Formula(), FormulaPrior()], [NflverseWp(), NflverseVegasWp(), MarketPrior()]


def selected_model(selected: str):
    match = [c for c in make_models()[0] if c.name == selected]
    if not match:
        raise WpIngameError(f"modelo selecionado {selected!r} não é um candidato")
    return match[0]


# ------------------------------------------------------------------ métricas por jogo, por faixa de tempo, bootstrap

def play_log_loss(y, p) -> np.ndarray:
    """Log loss por jogada (mesmo recorte de `metrics.log_loss_binary`)."""
    y, p = np.asarray(y, dtype="float64"), np.asarray(p, dtype="float64")
    return -(y * np.log(np.clip(p, M.EPS, 1 - M.EPS)) + (1 - y) * np.log(np.clip(1 - p, M.EPS, 1 - M.EPS)))


def play_brier(y, p) -> np.ndarray:
    return (np.asarray(p, dtype="float64") - np.asarray(y, dtype="float64")) ** 2


def game_mean_log_loss(test: pd.DataFrame, pred) -> float:
    """Log loss médio POR JOGO (média das médias dos jogos), a leitura "num jogo qualquer" (o pooled é "numa jogada")."""
    loss = pd.Series(play_log_loss(test["won"].to_numpy(), pred))
    return float(loss.groupby(test["game_id"].to_numpy()).mean().mean())


EXTRA_METRICS = {"game_mean_log_loss": game_mean_log_loss}


def band_mask(seconds, lo, hi) -> np.ndarray:
    s = np.asarray(seconds, dtype="float64")
    return (s > lo) & (s <= hi)


def _rows_metrics(y, p) -> dict:
    return {"n": int(len(y)), "log_loss": M.log_loss_binary(y, p), "brier": M.brier_binary(y, p), "ece": M.ece_binary(y, p),
            "pred_mean": float(np.mean(p)), "won_rate": float(np.mean(y))}


def wp_artifacts(test: pd.DataFrame, pred) -> dict:
    """Por modelo, sobre os testes concatenados: `by_season.json`, `by_time_band.json` (nota por faixa),
    `calibration.json` (decis pooled), `calibration_by_band.json` (decis por faixa e alertas do 4º quarto) e
    `oos_pred.json` (previsão walk-forward de cada jogada de teste, na ordem do harness, com o hash dos ids)."""
    pred = np.asarray(pred, dtype="float64")
    y = test["won"].to_numpy(dtype="float64")
    sec = test["game_seconds_remaining"].to_numpy(dtype="float64")
    seasons = []
    for s in sorted(test["season"].unique()):
        m = (test["season"] == s).to_numpy()
        seasons.append({"season": int(s), "games": int(test.loc[m, "game_id"].nunique()), **_rows_metrics(y[m], pred[m])})
    bands, cal_bands, alerts = [], [], []
    for label, lo, hi in BANDS:
        m = band_mask(sec, lo, hi)
        if not m.any():
            continue
        bands.append({"band": label, "from_exclusive": lo, "to_inclusive": hi, **_rows_metrics(y[m], pred[m])})
        cal = M.calibration_table(pred[m], y[m], bins=10, strategy="quantile")
        cal_bands.append({"band": label, "rows": cal.to_dict("records")})
        if label in FOURTH_QUARTER_BANDS:
            alerts += [{"band": label, "decile": int(r.bin) + 1, "n": int(r.n), "pred_mean": float(r.pred_mean),
                        "actual_mean": float(r.actual_mean), "diff": float(r.diff)}
                       for r in cal.itertuples() if r.n >= ALERT_MIN_N and abs(r.diff) > ALERT_GAP]
    cal_all = M.calibration_table(pred, y, bins=10, strategy="quantile")
    ids = row_ids(test)
    return {"by_season.json": {"rows": seasons}, "by_time_band.json": {"rows": bands},
            "calibration.json": {"rows": cal_all.to_dict("records")},
            "calibration_by_band.json": {"bands": cal_bands, "alerts": alerts, "alert_rule":
                                         f"4º quarto (<= 900 s): |observado − previsto| > {ALERT_GAP} em decis com n >= {ALERT_MIN_N}"},
            "oos_pred.json": {"n": int(len(pred)), "ids_sha256": ids_sha256(ids), "p": [float(v) for v in pred]}}


class GameBootstrap:
    """Bootstrap por JOGO (reamostra jogos inteiros, `reps` réplicas, semente fixa). O mesmo conjunto de réplicas serve a
    todas as comparações, que ficam PAREADAS. Estatística = razão das somas (métrica pooled por jogada)."""

    def __init__(self, game_ids, reps: int = BOOT_REPS, seed: int = BOOT_SEED):
        self.codes, uniques = pd.factorize(pd.Series(np.asarray(game_ids)))
        self.n_games = int(len(uniques))
        self.idx = np.random.default_rng(seed).integers(0, self.n_games, size=(reps, self.n_games))
        self.n_g = np.bincount(self.codes, minlength=self.n_games).astype("float64")

    def interval(self, per_play, mask=None, level: float = 0.95) -> dict:
        v = np.asarray(per_play, dtype="float64")
        w = np.ones(len(v)) if mask is None else np.asarray(mask, dtype="float64")
        S = np.bincount(self.codes, weights=v * w, minlength=self.n_games)
        N = np.bincount(self.codes, weights=w, minlength=self.n_games)
        den = N[self.idx].sum(axis=1)
        rep = np.where(den > 0, S[self.idx].sum(axis=1) / np.where(den > 0, den, 1.0), np.nan)
        a = (1 - level) / 2
        return {"point": float(S.sum() / N.sum()), "lo": float(np.nanquantile(rep, a)), "hi": float(np.nanquantile(rep, 1 - a)),
                "se": float(np.nanstd(rep)), "games": int((N > 0).sum()), "n": int(w.sum())}


# ------------------------------------------------------------------ porta de monotonicidade

def _grid(s, secs, prior_logit=0.0, yardline=75.0, down=1.0, ydstogo=10.0, to_pos=3.0, to_def=3.0, home=1.0) -> pd.DataFrame:
    s, secs = np.broadcast_arrays(np.asarray(s, dtype="float64"), np.asarray(secs, dtype="float64"))
    prior_logit = np.broadcast_to(np.asarray(prior_logit, dtype="float64"), s.shape)
    yardline = np.broadcast_to(np.asarray(yardline, dtype="float64"), s.shape)
    half = np.where(secs > 1800, secs - 1800, secs)
    n = len(s)
    return pd.DataFrame({"score_differential": s, "game_seconds_remaining": secs, "half_seconds_remaining": half,
                         "yardline_100": yardline, "down": np.full(n, down), "ydstogo": np.full(n, ydstogo),
                         "goal_to_go": np.zeros(n), "posteam_timeouts_remaining": np.full(n, to_pos),
                         "defteam_timeouts_remaining": np.full(n, to_def), "posteam_home_field": np.full(n, home),
                         "prior_logit": prior_logit})


def _max_drop(p: np.ndarray) -> tuple:
    """(maior queda entre vizinhos ao longo do eixo 0, índice), com `p` em (passos, ...)."""
    d = -(np.diff(p, axis=0))
    if d.size == 0:
        return 0.0, None
    i = np.unravel_index(int(np.argmax(d)), d.shape)
    return float(max(d.max(), 0.0)), [int(v) for v in i]


def monotonicity_report(params: dict, tol: float = MONO_TOL) -> dict:
    """Porta de monotonicidade (desenho §5.2). DECIDE (passa se nenhuma queda entre vizinhos > `tol`): a chance de
    quem tem a bola não cai quando `s` sobe (s de −24 a +24, passo 1, em cada τ de `MONO_SECONDS`; 1ª e 10 na linha
    de 25 própria, timeouts 3 x 3, mandante, prior 0,5) e não cai quando o prior sobe (prior de 5% a 95%, em
    s ∈ {−14, −7, 0, 7, 14} e cada τ). SÓ REPORTA: queda ao se aproximar do end zone adversário (1ª e 10) e subida da
    chance de quem lidera quando há mais tempo."""
    s_axis = np.arange(-24, 25, dtype="float64")
    secs = np.asarray(MONO_SECONDS, dtype="float64")
    S, T = np.meshgrid(s_axis, secs, indexing="ij")
    p = pf.predict_params(params, _grid(S.ravel(), T.ravel())).reshape(S.shape)
    score_drop, score_at = _max_drop(p)
    priors = np.round(np.arange(0.05, 0.9501, 0.05), 2)
    s_set = np.asarray([-14, -7, 0, 7, 14], dtype="float64")
    P, S2, T2 = np.meshgrid(priors, s_set, secs, indexing="ij")
    q = pf.predict_params(params, _grid(S2.ravel(), T2.ravel(), prior_logit=pf.logit(P.ravel()))).reshape(P.shape)
    prior_drop, prior_at = _max_drop(q)
    yards = np.arange(99, 10, -1, dtype="float64")  # 99 = próprio campo, 11 = perto do end zone adversário
    Y, S3, T3 = np.meshgrid(yards, np.asarray([-14, -7, 0, 7, 14], dtype="float64"), secs, indexing="ij")
    r = pf.predict_params(params, _grid(S3.ravel(), T3.ravel(), yardline=Y.ravel())).reshape(Y.shape)
    yard_drop, _ = _max_drop(r)
    lead = np.arange(1, 25, dtype="float64")
    L, T4 = np.meshgrid(lead, secs, indexing="ij")
    w = pf.predict_params(params, _grid(L.ravel(), T4.ravel())).reshape(L.shape)
    order = np.argsort(secs)  # mais tempo restante = colunas à direita: a chance de quem lidera não deve subir
    rise = float(max((np.diff(w[:, order], axis=1)).max(), 0.0))
    return {"passes": bool(score_drop <= tol and prior_drop <= tol), "tolerance": tol,
            "score_max_drop": score_drop, "score_worst_at": score_at, "prior_max_drop": prior_drop, "prior_worst_at": prior_at,
            "yardline_max_drop_report_only": yard_drop, "more_time_lead_max_rise_report_only": rise,
            "grid": {"score": [-24, 24], "seconds": list(MONO_SECONDS), "prior": [0.05, 0.95], "timeouts": [3, 3]}}


# ------------------------------------------------------------------ regra de seleção do desenho

def choose(ll: dict, gate: dict, tie_ci) -> dict:
    """Regra do desenho (§3.3), sobre o log loss pooled `ll` {modelo: valor}, a porta `gate` {candidato: passou} e
    `tie_ci(logit, gbm)` -> (lo, hi) do IC pareado de `ll[logit] − ll[gbm]` por bootstrap de jogos.

    1. Só candidatos que passam na porta de monotonicidade podem ser champion.
    2. Menor log loss pooled entre eles.
    3. Desempate: se o escolhido é GBM e o melhor logístico elegível fica a menos de 0,001 de log loss dele e o IC
       pareado da diferença inclui zero, o champion é o logístico.
    4. Precisa bater o melhor baseline (o menor log loss entre os três); senão "none"."""
    best_base = min(BASELINES, key=lambda b: (ll[b], b))
    eligible = sorted([c for c in CANDIDATES if gate.get(c)], key=lambda c: (ll[c], c))
    out = {"best_baseline": best_base, "best_baseline_log_loss": ll[best_base], "eligible": eligible,
           "gate": {c: bool(gate.get(c)) for c in CANDIDATES}, "ranking": sorted(CANDIDATES, key=lambda c: (ll[c], c)),
           "tiebreak": {"applied": False}}
    if not eligible:
        return {**out, "selected": "none", "beats_baselines": False, "reason": "nenhum candidato passou na porta de monotonicidade"}
    champ = eligible[0]
    if champ in GBMS:
        logits = [c for c in eligible if c in LOGITS]
        if logits:
            lg = logits[0]
            lo, hi = tie_ci(lg, champ)
            margin = ll[lg] - ll[champ]
            applied = bool(margin < TIE_MARGIN and lo <= 0.0 <= hi)
            out["tiebreak"] = {"applied": applied, "gbm": champ, "logit": lg, "margin_log_loss": margin, "threshold": TIE_MARGIN,
                               "ci_lo": lo, "ci_hi": hi, "ci_includes_zero": bool(lo <= 0.0 <= hi)}
            if applied:
                champ = lg
    beats = bool(ll[champ] < ll[best_base])
    return {**out, "selected": champ if beats else "none", "chosen_before_baseline_check": champ, "beats_baselines": beats,
            "reason": None if beats else f"{champ} não bate o melhor baseline ({best_base})"}


# ------------------------------------------------------------------ backtest

def code_paths() -> list:
    return [CODE_PATH, MODULE_PATH, WP.MODULE_PATH, WP.CODE_PATH]


def run(df: pd.DataFrame, data_id: str, force: bool = False, splits=None) -> B.BacktestResult:
    candidates, baselines, references = make_models()
    return B.run_backtest(TASK, candidates, baselines, splits or splits_for(df), df,
                          B.SelectionRule(metric="log_loss", min_improvement=0.0), data_id, SEED, code_paths(),
                          force=force, references=references, extra_metrics=EXTRA_METRICS,
                          extra_artifacts=wp_artifacts, data_columns=EXTRA_COLUMNS)


def backtest_scope(parent_run_id: str, test: pd.DataFrame, home=None) -> pd.DataFrame:
    """Restringe `test` aos jogos que já existiam no build do backtest `parent_run_id` (tag `data_id`).

    O backtest publicado é um artefato FIXO daquela execução: jogos que chegam depois do build dele e antes do corte
    (semanas seguintes de 2026) não fazem parte do backtest nem da avaliação prospectiva, então não entram na
    conferência do hash. O histórico DENTRO do recorte continua conferido por `oos_array`."""
    import features
    from hubpaths import hub_home
    data_id = MlflowClient().get_run(parent_run_id).data.tags.get("data_id")
    if not data_id:
        return test
    try:
        games = features.load_tables(data_id, Path(home) if home else hub_home())["games"].to_pandas()
    except Exception as exc:
        raise WpIngameError(f"build {str(data_id)[:12]} do backtest {parent_run_id[:8]} indisponível para delimitar o recorte: {exc}") from exc
    known = set(games.loc[games["completed"].astype(bool), "game_id"])
    return test[test["game_id"].isin(known)].reset_index(drop=True)


def oos_array(parent_run_id: str, model: str, test: pd.DataFrame) -> np.ndarray:
    """Previsões walk-forward de `model` no pai, conferidas contra os ids das linhas de `test` (hash)."""
    path = MlflowClient().download_artifacts(parent_run_id, f"extras/{model}/oos_pred.json")
    d = json.loads(Path(path).read_text())
    if d["n"] != len(test) or d["ids_sha256"] != ids_sha256(row_ids(test)):
        raise WpIngameError(
            f"`oos_pred.json` de {model} não casa com as linhas de teste dentro do recorte do backtest {parent_run_id[:8]}: "
            "os dados históricos desse recorte mudaram (reescrita do nflverse ou do build). Não refaça o backtest para "
            "fazer isto passar: refazê-lo exige decisão registrada (docs/plans/model-hub-v1/DECISIONS.md)")
    return np.asarray(d["p"], dtype="float64")


def oos_predictions(parent_run_id: str, model: str, mdf: pd.DataFrame, home=None) -> dict:
    t = backtest_scope(parent_run_id, test_frame(mdf), home)
    return dict(zip(row_ids(t), oos_array(parent_run_id, model, t)))


def finalize(res: B.BacktestResult, mdf: pd.DataFrame, final_params: dict | None = None) -> dict:
    """Aplica a regra de seleção do DESENHO ao backtest `res` (porta de monotonicidade, desempate, baselines), grava o
    artefato `design_selection.json` no pai e sobrescreve as tags `selected_model` e `beats_baselines`. Idempotente."""
    t0 = time.time()
    test = test_frame(mdf)
    names = list(res.roles)
    preds = {n: oos_array(res.parent_run_id, n, test) for n in names}
    y = test["won"].to_numpy(dtype="float64")
    sec = test["game_seconds_remaining"].to_numpy(dtype="float64")
    losses = {n: play_log_loss(y, p) for n, p in preds.items()}
    briers = {n: play_brier(y, p) for n, p in preds.items()}
    ll = {n: float(losses[n].mean()) for n in names}
    for n in names:  # as previsões guardadas reproduzem o pooled do harness
        if abs(ll[n] - res.pooled[n]["log_loss"]) > 1e-9:
            raise WpIngameError(f"log loss recalculado de {n} ({ll[n]:.10f}) difere do pooled do harness ({res.pooled[n]['log_loss']:.10f})")
    boot = GameBootstrap(test["game_id"].to_numpy())

    def diff_ci(a, b, per="ll", mask=None):
        src = losses if per == "ll" else briers
        return boot.interval(src[a] - src[b], mask)

    final_params = final_params or {c.name: c.fit(mdf).to_json() for c in make_models()[0]}
    mono = {c: monotonicity_report(final_params[c]) for c in CANDIDATES}
    gate = {c: mono[c]["passes"] for c in CANDIDATES}

    def tie_ci(lg, gbm):
        r = diff_ci(lg, gbm)
        return r["lo"], r["hi"]

    decision = choose(ll, gate, tie_ci)
    sel = decision["selected"]
    ref_model = sel if sel != "none" else decision["ranking"][0]
    comparisons = {"model": ref_model, "unit": "diferença do log loss pooled por jogada (modelo − outro); negativa = o modelo é melhor",
                   "bootstrap": {"unit": "jogo", "reps": BOOT_REPS, "seed": BOOT_SEED, "level": 0.95, "paired": True},
                   "pooled": {}, "by_band": {}}
    for other in [b for b in BASELINES] + list(REFERENCES):
        comparisons["pooled"][other] = {"log_loss": diff_ci(ref_model, other), "brier": diff_ci(ref_model, other, "brier")}
    comparisons["pooled"]["best_baseline"] = {"name": decision["best_baseline"],
                                              "log_loss": diff_ci(ref_model, decision["best_baseline"])}
    for other in ("formula_prior", "nflverse_wp", "nflverse_vegas_wp", "market_prior"):
        comparisons["by_band"][other] = {}
        for label, lo, hi in BANDS:
            m = band_mask(sec, lo, hi)
            comparisons["by_band"][other][label] = {"log_loss": diff_ci(ref_model, other, "ll", m),
                                                    "brier": diff_ci(ref_model, other, "brier", m)}
    comparisons["gbm_free_minus_mono"] = diff_ci("gbm_state_free", "gbm_state_mono")
    comparisons["logit_state_minus_logit_score_time"] = diff_ci("logit_state", "logit_score_time")
    pooled_ci = {n: boot.interval(losses[n]) for n in names}
    out = {"design": "H-D19", "decision": decision, "monotonicity": mono, "comparisons": comparisons,
           "pooled_log_loss_ci": pooled_ci, "harness_selected_model": res.selected_model, "test_rows": int(len(test)),
           "test_games": boot.n_games, "seconds": time.time() - t0,
           "rule_text": ("menor log loss pooled por jogada em 2018..corte entre os candidatos que passam na porta de "
                         "monotonicidade; desempate: se o melhor GBM supera o melhor logístico por < 0,001 e o IC pareado "
                         "por bootstrap de jogos inclui zero, vale o logístico; precisa bater o melhor baseline")}
    hubtrack.log_json(res.parent_run_id, out, "design_selection.json")
    hubtrack.set_tags(res.parent_run_id, {"selected_model": sel, "beats_baselines": str(decision["beats_baselines"]).lower(),
                                          "harness_selected_model": res.selected_model, "design_selection": "H-D19"})
    return out


# ------------------------------------------------------------------ parent, registro e previsão

def latest_parent(only_beating: bool = False, data_id: str | None = None):
    hubtrack.configure()
    exp_id = hubtrack.experiment(EXP_KEY)
    flt = "tags.role = 'parent' and attributes.status = 'FINISHED' and tags.design_selection = 'H-D19'"
    if only_beating:
        flt += " and tags.beats_baselines = 'true'"
    if data_id is not None:
        flt += f" and tags.data_id = '{data_id}'"
    runs = MlflowClient().search_runs([exp_id], filter_string=flt, order_by=["attributes.start_time DESC"], max_results=1)
    if not runs:
        raise WpIngameError("nenhum backtest FINISHED com a regra do desenho aplicada" + (" que bateu os baselines" if only_beating else "")
                            + (f" para o build {data_id[:12]}" if data_id else "") + " em hub-wp-ingame; rode `backtest wp_ingame`")
    return runs[0]


def pregame_reference():
    """Versão e params_sha256 do `hub-wp-pregame@champion` (o prior depois do corte); None se não houver."""
    try:
        hubtrack.configure()
        mv = MlflowClient().get_model_version_by_alias(hubtrack.experiment_name(WP.EXP_KEY), "champion")
        return {"model": hubtrack.experiment_name(WP.EXP_KEY), "champion_version": str(mv.version),
                "params_sha256": mv.tags.get("params_sha256")}
    except Exception:
        return None


def register(df: pd.DataFrame, info: dict, source_run_id: str | None = None) -> dict:
    import register as R
    src = source_run_id or latest_parent(only_beating=True).info.run_id
    run_ = MlflowClient().get_run(src)
    if run_.data.tags.get("data_id") != info["build_id"]:
        raise WpIngameError(f"o backtest {src[:8]} usou data_id {run_.data.tags.get('data_id')!r}, o build atual é "
                            f"{info['build_id']!r}: rode `backtest wp_ingame` de novo")
    selected = run_.data.tags.get("selected_model")
    model = selected_model(selected)
    params = dict(model.fit(df).to_json())
    ref = pregame_reference()
    if ref:
        params["prior_source"] = {**ref, "after_cutoff": "champion congelado", "before_cutoff": "refit semanal expansivo (logit_combo)"}
    example = pf.raw_frame(df.tail(5))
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
    with tempfile.TemporaryDirectory(prefix="hub-wp-ingame-") as tmp:
        local = mlflow.artifacts.download_artifacts(artifact_uri=f"models:/{name}@champion", dst_path=tmp)
        found = [Path(r) / f for r, _d, fs in os.walk(local) for f in fs if f == "params.json"]
        if len(found) != 1:
            raise WpIngameError(f"params.json do champion: {len(found)} arquivos")
        return json.loads(found[0].read_text()), mv


def plays_with_p(df: pd.DataFrame, params: dict, oos: dict, cutoff) -> pd.DataFrame:
    """Uma linha por jogada com `p_pos`, `p_home` e `p_source`: `walk_forward` (teste do backtest),
    `champion_prospective` (kickoff >= corte) ou `champion_in_sample`."""
    import prospective as PR
    p = pf.predict_params(params, df)
    ids = row_ids(df)
    is_oos = np.array([i in oos for i in ids])
    p[is_oos] = np.array([oos[i] for i, o in zip(ids, is_oos) if o], dtype="float64")
    post = PR.after_cutoff(df["kickoff_utc"], cutoff).to_numpy()
    source = np.where(is_oos, "walk_forward", np.where(post, "champion_prospective", "champion_in_sample"))
    out = df[["game_id", "play_id", "season", "week", "kickoff_utc", "posteam", "qtr", "game_seconds_remaining",
              "score_differential", "won", "prior_source"]].copy()
    out["p_pos"] = p
    out["p_home"] = np.where(df["pos_is_home"].to_numpy() == 1.0, p, 1.0 - p)
    out["p_source"] = source
    return out.reset_index(drop=True)


def predict_all(df: pd.DataFrame, info: dict, home) -> Path:
    params, mv = champion_params()
    selected = mv.tags.get("selected_model")
    if hubtrack.sha256_json(selected_model(selected).params()) != mv.tags.get("hyperparams_sha256"):
        raise WpIngameError("hiperparâmetros do código diferem dos do champion: rode `register wp_ingame` de novo")
    src = mv.tags.get("source_run_id")
    oos = oos_predictions(src, selected, modeled(df), home)
    out = plays_with_p(df, params, oos, info["cutoff_utc"])
    d = Path(home) / "predictions" / MODEL_KEY / info["build_id"]
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "plays_wp.parquet.tmp"
    out.to_parquet(tmp, index=False)
    os.replace(tmp, d / "plays_wp.parquet")
    meta = {"build_id": info["build_id"], "model": f"{hubtrack.experiment_name(EXP_KEY)}@{mv.version}", "selected_model": selected,
            "source_run_id": src, "rows": int(len(out)), "games": int(out["game_id"].nunique()),
            "by_source": {k: int(v) for k, v in out["p_source"].value_counts().items()}, "cutoff_utc": info["cutoff_utc"],
            "scope": "regulação de jogos encerrados com vencedor, 2013+; prorrogação, empates e jogadas sem prior ficam de fora (lacuna)"}
    (d / "meta.json").write_text(json.dumps(meta, indent=2))
    return d / "plays_wp.parquet"


# ------------------------------------------------------------------ avaliação prospectiva (H-D19)

def prospective_eval(build_id, home, cutoff) -> dict:
    """Champion congelado nas jogadas de jogos com kickoff >= `cutoff` (prior: o champion do `hub-wp-pregame`).
    Referência (fora da regra): os três baselines. Erros-padrão por bootstrap de jogos."""
    from hubpaths import hub_home
    import prospective as PR
    home = Path(home) if home else hub_home()
    df, info = load_rows(build_id, home)
    post = df[PR.after_cutoff(df["kickoff_utc"], cutoff).to_numpy()].reset_index(drop=True)
    out = {"n": int(len(post)), "unit": "jogadas (jogos encerrados)", "games": int(post["game_id"].nunique()),
           "build_id": info["build_id"], "metrics": {}, "reference": {}, "data_fingerprint": None}
    if len(post) == 0:
        return out
    params, _mv = champion_params()
    p = pf.predict_params(params, post)
    y = post["won"].to_numpy(dtype="float64")
    boot = GameBootstrap(post["game_id"].to_numpy())
    out["metrics"] = {"log_loss": M.log_loss_binary(y, p), "brier": M.brier_binary(y, p), "ece": M.ece_binary(y, p),
                      "game_mean_log_loss": game_mean_log_loss(post, p),
                      "log_loss_se_bootstrap_games": boot.interval(play_log_loss(y, p))["se"]}
    for name, model in zip(BASELINES, make_models()[1]):
        q = model.fit(post).predict(post)
        out["reference"][f"{name}.log_loss"] = M.log_loss_binary(y, q)
        out["reference"][f"{name}.brier"] = M.brier_binary(y, q)
    out["data_fingerprint"] = B.data_fingerprint(post, ["game_id", "play_id", "won", *pf.RAW_COLUMNS])
    return out


# ------------------------------------------------------------------ cartão

PURPOSE = ("Estimar, para cada jogada de scrimmage de um jogo JÁ ENCERRADO, a chance de o time com a bola vencer o jogo, "
           "dado o estado antes do snap (placar, tempo, posse, campo, descida e distância, timeouts, mando) e a força dos "
           "times antes do jogo (o prior do `hub-wp-pregame`). É descritivo: serve para a curva de chance de vitória de "
           "cada jogo e, numa v2 futura, como base da decisão de 4ª descida no fim de jogo. NÃO prevê jogo futuro, não vê "
           "nada ao vivo e não é conselho de aposta.")


def limitations(info: dict) -> list:
    gap = info.get("prior_vs_champion")
    gap_txt = (f" Nos {gap['games']} jogos completos de {gap['season']}, o prior do refit semanal difere do champion "
               f"congelado em {gap['mean_abs_pp']:.2f} pp em média (máximo {gap['max_abs_pp']:.2f} pp)."
               if gap else " A diferença entre o prior do refit semanal e o do champion congelado não foi medida nesta execução.")
    return [
        "Só regulação de jogos com vencedor, de 2013 em diante. Ficam de fora e são contados: "
        f"{info.get('tie_games', '?')} jogos empatados ({info.get('tie_plays', '?')} jogadas), "
        f"{info.get('overtime_plays', '?')} jogadas de prorrogação e {info.get('before_first_season_plays', '?')} jogadas de "
        "2011-2012 (só servem para ajustar o prior). O modelo não publica nada em prorrogação.",
        f"Prior pré-jogo fora da amostra: a especificação `logit_combo` do `hub-wp-pregame` é reajustada a cada semana só com "
        f"jogos de kickoff anterior (a 1ª semana de 2013 usa {info.get('prior_games_train_n_min', '?')} jogos de 2011-2012), tanto no treino "
        "quanto no teste. Depois do corte o prior é o champion congelado, ajustado até a semana 12 de 2026." + gap_txt,
        "A especificação `logit_combo` foi escolhida no backtest pré-jogo de 2018+, que coincide com os anos de teste deste "
        "modelo. Isso não vaza resultado de jogo para a feature de jogo, mas é uma escolha feita olhando esses anos "
        "(ganhos de ordem de milésimo entre 5 candidatos).",
        "As jogadas de um mesmo jogo não são independentes (efeito de desenho de ~78 medido com o `wp` do nflverse). "
        "Todo intervalo e toda comparação usa bootstrap por jogo (2.000 réplicas, semente 0, pareado); diferenças de "
        "poucos milésimos só aparecem com a comparação pareada. Uma jogada, peso 1.",
        "`nflverse_wp` e `nflverse_vegas_wp` são REFERÊNCIAS fora da regra. A `wp` do nflverse não usa a linha de aposta: o "
        "ganho do modelo sobre ela vem do prior pré-jogo e se concentra no início do jogo. Contra a `vegas_wp` (a do nflverse "
        "com a linha de aposta) o modelo perde em todas as temporadas e faixas de tempo. Nos últimos 2 minutos o modelo "
        f"subestima quem lidera. Empates ({info.get('tie_games', '?')} jogos) são excluídos e jogos com prorrogação são rotulados pelo vencedor final. "
        "`market_prior` é a fórmula com o prior trocado "
        "pelo moneyline de fechamento: o mercado nunca é feature (H-D12) e a diferença modelo − referência não é "
        "vantagem, edge nem valor.",
        "Não vê lesões, quarterback em campo nem as decisões táticas; o fim de jogo (ajoelhar, spike, timeouts) entra só "
        "pelos números do estado. Mudanças de regra e de ritmo (kickoff 2024/2025, de 149 para 142 jogadas por jogo, "
        "prorrogação com duas posses) aparecem na calibração por temporada.",
        "`no_play`, ajoelhar e spike ficam nas linhas com o mesmo peso (o estado antes do snap é real e conhecido).",
        "A porta de monotonicidade é avaliada no ajuste final (o que seria registrado); a regra de seleção do desenho é "
        "aplicada depois do harness, sobre as previsões walk-forward guardadas (`design_selection.json` no pai).",
        f"Corte próprio (H-D19): {info['cutoff_utc']}, antes do 1º kickoff da semana 16 de 2026. Backtest, seleção e ajuste "
        "final usam só jogadas anteriores; as posteriores (~61 jogos) são a avaliação prospectiva do champion congelado, que "
        "só detecta descalibração grosseira (erro-padrão do log loss pooled da ordem de 0,045).",
    ]


def _artifact(client, parent_run_id: str, model: str, name: str):
    try:
        return json.loads(Path(client.download_artifacts(parent_run_id, f"extras/{model}/{name}")).read_text())
    except Exception:
        return None


def _ci(r: dict, digits: int = 4) -> str:
    return f"{r['point']:+.{digits}f} [{r['lo']:+.{digits}f}; {r['hi']:+.{digits}f}]"


def card_text(parent_run_id: str, info: dict) -> str:
    import card
    client = MlflowClient()
    run_ = client.get_run(parent_run_id)
    sel = run_.data.tags.get("selected_model", "none")
    cfg = json.loads(Path(client.download_artifacts(parent_run_id, "config.json")).read_text())
    models = {m["name"]: m for m in cfg["models"]}
    try:
        ds = json.loads(Path(client.download_artifacts(parent_run_id, "design_selection.json")).read_text())
    except Exception:
        ds = None
    extra = ["## Hiperparâmetros fixos", "", "| modelo | papel | parâmetros |", "|---|---|---|"]
    for n, m in sorted(models.items(), key=lambda kv: (kv[1]["role"], kv[0])):
        extra.append(f"| `{n}` | {m['role']} | `{json.dumps(m['params'], ensure_ascii=False, sort_keys=True)}` |")
    extra.append("")
    if ds:
        d = ds["decision"]
        extra += ["## Regra de seleção do desenho (H-D19) e decisão", "", f"- Regra: {ds['rule_text']}.",
                  f"- Selecionado pela regra do desenho: `{d['selected']}` (o harness, sem porta nem desempate, escolheria "
                  f"`{ds['harness_selected_model']}`).",
                  f"- Melhor baseline: `{d['best_baseline']}` (log loss pooled {d['best_baseline_log_loss']:.5f}); "
                  f"bate os baselines: {'sim' if d['beats_baselines'] else 'não'}.", ""]
        tb = d["tiebreak"]
        if tb.get("gbm"):
            extra += [f"- Desempate GBM x logística: GBM `{tb['gbm']}` x logística `{tb['logit']}`; log loss da logística − GBM = "
                      f"{tb['margin_log_loss']:+.5f} (limite {tb['threshold']}); IC95% pareado por jogo [{tb['ci_lo']:+.5f}; "
                      f"{tb['ci_hi']:+.5f}] {'inclui' if tb['ci_includes_zero'] else 'não inclui'} zero; "
                      f"{'APLICADO: vale a logística' if tb['applied'] else 'não aplicado'}.", ""]
        extra += ["| candidato | log loss pooled | IC95% (jogos) | porta de monotonicidade | queda máx. em `s` | queda máx. no prior | elegível |",
                  "|---|---|---|---|---|---|---|"]
        for c in d["ranking"]:
            mo, ci = ds["monotonicity"][c], ds["pooled_log_loss_ci"][c]
            extra.append(f"| `{c}`{' **(selecionado)**' if c == sel else ''} | {ci['point']:.5f} | [{ci['lo']:.5f}; {ci['hi']:.5f}] | "
                         f"{'passa' if mo['passes'] else 'FALHA'} | {mo['score_max_drop']:.5f} | {mo['prior_max_drop']:.5f} | "
                         f"{'sim' if c in d['eligible'] else 'não'} |")
        extra += ["", f"Porta (§5.2): queda máxima tolerada {ds['monotonicity'][CANDIDATES[0]]['tolerance']} entre vizinhos da grade; "
                  "reportados sem decidir: queda ao se aproximar do end zone adversário e subida da chance de quem lidera com mais tempo.", ""]
        extra += ["| candidato | queda máx. ao se aproximar do end zone (1ª e 10) | subida máx. do líder com mais tempo |", "|---|---|---|"]
        extra += [f"| `{c}` | {ds['monotonicity'][c]['yardline_max_drop_report_only']:.5f} | "
                  f"{ds['monotonicity'][c]['more_time_lead_max_rise_report_only']:.5f} |" for c in d["ranking"]]
        extra.append("")
        cmp_ = ds["comparisons"]
        extra += [f"## Comparação pareada de `{cmp_['model']}` (bootstrap por jogo, {cmp_['bootstrap']['reps']} réplicas, semente "
                  f"{cmp_['bootstrap']['seed']})", "", f"Diferença (modelo − outro) do log loss e do Brier pooled por jogada; "
                  "negativa = o modelo é melhor. Entre colchetes, IC95%.", "",
                  "| outro | log loss | Brier |", "|---|---|---|"]
        for o in [*BASELINES, *REFERENCES]:
            r = cmp_["pooled"][o]
            extra.append(f"| `{o}`{' (referência, fora da regra)' if o in REFERENCES else ''} | {_ci(r['log_loss'])} | {_ci(r['brier'])} |")
        extra += ["", f"Custo da restrição monotônica (`gbm_state_free` − `gbm_state_mono`): {_ci(cmp_['gbm_free_minus_mono'])}. "
                  f"Estado e jogada (`logit_state` − `logit_score_time`): {_ci(cmp_['logit_state_minus_logit_score_time'])}.", ""]
    cols = [m for m in (sel if sel != "none" else None, "formula_prior", "nflverse_wp", "nflverse_vegas_wp", "market_prior") if m and m in models]
    series = {c: {r["season"]: r for r in (_artifact(client, parent_run_id, c, "by_season.json") or {"rows": []})["rows"]} for c in cols}
    if cols and all(series.values()):
        extra += ["## Por temporada de teste", "", "| temporada | jogos | taxa de vitória da posse | " +
                  " | ".join(f"`{c}` previsto | `{c}` log loss | `{c}` brier" for c in cols) + " |",
                  "|---|---|---|" + "---|---|---|" * len(cols)]
        for s in sorted(series[cols[0]]):
            r0 = series[cols[0]][s]
            extra.append(f"| {s} | {r0['games']} | {r0['won_rate']:.3f} | " + " | ".join(
                f"{series[c][s]['pred_mean']:.3f} | {series[c][s]['log_loss']:.4f} | {series[c][s]['brier']:.4f}" for c in cols) + " |")
        extra.append("")
    bands = {c: {r["band"]: r for r in (_artifact(client, parent_run_id, c, "by_time_band.json") or {"rows": []})["rows"]} for c in cols}
    if cols and all(bands.values()):
        extra += ["## Por faixa de tempo restante (segundos de jogo)", "",
                  "| faixa | n | " + " | ".join(f"`{c}` log loss | `{c}` brier | `{c}` ECE" for c in cols) + " |",
                  "|---|---|" + "---|---|---|" * len(cols)]
        for label, _lo, _hi in BANDS:
            if label in bands[cols[0]]:
                extra.append(f"| {label} | {bands[cols[0]][label]['n']} | " + " | ".join(
                    f"{bands[c][label]['log_loss']:.4f} | {bands[c][label]['brier']:.4f} | {bands[c][label]['ece']:.4f}" for c in cols) + " |")
        extra.append("")
        if ds:
            extra += [f"Diferença pareada do log loss de `{ds['comparisons']['model']}` contra a referência, por faixa (IC95% por jogo; "
                      "negativa = o modelo é melhor; `nflverse_wp` não usa a linha de aposta; `nflverse_vegas_wp` usa):", "",
                      "| faixa | vs `formula_prior` | vs `nflverse_wp` | vs `nflverse_vegas_wp` | vs `market_prior` |", "|---|---|---|---|---|"]
            for label, _lo, _hi in BANDS:
                bb = ds["comparisons"]["by_band"]
                if label in bb["formula_prior"]:
                    extra.append(f"| {label} | " + " | ".join(_ci(bb[o][label]["log_loss"]) for o in ("formula_prior", "nflverse_wp", "nflverse_vegas_wp", "market_prior")) + " |")
            extra.append("")
    if sel != "none":
        cb = _artifact(client, parent_run_id, sel, "calibration_by_band.json")
        if cb:
            alerts = cb["alerts"]
            extra += [f"## 4º quarto: calibração em decis de `{sel}` (pooled, 2018+)", ""]
            extra += ([f"> **ALERTA**: {len(alerts)} decil(is) com |observado − previsto| > {ALERT_GAP} e n >= {ALERT_MIN_N} em faixas do 4º "
                       "quarto: " + "; ".join(f"{a['band']} decil {a['decile']} (n={a['n']}, previsto {a['pred_mean']:.3f}, observado "
                                              f"{a['actual_mean']:.3f})" for a in alerts), ""] if alerts else
                      [f"Nenhum alerta ({cb['alert_rule']}).", ""])
            for b in cb["bands"]:
                if b["band"] in FOURTH_QUARTER_BANDS:
                    extra += [f"Faixa {b['band']} s:", "", "| decil | n | previsto médio | observado | observado − previsto |", "|---|---|---|---|---|"]
                    extra += [f"| {r['bin'] + 1} | {r['n']} | {r['pred_mean']:.3f} | {r['actual_mean']:.3f} | {r['diff']:+.3f} |" for r in b["rows"]]
                    extra.append("")
        cal = _artifact(client, parent_run_id, sel, "calibration.json")
        if cal:
            extra += [f"## Calibração por decis: `{sel}` (pooled)", "",
                      "| decil | n | previsto médio | observado | observado − previsto |", "|---|---|---|---|---|"]
            extra += [f"| {r['bin'] + 1} | {r['n']} | {r['pred_mean']:.3f} | {r['actual_mean']:.3f} | {r['diff']:+.3f} |" for r in cal["rows"]]
            extra.append("")
    try:
        name = hubtrack.experiment_name(EXP_KEY)
        mv = client.get_model_version_by_alias(name, "champion")
        params, _ = champion_params()
        extra += [f"## Champion (`{name}@{mv.version}`, `{mv.tags.get('selected_model')}`)", ""]
        if params["kind"] == "logit":
            extra += ["Log-odds de a posse vencer por desvio-padrão do treino de cada coluna.", "",
                      "| termo | média | desvio | coeficiente |", "|---|---|---|---|"]
            extra += [f"| `{c}` | {m:.3f} | {s:.3f} | {b:+.4f} |" for c, m, s, b in zip(params["terms"], params["mean"], params["scale"], params["coef"])]
            extra.append(f"| intercepto | | | {params['intercept']:+.4f} |")
        elif params["kind"] == "gbm":
            extra += [f"{len(params['trees'])} árvores em JSON; restrição monotônica: {params.get('monotonic_cst')}; diferença máxima "
                      f"para o sklearn no ajuste: {params['equivalence_max_abs_diff']:.1e}."]
        extra += ["", f"Linhas no ajuste: {params['n_train']}. `params_sha256`: `{mv.tags.get('params_sha256')}`.", ""]
        if params.get("prior_source"):
            ps = params["prior_source"]
            extra += [f"Prior depois do corte: `{ps['model']}` versão {ps['champion_version']} (params_sha256 `{ps['params_sha256']}`).", ""]
    except Exception:
        extra += ["## Registro", "", "- nenhuma versão `champion` registrada ainda.", ""]
    dd = [f"- Jogadas elegíveis em `plays`: {info.get('eligible_plays', '?')} em {info.get('eligible_games', '?')} jogos.",
          f"- Fora, contadas: jogo sem resultado {info.get('incomplete_plays', '?')} jogadas; empates {info.get('tie_plays', '?')} jogadas "
          f"({info.get('tie_games', '?')} jogos); prorrogação {info.get('overtime_plays', '?')}; antes de 2013 {info.get('before_first_season_plays', '?')}; "
          f"sem prior {info.get('without_prior_plays', '?')}; feature nula {info.get('null_features_plays', '?')}.",
          f"- Linhas pontuadas: {info['rows']} em {info['games']} jogos (teste 2018..corte: {info['test_rows']} jogadas em {info['test_games']} jogos); "
          f"taxa de vitória de quem tem a bola {info['win_rate']:.4f}.", ""]
    extra = ["## Contagens dos dados", "", *dd, *extra]
    return card.render_card(parent_run_id, PURPOSE, limitations(info), "\n".join(extra))


# ------------------------------------------------------------------ comandos do CLI

def _data(args, with_gap: bool = False):
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    df, info = load_rows(getattr(args, "build", None), home, with_gap=with_gap)
    return df, info, home


def _print_pooled(res: B.BacktestResult):
    cols = ["log_loss", "brier", "ece", "auc", "game_mean_log_loss"]
    print(f"{'modelo':18s} {'papel':10s} {'n':>8s} " + " ".join(f"{c:>18s}" for c in cols))
    for name, d in sorted(res.pooled.items(), key=lambda kv: kv[1]["log_loss"]):
        print(f"{name:18s} {res.roles[name]:10s} {int(d['n']):8d} " + " ".join(f"{d.get(c, float('nan')):18.5f}" for c in cols))


def cmd_backtest(args):
    t0 = time.time()
    df, info, _ = _data(args)
    print(f"dados: {json.dumps({k: v for k, v in info.items()}, default=str)} ({time.time() - t0:.1f}s)")
    t1 = time.time()
    mdf = modeled(df)
    res = run(mdf, info["build_id"], force=args.force)
    print(f"backtest {'REUTILIZADO' if res.reused else 'concluído'} em {time.time() - t1:.1f}s; pai {res.parent_run_id}")
    _print_pooled(res)
    t2 = time.time()
    ds = finalize(res, mdf)
    d = ds["decision"]
    print(f"regra do desenho (H-D19) aplicada em {time.time() - t2:.1f}s: selecionado {d['selected']} "
          f"(harness escolheria {ds['harness_selected_model']}); bate baselines: {d['beats_baselines']}; "
          f"melhor baseline {d['best_baseline']} {d['best_baseline_log_loss']:.5f}")
    print(f"  porta: {d['gate']}; elegíveis: {d['eligible']}; desempate: {d['tiebreak']}")
    print(f"tempo total {time.time() - t0:.1f}s")


def cmd_register(args):
    t0 = time.time()
    df, info, _ = _data(args)
    out = register(modeled(df), info, args.run_id)
    print(f"registrado {out['name']} versão {out['version']} (modelo {out['selected_model']}, "
          f"params_sha256 {out['params_sha256']}) em {time.time() - t0:.1f}s")


def cmd_predict(args):
    t0 = time.time()
    df, info, home = _data(args)
    path = predict_all(df, info, home)
    print(f"{info['rows']} jogadas -> {path} ({time.time() - t0:.1f}s)")


def cmd_card(args):
    df, info, _ = _data(args, with_gap=True)
    parent = (MlflowClient().get_run(args.run_id) if getattr(args, "run_id", None)
              else latest_parent(data_id=info["build_id"]))
    text = card_text(parent.info.run_id, info)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"cartão em {out} (pai {parent.info.run_id})")
