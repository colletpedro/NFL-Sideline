"""H10b - Camada de decisão de 4ª descida: tentar × field goal × punt, em pontos esperados.

Desenho aprovado: `docs/plans/model-hub-v1/fourth-down-design.md` §4 e §5 (H-D17). A camada NÃO aprende nada: junta
três champions congelados com regras do jogo escritas à mão e tabelas empíricas de transição.

  p  = P(converter)          `hub-fourth` (walk-forward no backtest: refit por temporada; champion depois do corte)
  q  = P(acertar o FG)       `hub-fg` congelado (H-D16), distância = yardline_100 + 18
  EP = pontos do próximo placar da metade, `hub-ep` congelado (H-D15), sempre do ponto de vista de quem tem a bola

Com y = yardline_100, d = ydstogo, t = segundos da metade, cada transição consome `TRANSITION_SECONDS`; na troca de
posse, timeouts e mando trocam de lado ("adv" = adversário):

  V_go   = p·E_g[ EP(1ª e 10 em y − d − g) ou, se y − d − g <= 0, 7 ] + (1 − p)·(−EP_adv(1ª e 10 em 100 − y))
  V_fg   = q·3 + (1 − q)·(−EP_adv(1ª e 10 em min(100 − (y + 7), 80)))                    [y + 18 <= 70]
  V_punt = −E[EP_adv(1ª e 10 onde o adversário começa)]                                    [y >= 30]

Todas olham UM placar à frente, como o próprio EP: o field goal certo vale 3 e o TD vale 7. O desenho original
descontava o kickoff seguinte só nos ramos que pontuam (3 − EP_adv(saída do kickoff)); a checagem contra a realidade
mostrou que isso subestima o FG em ~1 ponto (é olhar dois placares à frente só nesses ramos). Essa variante fica como
sensibilidade (`v_*_net`, `recommended_net`), sem decidir nada.

g (jardas além do marcador numa conversão) e a saída do punt vêm de QUANTIS empíricos (`QUANTILES`); a saída do
kickoff é a média por regra de kickoff (`KICKOFF_ERAS`). No backtest essas tabelas e o modelo de conversão usam só
temporadas anteriores à testada; depois do corte valem as tabelas congeladas em `prospective/fourth_tables.json`.
A saída do kickoff só entra na variante de sensibilidade.

Fim de jogo (4º quarto com menos de 10 minutos, prorrogação) fica MARCADO e fora dos totais: o EP ignora o placar.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from models import fourth as F4

MODEL_KEY = "fourth"
TABLES_FORMAT = "hub-fourth-tables-v1"
REPORT_FORMAT = "hub-fourth-decision-v1"
TABLES_PATH = Path(__file__).resolve().parent.parent / "prospective" / "fourth_tables.json"
SEED = 0

TRANSITION_SECONDS = 6.0
QUANTILES = tuple(round((i + 0.5) / 20, 4) for i in range(20))
TD_POINTS, FG_POINTS = 7.0, 3.0
FG_EXTRA_YARDS = 18          # distância do chute = yardline_100 + 18 (medido: ~90% dos chutes)
FG_MAX_DISTANCE = 70.0       # acima disso o field goal não é opção
FG_MISS_BACK = 7             # erro: bola no local do chute (7 jardas atrás da linha)...
FG_MISS_MAX_START = 80       # ...ou na linha de 20 do adversário, o que for melhor para ele
PUNT_MIN_YARDLINE = 30       # punt só é opção com y >= 30 (no máximo na linha de 30 adversária)
PUNT_ZONE = 5
MIN_ZONE_N = 100
GAIN_MIN_ROOM = 20           # ganhos além do marcador medidos só onde havia >= 20 jardas até o end zone depois do marcador
KICKOFF_ERAS = ((2011, 2015), (2016, 2023), (2024, 2024), (2025, 9999))  # regras de kickoff (touchback 25; 2024; 2025)
CLOSE_MARGIN = 0.5
LATE_GAME_SECONDS = 600
BOOT_REPS = 1000
ACTIONS = ("go", "fg", "punt")
ACTION_OF = {"pass": "go", "run": "go", "field_goal": "fg", "punt": "punt"}
TEST_SEASONS_FROM = F4.TEST_SEASONS_FROM

RAW_COLUMNS = (*F4.RAW_PBP_COLUMNS, "yards_gained", "surface", "temp", "wind", "weather", "stadium_id")
PLAY_EXTRA = ("defteam_timeouts_remaining", "half", "posteam_is_home", "neutral", "next_score_points")
EXTRA = (*PLAY_EXTRA, "season_type", "roof", "yards_gained", "surface", "temp", "wind", "weather", "stadium_id")
EVENT_COLUMNS = ("game_id", "order_sequence", "season", "season_type", "posteam", "play_type", "down", "yardline_100")

#: estado padrão do mapa de decisão: 1º quarto, 10 minutos para o fim do quarto, empate, 3 timeouts cada, campo
#: neutro, ao ar livre em grama sintética, 60 °F e vento de 5 mph
MAP_STATE = {"half_seconds_remaining": 1500.0, "score_differential": 0.0, "posteam_timeouts_remaining": 3.0,
             "defteam_timeouts_remaining": 3.0, "posteam_is_home": 0.0, "neutral": 1.0, "half": 1.0,
             "roof": "outdoors", "indoor": 0.0, "fg_grass": 0.0, "fg_temp": 60.0, "fg_wind": 5.0}
MAP_YARDLINES = tuple(range(5, 100, 5))
MAP_YDSTOGO = tuple(range(1, 11))


class DecisionError(RuntimeError):
    pass


# ------------------------------------------------------------------ dados

def load_inputs(build_id: str | None, home: Path):
    """(linhas de 3ª/4ª com passe, corrida, punt e FG; eventos de punt e kickoff; gains; build_id; contagens)."""
    import features
    from models import fg as F
    raw, games, bid = F.read_raw_pbp(build_id, home, RAW_COLUMNS)
    tables = features.load_tables(bid, home)
    plays_all = tables["plays"]
    plays = plays_all.select([*F4.PLAY_COLUMNS, *PLAY_EXTRA])
    rows, counts = F4.build_rows(plays, raw, tables["team_asof"], games, downs=(3, 4),
                                 play_types=("pass", "run", "punt", "field_goal"), extra=EXTRA)
    for c in ("posteam_is_home", "neutral"):
        rows[c] = rows[c].astype("float64")
    events = transition_events(plays_all, games)
    return rows, events, bid, counts


def transition_events(plays: pl.DataFrame, games: pl.DataFrame) -> dict:
    """Onde o time que recebe a bola começa depois de cada punt e de cada kickoff (jogada seguinte de verdade, sem
    `no_play`). Punt: a seguinte é 1ª descida do OUTRO time (muffs recuperados pelo punter e retornos para TD ficam
    fora). Kickoff: a seguinte é 1ª descida (re-chutes, onside e retornos para TD ficam fora)."""
    p = (plays.select(EVENT_COLUMNS)
         .filter((pl.col("season") >= F4.FIRST_TRAIN_SEASON) & pl.col("season_type").is_in(["REG", "POST"])
                 & pl.col("play_type").is_not_null() & (pl.col("play_type") != "no_play"))
         .sort(["game_id", "order_sequence"]))
    p = p.with_columns([pl.col(c).shift(-1).over("game_id").alias(f"next_{c}")
                        for c in ("posteam", "play_type", "down", "yardline_100")])
    p = p.join(games.select("game_id", "kickoff_utc"), on="game_id", how="left")
    punts = p.filter((pl.col("play_type") == "punt") & (pl.col("next_down") == 1)
                     & (pl.col("next_posteam") != pl.col("posteam")) & pl.col("yardline_100").is_not_null())
    kicks = p.filter((pl.col("play_type") == "kickoff") & (pl.col("next_down") == 1))
    cols = ["game_id", "season", "kickoff_utc", "yardline_100", pl.col("next_yardline_100").alias("start")]
    return {"punt": punts.select(cols).to_pandas(), "kickoff": kicks.select(cols).to_pandas()}


def gain_events(rows: pd.DataFrame) -> pd.DataFrame:
    """Conversões de 3ª e 4ª com >= GAIN_MIN_ROOM jardas entre o marcador e o end zone: g = jardas além do marcador."""
    att = rows[rows["play_type"].isin(["pass", "run"]) & (rows["converted"] == 1)
               & ((rows["yardline_100"] - rows["ydstogo"]) >= GAIN_MIN_ROOM) & rows["yards_gained"].notna()]
    g = np.maximum(att["yards_gained"].to_numpy(dtype="float64") - att["ydstogo"].to_numpy(dtype="float64"), 0.0)
    return pd.DataFrame({"season": att["season"].to_numpy(), "kickoff_utc": att["kickoff_utc"].to_numpy(), "gain": g})


# ------------------------------------------------------------------ tabelas de transição

def _q(v) -> list:
    return [round(float(x), 4) for x in np.quantile(np.asarray(v, dtype="float64"), QUANTILES)]


def tables_from(events: dict, gains: pd.DataFrame, keep_events, keep_gains, meta: dict | None = None) -> dict:
    """Tabelas a partir dos eventos selecionados pelas máscaras `keep_*` (temporadas de treino ou antes do corte)."""
    punt, kick, gain = events["punt"][keep_events["punt"]], events["kickoff"][keep_events["kickoff"]], gains[keep_gains]
    if len(gain) < 100 or len(punt) < 100 or len(kick) < 100:
        raise DecisionError("poucos eventos para as tabelas de transição")
    zone = (punt["yardline_100"].to_numpy() // PUNT_ZONE * PUNT_ZONE).astype(int)
    zones = {}
    for z in sorted(set(zone.tolist())):
        m = zone == z
        if m.sum() >= MIN_ZONE_N:
            zones[str(z)] = {"n": int(m.sum()), "q": _q(punt["start"].to_numpy()[m])}
    by_season = {str(int(s)): {"n": int(len(g)), "mean": round(float(g["start"].mean()), 4)}
                 for s, g in kick.groupby("season")}
    return {"format": TABLES_FORMAT, "quantiles": list(QUANTILES),
            "gain": {"n": int(len(gain)), "q": _q(gain["gain"]), "min_room": GAIN_MIN_ROOM},
            "punt": {"zone": PUNT_ZONE, "min_n": MIN_ZONE_N, "zones": zones},
            "kickoff": {"eras": [list(e) for e in KICKOFF_ERAS], "by_season": by_season},
            **({"data": meta} if meta else {})}


def train_tables(events: dict, gains: pd.DataFrame, season: int) -> dict:
    """Tabelas walk-forward: só temporadas anteriores a `season`."""
    return tables_from(events, gains, {k: (v["season"] < season).to_numpy() for k, v in events.items()},
                       (gains["season"] < season).to_numpy())


def kickoff_start(tables: dict, season: int) -> float:
    """Média da saída após kickoff nas temporadas da MESMA regra de `season`; sem nenhuma (regra nova), a da temporada
    mais recente das tabelas."""
    bs = {int(s): v for s, v in tables["kickoff"]["by_season"].items()}
    era = next(e for e in KICKOFF_ERAS if e[0] <= season <= e[1])
    same = [v for s, v in bs.items() if era[0] <= s <= era[1]]
    if not same:
        same = [bs[max(bs)]]
    return float(sum(v["mean"] * v["n"] for v in same) / sum(v["n"] for v in same))


def punt_starts(tables: dict, y: np.ndarray) -> np.ndarray:
    """N×Q: quantis da saída do adversário depois do punt, pela zona de `y`; NaN onde a zona não tem dados."""
    zones = tables["punt"]["zones"]
    out = np.full((len(y), len(tables["quantiles"])), np.nan)
    z = (np.asarray(y) // tables["punt"]["zone"] * tables["punt"]["zone"]).astype(int)
    for k, v in zones.items():
        out[z == int(k)] = v["q"]
    return out


# ------------------------------------------------------------------ valores

class EpEval:
    """EP do champion `hub-ep` para 1ª e 10 (ou 1ª e gol) em `y`, do ponto de vista de quem tem a bola."""

    def __init__(self, params: dict):
        from models import ep as E
        self.pf, self.params = E.pf, params

    def __call__(self, y, t, pos_to, def_to, home_field, half, roof) -> np.ndarray:
        y = np.clip(np.asarray(y, dtype="float64"), 1, 99)
        df = pd.DataFrame({"yardline_100": y, "down": 1.0, "ydstogo": np.minimum(10.0, y), "goal_to_go": (y <= 10) * 1.0,
                           "half_seconds_remaining": t, "posteam_timeouts_remaining": pos_to,
                           "defteam_timeouts_remaining": def_to, "posteam_home_field": home_field, "half": half,
                           "roof": roof})
        return self.pf.expected_points(self.pf.probs_from_params(self.params, df), self.params["points"])


def state_arrays(df: pd.DataFrame) -> dict:
    t = np.maximum(df["half_seconds_remaining"].to_numpy(dtype="float64") - TRANSITION_SECONDS, 0.0)
    home = df["posteam_is_home"].to_numpy(dtype="float64")
    neutral = df["neutral"].to_numpy(dtype="float64")
    pos_to = df["posteam_timeouts_remaining"].to_numpy(dtype="float64")
    def_to = df["defteam_timeouts_remaining"].to_numpy(dtype="float64")
    half = df["half"].to_numpy(dtype="float64")
    roof = df["roof"].astype(object).to_numpy()
    return {"self": (t, pos_to, def_to, home * (1 - neutral), half, roof),
            "opp": (t, def_to, pos_to, (1 - home) * (1 - neutral), half, roof)}


def _rep(arrs, k):
    return tuple(np.repeat(a, k) for a in arrs)


def values(df: pd.DataFrame, p, q, tables: dict, ep) -> pd.DataFrame:
    """V_go, V_fg, V_punt (NaN onde não se calcula) para cada linha de 4ª descida de `df`, todas da mesma temporada de
    tabelas. `ep(y, t, pos_to, def_to, home_field, half, roof)` -> EP de 1ª e 10."""
    n = len(df)
    y = df["yardline_100"].to_numpy(dtype="float64")
    d = df["ydstogo"].to_numpy(dtype="float64")
    season = int(df["season"].iloc[0]) if n else 0
    if n and df["season"].nunique() != 1:
        raise DecisionError("values() espera uma temporada por chamada")
    s = state_arrays(df)
    ks = kickoff_start(tables, season) if n else 0.0
    opp_after_score = ep(np.full(n, ks), *s["opp"])

    g = np.asarray(tables["gain"]["q"], dtype="float64")
    Q = len(g)
    ys = (y - d)[:, None] - g[None, :]
    td = ys <= 0
    ep_succ = ep(np.where(td, 1.0, ys).ravel(), *_rep(s["self"], Q)).reshape(n, Q)
    p = np.asarray(p, dtype="float64")
    td_share = td.mean(axis=1)
    succ = np.where(td, TD_POINTS, ep_succ).mean(axis=1)
    fail = -ep(100.0 - y, *s["opp"])
    v_go = p * succ + (1 - p) * fail
    v_go_net = v_go - p * td_share * opp_after_score

    q = np.asarray(q, dtype="float64")
    miss_start = np.minimum(100.0 - (y + FG_MISS_BACK), FG_MISS_MAX_START)
    v_fg = q * FG_POINTS + (1 - q) * (-ep(miss_start, *s["opp"]))
    v_fg = np.where((y + FG_EXTRA_YARDS <= FG_MAX_DISTANCE) & ~np.isnan(q), v_fg, np.nan)
    v_fg_net = v_fg - q * opp_after_score

    ps = punt_starts(tables, y)
    ok = ~np.isnan(ps).any(axis=1)
    v_punt = np.full(n, np.nan)
    if ok.any():
        Qp = ps.shape[1]
        sub = tuple(a[ok] for a in s["opp"])
        v_punt[ok] = -ep(ps[ok].ravel(), *_rep(sub, Qp)).reshape(ok.sum(), Qp).mean(axis=1)
    return pd.DataFrame({"p_convert": p, "q_fg": q, "v_go": v_go, "v_fg": v_fg, "v_punt": v_punt,
                         "v_go_net": v_go_net, "v_fg_net": v_fg_net, "kickoff_start": ks}, index=df.index)


def _best(df: pd.DataFrame, v: pd.DataFrame, cols) -> tuple:
    y = df["yardline_100"].to_numpy(dtype="float64")
    V = v[list(cols)].to_numpy(dtype="float64").copy()
    V[:, 2] = np.where(y >= PUNT_MIN_YARDLINE, V[:, 2], np.nan)
    filled = np.where(np.isnan(V), -np.inf, V)
    order = np.argsort(-filled, axis=1, kind="stable")
    rows = np.arange(len(V))
    return V, filled[rows, order[:, 0]], filled[rows, order[:, 1]], np.asarray(ACTIONS)[order[:, 0]]


def recommend(df: pd.DataFrame, v: pd.DataFrame) -> pd.DataFrame:
    """Recomendação entre as opções disponíveis, margem (melhor − segunda), escolha real e pontos deixados na mesa.
    `recommended_net`: a mesma escolha com a variante que desconta o kickoff seguinte (sensibilidade, não decide)."""
    V, best, second, rec = _best(df, v, ("v_go", "v_fg", "v_punt"))
    out = v.copy()
    out["recommended"] = rec
    out["recommended_net"] = _best(df, v, ("v_go_net", "v_fg_net", "v_punt"))[3]
    out["margin"] = np.where(np.isfinite(second), best - second, np.nan)
    chosen = df["play_type"].map(ACTION_OF).to_numpy()
    out["chosen"] = chosen
    idx = pd.Series(chosen).map({a: i for i, a in enumerate(ACTIONS)}).to_numpy()
    v_chosen = np.array([V[i, int(j)] if j == j else np.nan for i, j in enumerate(idx)])
    out["v_chosen"] = v_chosen
    out["left_on_table"] = best - v_chosen  # NaN quando a escolha real não é uma opção disponível
    out["close_call"] = out["margin"] < CLOSE_MARGIN
    qtr = df["qtr"].to_numpy()
    out["late_game"] = (qtr >= 5) | ((qtr == 4) & (df["game_seconds_remaining"].to_numpy() < LATE_GAME_SECONDS))
    return out


def fg_probs(df: pd.DataFrame, params: dict) -> np.ndarray:
    """q do champion `hub-fg` com distância y + 18 e o clima do jogo (mesmas features do treino do FG)."""
    from models import fg as F
    if df.empty:
        return np.zeros(0)
    cols = ["roof", "surface", "temp", "wind", "weather", "stadium_id", "qtr", "game_seconds_remaining",
            "score_differential", "season_type", "season"]
    d = pl.from_pandas(df[cols].reset_index(drop=True)).with_columns(
        pl.col("temp").cast(pl.Float64), pl.col("wind").cast(pl.Float64),
        (pl.Series(df["yardline_100"].to_numpy(dtype="float64")) + FG_EXTRA_YARDS).alias("kick_distance"))
    feats = F.add_features(d).to_pandas()
    return F.pf.predict_params(params, feats)


# ------------------------------------------------------------------ champions e congelamento

def ep_champion() -> tuple[dict, object]:
    import tempfile

    import mlflow
    from mlflow import MlflowClient

    import hubtrack
    hubtrack.configure()
    name = hubtrack.experiment_name("ep")
    mv = MlflowClient().get_model_version_by_alias(name, "champion")
    with tempfile.TemporaryDirectory(prefix="hub-ep-") as tmp:
        local = mlflow.artifacts.download_artifacts(artifact_uri=f"models:/{name}@champion", dst_path=tmp)
        found = [Path(r) / f for r, _d, fs in os.walk(local) for f in fs if f == "params.json"]
        if len(found) != 1:
            raise DecisionError(f"params.json do champion de EP: {len(found)} arquivos")
        return json.loads(found[0].read_text()), mv


def champions(require_fourth_frozen: bool = False) -> dict:
    """Os três champions; EP e FG precisam estar exatamente como congelados (versão e params_sha256)."""
    import prospective as PR
    from models import fg as F
    fz = PR.load_freeze()
    ep_params, ep_mv = ep_champion()
    fg_params, fg_mv = F.champion_params()
    conv_params, conv_mv = F4.champion_params()
    PR.check_frozen("ep", fz, ep_mv)
    PR.check_frozen("fg", fz, fg_mv)
    fourth_frozen = MODEL_KEY in fz.get("models", {})
    if fourth_frozen or require_fourth_frozen:
        PR.check_frozen(MODEL_KEY, fz, conv_mv)
    return {"ep": (ep_params, ep_mv), "fg": (fg_params, fg_mv), "fourth": (conv_params, conv_mv),
            "fourth_frozen": fourth_frozen}


def _round(obj):
    if isinstance(obj, float):
        return round(obj, 4)
    if isinstance(obj, dict):
        return {k: _round(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v) for v in obj]
    return obj


def frozen_tables(events, gains, cutoff: str, through_utc: str | None = None, build_id: str | None = None) -> dict:
    """Tabelas de TODOS os eventos com kickoff < corte (e <= `through_utc`, para reproduzir um congelamento)."""
    import prospective as PR

    def keep(s):
        m = ~PR.after_cutoff(s, cutoff).to_numpy()
        if through_utc:
            m &= (pd.to_datetime(s, utc=True) <= pd.Timestamp(through_utc)).to_numpy()
        return m
    ke = {k: keep(v["kickoff_utc"]) for k, v in events.items()}
    kg = keep(gains["kickoff_utc"])
    last = max(pd.to_datetime(events[k]["kickoff_utc"][ke[k]], utc=True).max() for k in events)
    through = through_utc or last.strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = {"cutoff_utc": cutoff, "through_kickoff_utc": through,
            "seasons": [int(events["punt"]["season"][ke["punt"]].min()), int(events["punt"]["season"][ke["punt"]].max())]}
    t = tables_from(events, gains, ke, kg, meta)
    return t if build_id is None else {**t, "data": {**t["data"], "build_id": build_id}}


def load_frozen_tables(events, gains, cutoff: str, path=None) -> dict:
    """Lê `prospective/fourth_tables.json` e confere: recalculadas dos mesmos eventos (kickoff <= data do
    congelamento), as tabelas têm de ser idênticas."""
    path = Path(path) if path else TABLES_PATH
    if not path.exists():
        raise DecisionError(f"{path.name} ausente: rode `decision --freeze-tables` antes do corte")
    fz = json.loads(path.read_text())
    if fz.get("format") != TABLES_FORMAT or fz["data"]["cutoff_utc"] != cutoff:
        raise DecisionError(f"{path.name} com formato ou corte inesperado")
    again = frozen_tables(events, gains, cutoff, fz["data"]["through_kickoff_utc"])
    strip = lambda t: {k: v for k, v in _round(t).items() if k != "data"}  # noqa: E731
    if strip(again) != strip(fz):
        raise DecisionError(f"as tabelas recalculadas diferem das congeladas em {path.name}: os dados anteriores ao "
                            "congelamento mudaram; investigue antes de qualquer avaliação")
    return fz


def freeze_tables(events, gains, rows, cutoff: str, build_id: str, path=None) -> dict:
    import prospective as PR
    path = Path(path) if path else TABLES_PATH
    if PR.after_cutoff(rows["kickoff_utc"], cutoff).any():
        raise DecisionError(f"já há jogadas com kickoff >= {cutoff}: congelar agora usaria dados prospectivos")
    t = _round(frozen_tables(events, gains, cutoff, build_id=build_id))
    t["data"]["frozen_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps(t, indent=2, sort_keys=True) + "\n")
    return t


# ------------------------------------------------------------------ decisões (backtest walk-forward + prospectivo)

def decide_all(rows, events, gains, champs, cutoff, frozen=None, log=print) -> pd.DataFrame:
    """Uma linha por 4ª descida (passe, corrida, punt, FG) das temporadas de teste. Antes do corte: modelo de
    conversão e tabelas só com temporadas anteriores (`source` = walk_forward). Depois: champion e tabelas
    congelados (`source` = prospective)."""
    import prospective as PR
    conv_params, conv_mv = champs["fourth"]
    selected = conv_mv.tags.get("selected_model")
    model = F4.selected_model(selected)
    ep = EpEval(champs["ep"][0])
    post = PR.after_cutoff(rows["kickoff_utc"], cutoff).to_numpy()
    four = (rows["down"] == 4).to_numpy()
    attempts = rows["play_type"].isin(["pass", "run"]).to_numpy()
    parts = []
    for s in range(TEST_SEASONS_FROM, int(rows["season"].max()) + 1):
        t0 = time.time()
        sel = four & (rows["season"] == s).to_numpy()
        for is_post in (False, True):
            m = sel & (post if is_post else ~post)
            if not m.any():
                continue
            df = rows[m]
            if is_post:
                if frozen is None:
                    raise DecisionError("há jogadas depois do corte e nenhuma tabela congelada")
                tables, p = frozen, F4.pf.predict_params(conv_params, df)
            else:
                train = rows[attempts & ~post & (rows["season"] < s).to_numpy()]
                tables = train_tables(events, gains, s)
                p = model.fit(train).predict(df)
            v = recommend(df, values(df, p, fg_probs(df, champs["fg"][0]), tables, ep))
            keep = df[["game_id", "play_id", "season", "week", "kickoff_utc", "posteam", "defteam", "qtr",
                       "game_seconds_remaining", "half_seconds_remaining", "score_differential", "ydstogo",
                       "yardline_100", "play_type", "converted", "next_score_points"]]
            parts.append(pd.concat([keep, v], axis=1).assign(source="prospective" if is_post else "walk_forward"))
        log(f"  temporada {s}: {int(sel.sum())} quartas descidas ({time.time() - t0:.1f}s)")
    return pd.concat(parts, ignore_index=True)


# ------------------------------------------------------------------ checagens e resumos

def cluster_ci(values, groups, reps: int = BOOT_REPS, seed: int = SEED) -> list:
    """IC 95% da média por bootstrap de jogos (reamostra jogos inteiros)."""
    v = np.asarray(values, dtype="float64")
    codes, _u = pd.factorize(pd.Series(groups))
    sums, cnt = np.bincount(codes, v), np.bincount(codes).astype("float64")
    idx = np.random.default_rng(seed).integers(0, len(cnt), (reps, len(cnt)))
    means = sums[idx].sum(axis=1) / cnt[idx].sum(axis=1)
    return [float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))]


def reality_check(dec: pd.DataFrame) -> dict:
    """Sem contrafactual: valor previsto da opção ESCOLHIDA contra `next_score_points` realizado da própria jogada.
    Viés = realizado − previsto (positivo: a camada subestima)."""
    d = dec[~dec["late_game"] & dec["v_chosen"].notna() & dec["next_score_points"].notna()]
    out = {"unit": "4ªs descidas, sem fim de jogo", "by_action": {}, "by_season": []}
    for a in (*ACTIONS, "all"):
        x = d if a == "all" else d[d["chosen"] == a]
        if len(x) == 0:
            continue
        r = x["next_score_points"].to_numpy(dtype="float64") - x["v_chosen"].to_numpy(dtype="float64")
        out["by_action"][a] = {"n": int(len(x)), "predicted": float(x["v_chosen"].mean()),
                               "realized": float(x["next_score_points"].mean()), "bias": float(r.mean()),
                               "bias_ci95": cluster_ci(r, x["game_id"])}
    for s, x in d.groupby("season"):
        row = {"season": int(s), "n": int(len(x))}
        for a in ACTIONS:
            xa = x[x["chosen"] == a]
            row[a] = None if xa.empty else {"n": int(len(xa)), "bias": float((xa["next_score_points"] - xa["v_chosen"]).mean())}
        out["by_season"].append(row)
    go = d[d["chosen"] == "go"]
    if len(go) >= 100:
        bins = pd.qcut(go["v_chosen"], 5, duplicates="drop")
        out["go_by_predicted"] = [{"n": int(len(x)), "predicted": float(x["v_chosen"].mean()),
                                   "realized": float(x["next_score_points"].mean())}
                                  for _b, x in go.groupby(bins, observed=True)]
    return out


def agreement(dec: pd.DataFrame) -> dict:
    """Com que frequência os times fizeram o que a camada recomenda, por ano (sem fim de jogo)."""
    d = dec[~dec["late_game"] & dec["v_chosen"].notna()]
    rows = []
    for s, x in d.groupby("season"):
        clear = x[~x["close_call"]]
        go_rec = clear[clear["recommended"] == "go"]
        rows.append({"season": int(s), "n": int(len(x)), "agree": float((x["chosen"] == x["recommended"]).mean()),
                     "go_recommended_clear": int(len(go_rec)),
                     "went_for_it_when_go_clear": float((go_rec["chosen"] == "go").mean()) if len(go_rec) else None,
                     "left_on_table_mean": float(x["left_on_table"].mean())})
    return {"by_season": rows}


def sensitivity(dec: pd.DataFrame) -> dict:
    """Quantas recomendações mudam com a variante que desconta o kickoff seguinte (sem fim de jogo)."""
    d = dec[~dec["late_game"]]
    diff = d["recommended"] != d["recommended_net"]
    return {"n": int(len(d)), "changed": int(diff.sum()), "changed_share": float(diff.mean()),
            "changes": {f"{a}->{b}": int(n) for (a, b), n in d[diff].groupby(["recommended", "recommended_net"]).size().items()}}


def team_table(dec: pd.DataFrame, season: int) -> list:
    d = dec[(dec["season"] == season) & ~dec["late_game"] & dec["v_chosen"].notna()]
    out = []
    for team, x in d.groupby("posteam"):
        miss = x[(x["chosen"] != x["recommended"]) & (x["left_on_table"] >= CLOSE_MARGIN)]
        out.append({"team": team, "fourth_downs": int(len(x)), "went_for_it": int((x["chosen"] == "go").sum()),
                    "clear_misses": int(len(miss)), "points_left": float(x["left_on_table"].sum()),
                    "points_left_per_game": float(x["left_on_table"].sum() / x["game_id"].nunique())})
    return sorted(out, key=lambda r: r["points_left"])


def biggest_calls(dec: pd.DataFrame, season: int, k: int = 15) -> list:
    d = dec[(dec["season"] == season) & ~dec["late_game"] & dec["v_chosen"].notna()]
    d = d[d["chosen"] != d["recommended"]].sort_values("left_on_table", ascending=False).head(k)
    cols = ["game_id", "week", "posteam", "defteam", "qtr", "ydstogo", "yardline_100", "chosen", "recommended",
            "v_go", "v_fg", "v_punt", "p_convert", "left_on_table"]
    return [{c: (None if isinstance(v, float) and np.isnan(v) else (v.item() if hasattr(v, "item") else v))
             for c, v in r.items()} for r in d[cols].to_dict("records")]


def decision_map(rows: pd.DataFrame, tables: dict, champs: dict, season: int) -> dict:
    """Recomendação e margem numa grade jardas para o 1º down × posição, no estado padrão `MAP_STATE`. Força dos
    times = mediana das 4ªs descidas da temporada (time médio)."""
    from models import fg as F
    ref = rows[(rows["season"] == season) & (rows["down"] == 4)]
    form = {c: float(ref[c].median()) for c in ("off_epa", "off_success", "def_epa", "def_success")}
    grid = [(y, d) for y in MAP_YARDLINES for d in MAP_YDSTOGO if d <= y]
    st = MAP_STATE
    df = pd.DataFrame({"yardline_100": [float(y) for y, _ in grid], "ydstogo": [float(d) for _, d in grid]})
    df = df.assign(goal_to_go=(df["ydstogo"] >= df["yardline_100"]) * 1.0, is_fourth=1.0,
                   half_seconds_remaining=st["half_seconds_remaining"], score_differential=st["score_differential"],
                   posteam_timeouts_remaining=st["posteam_timeouts_remaining"],
                   defteam_timeouts_remaining=st["defteam_timeouts_remaining"],
                   posteam_home_field=0.0, posteam_is_home=st["posteam_is_home"], neutral=st["neutral"],
                   half=st["half"], roof=st["roof"], indoor=st["indoor"], season=season, qtr=1,
                   game_seconds_remaining=st["half_seconds_remaining"] + 1800, play_type="punt", **form)
    p = F4.pf.predict_params(champs["fourth"][0], df)
    fg = pd.DataFrame({"distance": df["yardline_100"] + FG_EXTRA_YARDS, "indoor": 0.0, "grass": st["fg_grass"],
                       "high_altitude": 0.0, "temp": st["fg_temp"], "wind": st["fg_wind"], "weather_missing": 0.0,
                       "season": float(season), "late_close": 0.0, "postseason": 0.0})
    q = F.pf.predict_params(champs["fg"][0], fg)
    v = recommend(df, values(df, p, q, tables, EpEval(champs["ep"][0])))
    cells = [{"yardline_100": int(y), "ydstogo": int(d), "recommended": r, "margin": None if m != m else round(float(m), 3),
              "v_go": round(float(a), 3), "v_fg": None if b != b else round(float(b), 3),
              "v_punt": None if c != c else round(float(c), 3), "p_convert": round(float(pp), 3)}
             for (y, d), r, m, a, b, c, pp in zip(grid, v["recommended"], v["margin"], v["v_go"], v["v_fg"],
                                                  v["v_punt"], v["p_convert"])]
    return {"season": season, "state": {**st, **form}, "cells": cells}


# ------------------------------------------------------------------ CLI

def build_report(build_id, home, require_frozen: bool = False, log=print) -> tuple[dict, pd.DataFrame]:
    """(relatório, decisões). Com `require_frozen`, exige `hub-fourth` e as tabelas congelados (publicação)."""
    import prospective as PR
    t0 = time.time()
    rows, events, bid, counts = load_inputs(build_id, home)
    gains = gain_events(rows)
    cutoff = PR.cutoff_for(MODEL_KEY)
    log(f"dados: {len(rows)} linhas, {len(events['punt'])} punts, {len(events['kickoff'])} kickoffs, "
        f"{len(gains)} ganhos; build {bid[:12]} ({time.time() - t0:.1f}s)")
    champs = champions(require_fourth_frozen=require_frozen)
    if require_frozen and not TABLES_PATH.exists():
        raise DecisionError("tabelas de transição não congeladas")
    frozen = load_frozen_tables(events, gains, cutoff) if TABLES_PATH.exists() else None
    if frozen is None:
        log("AVISO: tabelas ainda não congeladas; mapa usa as tabelas de todos os dados anteriores ao corte")
    dec = decide_all(rows, events, gains, champs, cutoff, frozen, log=log)
    season = int(rows["season"].max())
    tables = frozen or frozen_tables(events, gains, cutoff)
    post = dec["source"] == "prospective"
    report = {"format": REPORT_FORMAT, "build_id": bid, "cutoff_utc": cutoff,
              "champions": {k: {"version": str(champs[k][1].version), "params_sha256": champs[k][1].tags.get("params_sha256"),
                                "selected_model": champs[k][1].tags.get("selected_model")} for k in ("ep", "fg", "fourth")},
              "fourth_frozen": champs["fourth_frozen"], "tables_frozen": frozen is not None,
              "tables_through_utc": tables["data"]["through_kickoff_utc"],
              "constants": {"transition_seconds": TRANSITION_SECONDS, "fg_extra_yards": FG_EXTRA_YARDS,
                            "fg_max_distance": FG_MAX_DISTANCE, "punt_min_yardline": PUNT_MIN_YARDLINE,
                            "close_margin": CLOSE_MARGIN, "late_game_seconds": LATE_GAME_SECONDS},
              "counts": {"decisions": int(len(dec)), "late_game": int(dec["late_game"].sum()),
                         "by_source": {k: int(v) for k, v in dec["source"].value_counts().items()}, **counts},
              "reality_check": reality_check(dec[~post]),
              "reality_check_prospective": reality_check(dec[post]) if post.any() else None,
              "agreement": agreement(dec), "sensitivity_net": sensitivity(dec),
              "teams": {"season": season, "rows": team_table(dec, season)},
              "biggest_calls": {"season": season, "rows": biggest_calls(dec, season)},
              "map": decision_map(rows, tables, champs, season)}
    return report, dec


def cmd_decision(args):
    import prospective as PR
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    t0 = time.time()
    if args.freeze_tables:
        rows, events, bid, _counts = load_inputs(args.build, home)
        t = freeze_tables(events, gain_events(rows), rows, PR.cutoff_for(MODEL_KEY), bid)
        print(f"tabelas congeladas em {TABLES_PATH} (eventos até {t['data']['through_kickoff_utc']})")
        return
    report, dec = build_report(args.build, home)
    out_dir = home / "predictions" / MODEL_KEY / report["build_id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "decisions.parquet.tmp"
    dec.to_parquet(tmp, index=False)
    os.replace(tmp, out_dir / "decisions.parquet")
    (out_dir / "decision_report.json").write_text(json.dumps(report, indent=2, default=str))
    print(f"{len(dec)} decisões -> {out_dir} ({time.time() - t0:.1f}s)")
    for a, r in report["reality_check"]["by_action"].items():
        print(f"  {a:5s} n={r['n']:6d} previsto {r['predicted']:+.3f} realizado {r['realized']:+.3f} "
              f"viés {r['bias']:+.3f} [{r['bias_ci95'][0]:+.3f}, {r['bias_ci95'][1]:+.3f}]")
