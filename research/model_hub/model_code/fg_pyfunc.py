"""FG esperado (pyfunc, *models from code*): probabilidade de um field goal ser convertido por um kicker MÉDIO da liga.

Este arquivo é a ÚNICA fonte da matemática da previsão: o treino (`models/fg.py`) o importa por caminho e o MLflow o
copia para dentro do modelo registrado. Autocontido (só numpy e pandas); o ajuste usa scikit-learn no módulo de treino e
entrega um JSON, sem pickle.

Entrada BRUTA (passe por `raw_frame`: schema `double`, nulos levantam erro, nunca são imputados aqui):
  distance        jardas do chute (`kick_distance`)
  indoor          1 se domo ou teto fechado
  grass           1 se grama natural
  high_altitude   1 se Denver (DEN00) ou Cidade do México (MEX00)
  temp, wind      °F e mph do jogo; já preenchidos pelo treino (domo: 70 °F, 0 mph; ao ar livre: coluna numérica do
                  nflverse, depois o texto livre `weather`, depois constante com `weather_missing` = 1)
  weather_missing 1 se o clima de jogo ao ar livre não foi encontrado
  season          temporada (tendência de melhora dos kickers)
  late_close      1 se 4º quarto ou prorrogação, <= 120 s no jogo e |placar| <= 3
  postseason      1 se playoff

Termos (`terms` do params): cada nome de RAW_COLUMNS vira a própria coluna; `hinge` acrescenta max(0, distance - k)
para cada k de HINGE_KNOTS (curva da distância por partes, como o `logit_hinge` do EP); `distance_x_wind` =
distance * wind / 100; `cold` = max(0, 40 - temp). As colunas são padronizadas com média e desvio do treino.

`params` (JSON puro): {"format": "hub-fg-v1", "kind": "logit"|"constant", "terms", "mean", "scale", "coef",
"intercept", "train_rate", ...}.
"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from mlflow.models import set_model
from mlflow.pyfunc import PythonModel
from mlflow.types.type_hints import TypeFromExample

FORMAT = "hub-fg-v1"
RAW_COLUMNS = ("distance", "indoor", "grass", "high_altitude", "temp", "wind", "weather_missing", "season",
               "late_close", "postseason")
HINGE_KNOTS = (30.0, 40.0, 50.0, 55.0)
DERIVED_TERMS = ("hinge", "distance_x_wind", "cold")
COLD_F = 40.0


def raw_frame(df: pd.DataFrame) -> pd.DataFrame:
    """As colunas brutas em float64, na ordem de RAW_COLUMNS. Coluna ausente ou nula levanta erro."""
    miss = [c for c in RAW_COLUMNS if c not in df.columns]
    if miss:
        raise ValueError(f"colunas ausentes: {miss}")
    out = df[list(RAW_COLUMNS)].astype("float64").reset_index(drop=True)
    if out.isna().any().any():
        bad = [c for c in RAW_COLUMNS if out[c].isna().any()]
        raise ValueError(f"valores nulos em {bad}: o FG não imputa na previsão")
    return out


def term_names(terms) -> list:
    """Nomes das colunas da matriz de desenho, na ordem."""
    names = []
    for t in terms:
        if t == "hinge":
            names += [f"hinge_{int(k)}" for k in HINGE_KNOTS]
        elif t in RAW_COLUMNS or t in DERIVED_TERMS:
            names.append(t)
        else:
            raise ValueError(f"termo desconhecido: {t!r}")
    return names


def design(df: pd.DataFrame, terms) -> np.ndarray:
    """Matriz n × len(term_names(terms)) a partir das colunas brutas."""
    raw = raw_frame(df)
    d = raw["distance"].to_numpy()
    cols = []
    for t in terms:
        if t == "hinge":
            cols += [np.maximum(0.0, d - k) for k in HINGE_KNOTS]
        elif t == "distance_x_wind":
            cols.append(d * raw["wind"].to_numpy() / 100.0)
        elif t == "cold":
            cols.append(np.maximum(0.0, COLD_F - raw["temp"].to_numpy()))
        elif t in RAW_COLUMNS:
            cols.append(raw[t].to_numpy())
        else:
            raise ValueError(f"termo desconhecido: {t!r}")
    return np.column_stack(cols) if cols else np.zeros((len(raw), 0))


def predict_params(params: dict, df: pd.DataFrame) -> np.ndarray:
    """P(convertido) para cada linha de `df` (colunas brutas)."""
    if params.get("format") != FORMAT:
        raise ValueError(f"params com formato {params.get('format')!r}, esperado {FORMAT!r}")
    if params["kind"] == "constant":
        return np.full(len(df), float(params["p"]))
    if params["kind"] != "logit":
        raise ValueError(f"kind desconhecido: {params['kind']!r}")
    X = design(df, params["terms"])
    X = (X - np.asarray(params["mean"])) / np.asarray(params["scale"])
    z = X @ np.asarray(params["coef"], dtype="float64") + float(params["intercept"])
    return 1.0 / (1.0 + np.exp(-z))


class FgModel(PythonModel):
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


set_model(FgModel())
