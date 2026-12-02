"""H9 - FG esperado: extração e rótulo, clima por texto, features por linha, pyfunc = sklearn, backtest walk-forward,
previsões fora da amostra, registro sem pickle, corte próprio (H-D16) e avaliação prospectiva."""
import json
from types import SimpleNamespace

import mlflow
import numpy as np
import pandas as pd
import polars as pl
import pytest
from sklearn.linear_model import LogisticRegression

import backtest as B
import cli
import prospective as PR
from models import MODELS
from models import fg as F

pf = F.pf


def synth_pbp(seasons=range(2011, 2020), per_season=600, seed=3) -> tuple[pl.DataFrame, pl.DataFrame]:
    """PBP de brinquedo com as colunas de F.PBP_COLUMNS e a tabela `games` com kickoff. Chance real cai com a
    distância, sobe com a temporada e cai com vento; 1 jogada em 10 não é field goal."""
    rng = np.random.default_rng(seed)
    rows, games = [], []
    for s in seasons:
        for i in range(per_season):
            g = f"{s}_{i // 6 % 17 + 1:02d}_G{i // 6:03d}"
            week = i // 6 % 17 + 1
            roof = ["outdoors", "dome", "closed", "open"][i % 4]
            wind = float(rng.integers(0, 20)) if roof in ("outdoors", "open") else None
            d = float(rng.integers(20, 60))
            z = 6.0 - 0.12 * d + 0.06 * (s - 2011) - 0.03 * (wind or 0)
            made = rng.random() < 1 / (1 + np.exp(-z))
            res = "made" if made else ("blocked" if rng.random() < 0.1 else "missed")
            weather = None if wind is None else f"Temp: {40 + i % 30}° F, Wind: N {int(wind)} mph"
            rows.append({"game_id": g, "play_id": float(i + 1), "season": s, "week": week, "season_type": "REG",
                         "posteam": ["KC", "BUF", "DEN"][i % 3], "defteam": "NYJ",
                         "play_type": "pass" if i % 10 == 9 else "field_goal",
                         "kicker_player_id": f"k{i % 3}", "kicker_player_name": f"K.{i % 3}", "kick_distance": d,
                         "field_goal_result": None if i % 10 == 9 else res, "roof": roof, "surface": "grass",
                         "temp": None, "wind": None, "weather": weather, "stadium_id": "DEN00" if i % 7 == 0 else "KAN00",
                         "qtr": int(rng.integers(1, 5)), "game_seconds_remaining": float(rng.uniform(0, 3600)),
                         "score_differential": float(rng.integers(-10, 11))})
    for g in sorted({r["game_id"] for r in rows}):
        s, w = int(g[:4]), int(g[5:7])
        games.append({"game_id": g, "kickoff_utc": pd.Timestamp(f"{s}-09-01", tz="UTC") + pd.Timedelta(days=7 * w)
                      + pd.Timedelta(minutes=int(g[-3:]))})
    return pl.DataFrame(rows), pl.DataFrame(games).with_columns(pl.col("kickoff_utc").dt.cast_time_unit("us"))


@pytest.fixture(scope="module")
def synth():
    pbp, games = synth_pbp()
    df = F.attempts_frame(pbp, games)
    return df, {**F.info_for(df, "synth-build")}


@pytest.mark.parametrize("text, temp, wind", [
    ("Sunny Temp: 67° F, Humidity: 57%, Wind: NE 1 mph", 67.0, 1.0),
    ("Temp: -3° F, Wind: Calm mph", -3.0, 0.0),
    ("Cloudy Temp: 40° F, Wind: NW 10-15 mph", 40.0, 10.0),
    ("Temp: ° F, Wind: mph", None, None),
    (None, None, None),
])
def test_weather_text_parsing(text, temp, wind):
    t, w = F.parsed_weather(pl.col("weather"))
    row = pl.DataFrame({"weather": [text]}, schema={"weather": pl.String}).select(t.alias("t"), w.alias("w")).row(0)
    assert row == (temp, wind)


def test_extract_labels_blocked_as_miss_and_skips_other_plays(synth):
    pbp, _ = synth_pbp(seasons=[2011])
    a = F.extract_attempts(pbp)
    assert a.height == pbp.filter(pl.col("play_type") == "field_goal").height
    assert a.filter(pl.col("field_goal_result") == "blocked")["made"].sum() == 0
    assert a.filter(pl.col("field_goal_result") == "made")["made"].min() == 1


