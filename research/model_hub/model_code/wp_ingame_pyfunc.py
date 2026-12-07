"""WP dentro do jogo (pyfunc, *models from code*): P(o time com a bola vence o jogo), dado o estado ANTES do snap.

ÚNICA fonte da matemática da previsão: o treino (`models/wp_ingame.py`) importa este arquivo por caminho e o MLflow o
copia para o modelo registrado. Autocontido (numpy e pandas). Os ajustes usam scikit-learn no treino e entregam JSON;
nada de pickle, nem para o gradient boosting: as árvores do `HistGradientBoostingClassifier` (com ou sem restrição
monotônica, que só muda o treino) viram JSON e são percorridas aqui em numpy (o teste exige a mesma saída do sklearn).

Entrada BRUTA (passe por `raw_frame`: float64, nulos levantam erro, nunca são imputados), na perspectiva de quem tem a bola:
  score_differential        placar de quem tem a bola menos o do adversário, antes da jogada (s)
  game_seconds_remaining    segundos de regulação restantes (0 a 3600); τ = game_seconds_remaining / 3600
  half_seconds_remaining, yardline_100, down, ydstogo, goal_to_go,
  posteam_timeouts_remaining, defteam_timeouts_remaining, posteam_home_field (0 em campo neutro)
  prior_logit               logit da chance PRÉ-JOGO de quem tem a bola vencer (de `hub-wp-pregame`; para quem tem a bola
                            visitante, é o logit da chance do mandante com sinal trocado: `prior_logit_for_pos`)

`params` (JSON puro), `format` = "hub-wp-ingame-v1", por `kind`:
  prior_only      {}                       P = sigmoid(prior_logit)
  formula         {"sigma"}                P = Φ(s / (σ √τ_ef)), τ_ef = max(τ, 1/3600); sem prior
  formula_prior   {"sigma"}                P = Φ((s + m τ) / (σ √τ_ef)), m = σ Φ⁻¹(sigmoid(prior_logit))
  logit           {"terms", "mean", "scale", "coef", "intercept"}: termos padronizados com o treino
  gbm             {"features", "baseline", "trees"}: soma das folhas + baseline = logit; esquerda quando x <= threshold
"""
import hashlib
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd
from mlflow.models import set_model
from mlflow.pyfunc import PythonModel
from mlflow.types.type_hints import TypeFromExample

FORMAT = "hub-wp-ingame-v1"
SIGMA = 13.5  # mesmo SIGMA do `elo_direct` do WP pré-jogo: desvio-padrão da margem de um jogo inteiro, fixo
TAU_FLOOR = 1.0 / 3600.0
RAW_COLUMNS = ("score_differential", "game_seconds_remaining", "half_seconds_remaining", "yardline_100", "down",
               "ydstogo", "goal_to_go", "posteam_timeouts_remaining", "defteam_timeouts_remaining",
               "posteam_home_field", "prior_logit")
#: colunas derivadas que os termos da logística podem usar (as brutas também valem)
DERIVED = ("tau", "z", "log_ydstogo", "down_2", "down_3", "down_4", "prior_sqrt_tau", "late")
LATE_SUFFIX = "*late"  # termo × (1 − τ)
KINDS = ("prior_only", "formula", "formula_prior", "logit", "gbm")

_INV = np.vectorize(NormalDist().inv_cdf, otypes=[float])
_ERF = np.vectorize(math.erf, otypes=[float])


def raw_frame(df: pd.DataFrame) -> pd.DataFrame:
    miss = [c for c in RAW_COLUMNS if c not in df.columns]
    if miss:
        raise ValueError(f"colunas ausentes: {miss}")
    out = df[list(RAW_COLUMNS)].astype("float64").reset_index(drop=True)
    bad = [c for c in RAW_COLUMNS if not np.isfinite(out[c].to_numpy()).all()]
    if bad:
        raise ValueError(f"valores nulos ou infinitos em {bad}: o modelo não imputa na previsão")
    if (out["ydstogo"] < 1).any():
        raise ValueError("ydstogo < 1")
    g = out["game_seconds_remaining"]
    if (g < 0).any() or (g > 3600).any():
        raise ValueError("game_seconds_remaining fora de [0, 3600]: o modelo cobre só a regulação")
    if not out["down"].isin([1, 2, 3, 4]).all():
        raise ValueError("down fora de 1..4")
    return out


def normal_cdf(x) -> np.ndarray:
    return 0.5 * (1.0 + _ERF(np.asarray(x, dtype="float64") / math.sqrt(2.0)))


def normal_ppf(p) -> np.ndarray:
    return _INV(np.clip(np.asarray(p, dtype="float64"), 1e-12, 1.0 - 1e-12))


def sigmoid(z) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.asarray(z, dtype="float64")))


def logit(p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype="float64"), 1e-12, 1.0 - 1e-12)
    return np.log(p / (1.0 - p))


def prior_logit_for_pos(p_home, pos_is_home) -> np.ndarray:
    """Logit da chance pré-jogo de quem tem a bola vencer: logit(p_mandante) se a posse é do mandante, senão o oposto."""
    lg = logit(p_home)
    return np.where(np.asarray(pos_is_home, dtype=bool), lg, -lg)


