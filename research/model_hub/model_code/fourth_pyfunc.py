"""Conversão de 4ª descida (pyfunc, *models from code*): P(converter) dada a situação antes do snap.

ÚNICA fonte da matemática da previsão: o treino (`models/fourth.py`) importa este arquivo por caminho e o MLflow o
copia para o modelo registrado. Autocontido (numpy e pandas). Os ajustes usam scikit-learn no treino e entregam JSON;
nada de pickle, nem para o gradient boosting: as árvores do `HistGradientBoostingClassifier` viram JSON e são
percorridas aqui em numpy (o teste exige a mesma saída do sklearn).

Entrada BRUTA (passe por `raw_frame`: float64, nulos levantam erro, nunca são imputados):
  ydstogo, yardline_100, goal_to_go, is_fourth (1 = 4ª descida, 0 = 3ª), half_seconds_remaining,
  score_differential, posteam_timeouts_remaining, posteam_home_field, indoor, season,
  off_epa, off_success (ataque: ewm4 antes do jogo), def_epa, def_success (defesa adversária: o que ela sofreu, ewm4)

`params` (JSON puro), `format` = "hub-fourth-conv-v1", por `kind`:
  constant  {"p"}
  table     {"edges", "rates", "fallback"}: taxa por faixa de ydstogo (faixa i = edges[i] <= ydstogo < edges[i+1])
  logit     {"terms", "mean", "scale", "coef", "intercept"}: termos padronizados com o treino
  gbm       {"features", "baseline", "trees": [{"feature", "threshold", "left", "right", "is_leaf", "value"}]}:
            soma das folhas + baseline = logit; vai para a esquerda quando x <= threshold
"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from mlflow.models import set_model
from mlflow.pyfunc import PythonModel
from mlflow.types.type_hints import TypeFromExample

FORMAT = "hub-fourth-conv-v1"
RAW_COLUMNS = ("ydstogo", "yardline_100", "goal_to_go", "is_fourth", "half_seconds_remaining", "score_differential",
               "posteam_timeouts_remaining", "posteam_home_field", "indoor", "season",
               "off_epa", "off_success", "def_epa", "def_success")
DIST_STEPS = (1, 2, 3, 5, 10)  # indicadores ydstogo <= k
DERIVED_TERMS = ("log_ydstogo", "dist_steps", "fourth_x_log_ydstogo")


def raw_frame(df: pd.DataFrame) -> pd.DataFrame:
    miss = [c for c in RAW_COLUMNS if c not in df.columns]
    if miss:
        raise ValueError(f"colunas ausentes: {miss}")
    out = df[list(RAW_COLUMNS)].astype("float64").reset_index(drop=True)
    bad = [c for c in RAW_COLUMNS if out[c].isna().any()]
    if bad:
        raise ValueError(f"valores nulos em {bad}: o modelo não imputa na previsão")
    if (out["ydstogo"] < 1).any():
        raise ValueError("ydstogo < 1")
    return out


def term_names(terms) -> list:
    names = []
    for t in terms:
        if t == "dist_steps":
            names += [f"ydstogo_le{k}" for k in DIST_STEPS]
        elif t in RAW_COLUMNS or t in DERIVED_TERMS:
            names.append(t)
        else:
            raise ValueError(f"termo desconhecido: {t!r}")
    return names


def design(df: pd.DataFrame, terms) -> np.ndarray:
    raw = raw_frame(df)
    d = raw["ydstogo"].to_numpy()
    cols = []
    for t in terms:
        if t == "log_ydstogo":
            cols.append(np.log(d))
        elif t == "dist_steps":
            cols += [(d <= k).astype("float64") for k in DIST_STEPS]
        elif t == "fourth_x_log_ydstogo":
            cols.append(raw["is_fourth"].to_numpy() * np.log(d))
        elif t in RAW_COLUMNS:
            cols.append(raw[t].to_numpy())
        else:
            raise ValueError(f"termo desconhecido: {t!r}")
    return np.column_stack(cols) if cols else np.zeros((len(raw), 0))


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
    """P(converter) para cada linha de `df` (colunas brutas)."""
    if params.get("format") != FORMAT:
        raise ValueError(f"params com formato {params.get('format')!r}, esperado {FORMAT!r}")
    kind = params["kind"]
    if kind == "constant":
        raw_frame(df)
        return np.full(len(df), float(params["p"]))
    if kind == "table":
        d = raw_frame(df)["ydstogo"].to_numpy()
        idx = np.searchsorted(np.asarray(params["edges"], dtype="float64"), d, side="right") - 1
        rates = np.asarray(params["rates"], dtype="float64")
        ok = (idx >= 0) & (idx < len(rates))
        out = np.full(len(d), float(params["fallback"]))
        out[ok] = rates[idx[ok]]
        return out
    if kind == "logit":
        X = (design(df, params["terms"]) - np.asarray(params["mean"])) / np.asarray(params["scale"])
        z = X @ np.asarray(params["coef"], dtype="float64") + float(params["intercept"])
        return 1.0 / (1.0 + np.exp(-z))
    if kind == "gbm":
        X = raw_frame(df)[list(params["features"])].to_numpy()
        return 1.0 / (1.0 + np.exp(-gbm_raw_score(params, X)))
    raise ValueError(f"kind desconhecido: {kind!r}")


class FourthConvModel(PythonModel):
    def load_context(self, context):
        path = Path(context.artifacts["params_json"])
        expected = Path(context.artifacts["params_sha256"]).read_text().strip()
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"params.json adulterado: sha256 {actual} difere do registrado {expected}")
        self.params = json.loads(path.read_text())
        if self.params.get("format") != FORMAT:
            raise ValueError(f"params.json com formato {self.params.get('format')!r}")

    def predict(self, context, model_input: TypeFromExample, params=None):
        return predict_params(self.params, pd.DataFrame(model_input))


set_model(FourthConvModel())