def test_extract_refuses_bad_input():
    pbp, _ = synth_pbp(seasons=[2011], per_season=60)
    with pytest.raises(F.FgError, match="kick_distance"):
        F.extract_attempts(pbp.drop("kick_distance"))
    with pytest.raises(F.FgError, match="duplicada"):
        F.extract_attempts(pl.concat([pbp, pbp.head(3)]))
    with pytest.raises(F.FgError, match="desconhecidos"):
        F.extract_attempts(pbp.with_columns(pl.when(pl.col("play_id") == 1).then(pl.lit("doinked"))
                                            .otherwise(pl.col("field_goal_result")).alias("field_goal_result")))
    with pytest.raises(F.FgError, match="fora de"):
        F.extract_attempts(pbp.with_columns(pl.lit(95.0).alias("kick_distance")))


def test_features_indoor_text_fallback_and_missing_flag(synth):
    df, _ = synth
    indoor = df[df.indoor == 1]
    assert (indoor.temp == F.INDOOR_TEMP).all() and (indoor.wind == 0).all() and (indoor.weather_missing == 0).all()
    outdoor = df[df.indoor == 0]
    assert outdoor.weather_missing.eq(0).all() and outdoor.temp.between(40, 69).all()  # tudo veio do texto
    no_text = F.add_features(F.extract_attempts(synth_pbp(seasons=[2011], per_season=40)[0])
                             .with_columns(pl.lit(None, dtype=pl.String).alias("weather")))
    out = no_text.filter(pl.col("indoor") == 0)
    assert out["weather_missing"].min() == 1 and out["temp"].unique().to_list() == [F.OUTDOOR_TEMP_FILL]
    assert set(df.high_altitude.unique()) == {0.0, 1.0}


def test_attempts_without_kickoff_are_refused():
    pbp, games = synth_pbp(seasons=[2011], per_season=60)
    with pytest.raises(F.FgError, match="sem kickoff_utc"):
        F.attempts_frame(pbp, games.head(2))


def test_design_hinges_by_hand_and_pyfunc_equals_sklearn(synth):
    df, _ = synth
    row = pd.DataFrame([{c: 0.0 for c in pf.RAW_COLUMNS} | {"distance": 52.0}])
    np.testing.assert_allclose(pf.design(row, ["distance", "hinge"])[0], [52, 22, 12, 2, 0])
    terms = F.TERMS["logit_hinge_ctx_dw"]
    p = F.fit_logit(df, terms)
    X = pf.design(df, terms)
    lr = LogisticRegression(C=1.0, max_iter=2000).fit((X - p["mean"]) / p["scale"], df["made"])
    np.testing.assert_allclose(pf.predict_params(p, df), lr.predict_proba((X - p["mean"]) / p["scale"])[:, 1], atol=1e-6)
    assert p["columns"][:5] == ["distance", "hinge_30", "hinge_40", "hinge_50", "hinge_55"]
    json.dumps(p)  # JSON puro
    with pytest.raises(ValueError, match="nulos"):
        pf.raw_frame(df.head(3).assign(temp=np.nan))


def test_candidates_and_baselines_are_fixed():
    cands, bases = F.make_models()
    assert [m.name for m in cands] == ["logit_hinge", "logit_hinge_ctx", "logit_hinge_ctx_dw"]
    assert [m.name for m in bases] == ["league_rate", "distance_logit"]
    assert MODELS["fg"] == "models.fg" and PR.EXPERIMENT_KEYS["fg"] == "fg"


def test_modeled_drops_kicks_at_or_after_the_fg_cutoff(synth, monkeypatch):
    df, _ = synth
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "fg", "2019-10-01T00:00:00Z")
    m = F.modeled(df)
    assert pd.to_datetime(m.kickoff_utc).max() < pd.Timestamp("2019-10-01", tz="UTC") < pd.to_datetime(df.kickoff_utc).max()
    assert F.info_for(df, "b")["attempts_after_cutoff"] == len(df) - len(m)


@pytest.fixture
def bt(synth):
    df, info = synth
    return df, info, F.run(df, "synth-build")


def test_backtest_walk_forward_selects_a_candidate_that_beats_baselines(bt):
    df, info, res = bt
    assert [s.name for s in F.splits_for(df)] == ["s2018", "s2019"]
    assert res.selected_model in F.CANDIDATES and res.beats_baselines
    assert res.roles["league_rate"] == res.roles["distance_logit"] == "baseline"
    n_test = int((df.season >= 2018).sum())
    assert all(d["n"] == n_test for d in res.pooled.values())
    assert res.pooled[res.selected_model]["log_loss"] < res.pooled["distance_logit"]["log_loss"]