def derived(raw: pd.DataFrame) -> dict:
    """Todas as colunas (brutas e derivadas) como arrays float64. `raw` já passou por `raw_frame`."""
    s = raw["score_differential"].to_numpy()
    tau = raw["game_seconds_remaining"].to_numpy() / 3600.0
    d = raw["down"].to_numpy()
    out = {c: raw[c].to_numpy() for c in RAW_COLUMNS}
    out["tau"] = tau
    out["z"] = s / np.sqrt(tau + 0.01)
    out["log_ydstogo"] = np.log(raw["ydstogo"].to_numpy())
    for k in (2, 3, 4):
        out[f"down_{k}"] = (d == k).astype("float64")
    out["prior_sqrt_tau"] = raw["prior_logit"].to_numpy() * np.sqrt(tau)
    out["late"] = 1.0 - tau
    return out


def term_columns(term: str) -> tuple:
    """(coluna base, multiplicar por (1 − τ)?). Levanta ValueError para termo desconhecido."""
    late = term.endswith(LATE_SUFFIX)
    base = term[: -len(LATE_SUFFIX)] if late else term
    if base not in RAW_COLUMNS and base not in DERIVED:
        raise ValueError(f"termo desconhecido: {term!r}")
    return base, late


def design(df: pd.DataFrame, terms) -> np.ndarray:
    dv = derived(raw_frame(df))
    cols = []
    for t in terms:
        base, late = term_columns(t)
        cols.append(dv[base] * dv["late"] if late else dv[base])
    return np.column_stack(cols) if cols else np.zeros((len(df), 0))


def feature_matrix(df: pd.DataFrame, features) -> np.ndarray:
    dv = derived(raw_frame(df))
    for f in features:
        if f not in dv:
            raise ValueError(f"feature desconhecida: {f!r}")
    return np.column_stack([dv[f] for f in features])


def gbm_raw_score(params: dict, X: np.ndarray) -> np.ndarray:
    """Logit do gradient boosting exportado: baseline + soma da folha alcançada em cada árvore."""
    z = np.full(X.shape[0], float(params["baseline"]))
    rows = np.arange(X.shape[0])
    for tree in params["trees"]:
        feat = np.asarray(tree["feature"], dtype="int64")
        thr = np.asarray(tree["threshold"], dtype="float64")
        left = np.asarray(tree["left"], dtype="int64")
        right = np.asarray(tree["right"], dtype="int64")
        leaf = np.asarray(tree["is_leaf"], dtype=bool)
        value = np.asarray(tree["value"], dtype="float64")
        node = np.zeros(X.shape[0], dtype="int64")
        for _ in range(len(feat)):  # profundidade <= número de nós
            active = ~leaf[node]
            if not active.any():
                break
            n = node[active]
            go_left = X[rows[active], feat[n]] <= thr[n]
            node[active] = np.where(go_left, left[n], right[n])
        z += value[node]
    return z


def predict_params(params: dict, df: pd.DataFrame) -> np.ndarray:
    """P(quem tem a bola vence) para cada linha de `df` (colunas brutas)."""
    if params.get("format") != FORMAT:
        raise ValueError(f"params com formato {params.get('format')!r}, esperado {FORMAT!r}")
    kind = params["kind"]
    raw = raw_frame(df)
    if kind == "prior_only":
        return sigmoid(raw["prior_logit"].to_numpy())
    if kind in ("formula", "formula_prior"):
        sigma = float(params["sigma"])
        tau = raw["game_seconds_remaining"].to_numpy() / 3600.0
        s = raw["score_differential"].to_numpy()
        denom = sigma * np.sqrt(np.maximum(tau, TAU_FLOOR))
        if kind == "formula":
            return normal_cdf(s / denom)
        m = sigma * normal_ppf(sigmoid(raw["prior_logit"].to_numpy()))
        return normal_cdf((s + m * tau) / denom)
    if kind == "logit":
        X = (design(raw, params["terms"]) - np.asarray(params["mean"])) / np.asarray(params["scale"])
        return sigmoid(X @ np.asarray(params["coef"], dtype="float64") + float(params["intercept"]))
    if kind == "gbm":
        return sigmoid(gbm_raw_score(params, feature_matrix(raw, params["features"])))
    raise ValueError(f"kind desconhecido: {kind!r}")


class WpIngameModel(PythonModel):
    def load_context(self, context):
        path = Path(context.artifacts["params_json"])
        expected = Path(context.artifacts["params_sha256"]).read_text().strip()
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"params.json adulterado: sha256 {actual} difere do registrado {expected}")
        self.params = json.loads(path.read_text())
        if self.params.get("format") != FORMAT or self.params.get("kind") not in KINDS:
            raise ValueError(f"params.json com formato {self.params.get('format')!r} / kind {self.params.get('kind')!r}")

    def predict(self, context, model_input: TypeFromExample, params=None):
        return predict_params(self.params, pd.DataFrame(model_input))


set_model(WpIngameModel())