def test_out_of_sample_predictions_are_the_fold_predictions(bt):
    df, info, res = bt
    oos = F.oos_predictions(res.parent_run_id, res.selected_model)
    tr, te = B.split_frames(df, F.splits_for(df)[1])
    want = F.selected_model(res.selected_model).fit(tr).predict(te)
    np.testing.assert_allclose([oos[i] for i in F.attempt_ids(te)], want, atol=1e-12)


def test_register_is_json_pyfunc_and_predict_labels_sources(bt, tmp_path, monkeypatch):
    df, info, res = bt
    out = F.register(df, info, res.parent_run_id)
    assert out["name"] == "hub-fg" and out["version"] == "1"
    model = mlflow.pyfunc.load_model("models:/hub-fg@champion")
    params, mv = F.champion_params()
    np.testing.assert_allclose(model.predict(pf.raw_frame(df.tail(50))),
                               F.selected_model(res.selected_model).fit(df).predict(df.tail(50)), atol=1e-12)
    assert mv.tags["selected_model"] == res.selected_model and params["format"] == pf.FORMAT
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "fg", "2019-10-01T00:00:00Z")
    path = F.predict_all(df, info, tmp_path / "home")
    a = pd.read_parquet(path)
    assert len(a) == len(df)
    assert set(a.loc[a.season >= 2018, "p_source"]) == {"walk_forward"}
    assert set(a.loc[a.season < 2018, "p_source"]) == {"champion_in_sample"}
    with pytest.raises(F.FgError, match="data_id"):
        F.register(df, {**info, "build_id": "outro"}, res.parent_run_id)


def test_prospective_eval_uses_only_kicks_after_cutoff(bt, monkeypatch):
    df, info, res = bt
    F.register(df, info, res.parent_run_id)
    monkeypatch.setattr(F, "load_attempts", lambda b, h: (df, info))
    cut = pd.Timestamp("2019-10-01", tz="UTC")
    out = F.prospective_eval(None, "home", cut)
    n_post = int((pd.to_datetime(df.kickoff_utc) >= cut).sum())
    assert out["n"] == n_post > 0 and out["unit"] == "chutes"
    assert {"log_loss", "brier", "ece"} == set(out["metrics"]) and "train_rate.log_loss" in out["reference"]
    assert F.prospective_eval(None, "home", pd.Timestamp("2030-01-01", tz="UTC"))["n"] == 0


def test_card_has_sections(bt, tmp_path):
    df, info, res = bt
    F.register(df, info, res.parent_run_id)
    text = F.card_text(res.parent_run_id, info)
    for s in ("Hiperparâmetros fixos", "Por temporada de teste", "Calibração por decis", "Coeficientes do champion",
              "H-D16", "kicker MÉDIO"):
        assert s in text


def test_fg_cutoff_is_its_own_and_mismatch_is_refused(tmp_path):
    assert PR.cutoff_for("fg") == "2026-12-04T00:00:00Z" and PR.cutoff_for("ep") == PR.CUTOFF_UTC
    mv = SimpleNamespace(version="1", tags={"params_sha256": "a" * 64})
    entry = {"champion_version": "1", "params_sha256": "a" * 64, "cutoff_utc": PR.CUTOFF_UTC}
    with pytest.raises(PR.ProspectiveError, match="corte de fg"):
        PR.check_frozen("fg", {"models": {"fg": entry}}, mv)
    assert PR.check_frozen("fg", {"models": {"fg": entry | {"cutoff_utc": "2026-12-04T00:00:00Z"}}}, mv)


def test_cli_accepts_fg():
    for cmd in (["backtest", "fg", "--help"], ["prospective", "fg", "--help"]):
        with pytest.raises(SystemExit) as e:
            cli.main(cmd)
        assert e.value.code == 0


@pytest.mark.real_data
def test_real_data_counts_weather_and_cutoff():
    import hubpaths
    if not (hubpaths.hub_home() / "features" / "current.json").exists():
        pytest.skip("sem cache real do hub")
    df, info = F.load_attempts()
    assert info["seasons"][0] == 2011 and info["attempts"] > 15000
    assert info["weather_missing_outdoor"] / info["outdoor"] < 0.01
    m = F.modeled(df)
    assert pd.to_datetime(m.kickoff_utc).max() < pd.Timestamp(PR.cutoff_for("fg"))
    assert df.groupby(["game_id", "play_id"]).size().max() == 1
