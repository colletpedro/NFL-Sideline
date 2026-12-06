"""H10 - conversão de 4ª descida: harness com linhas só de treino, montagem das linhas, GBM em JSON = sklearn,
baselines à mão, backtest que só pontua 4ªs, previsões fora da amostra, registro sem pickle e corte H-D17."""
import json

import mlflow
import numpy as np
import pandas as pd
import polars as pl
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier

import backtest as B
import cli
import prospective as PR
from models import MODELS
from models import fourth as F

pf = F.pf


def synth(seasons=range(2011, 2020), per_season=1500, seed=5) -> pd.DataFrame:
    """3ªs e 4ªs de brinquedo: converter cai com ydstogo, sobe com o ataque, e a 4ª é um pouco mais difícil."""
    rng = np.random.default_rng(seed)
    rows = []
    for s in seasons:
        for i in range(per_season):
            four = i % 5 == 0
            d = float(rng.choice([1, 1, 2, 3, 4, 5, 7, 10, 12]))
            off = float(rng.normal(0, 0.1))
            z = 0.9 - 0.35 * np.log(d) * 2 + 4 * off - 0.2 * four + 0.03 * (s - 2011)
            w = i // 90 % 17 + 1
            rows.append({"game_id": f"{s}_{w:02d}_G{i // 30:03d}", "play_id": i + 1, "season": s, "week": w,
                         "kickoff_utc": pd.Timestamp(f"{s}-09-05", tz="UTC") + pd.Timedelta(days=7 * (w - 1), minutes=i // 30),
                         "posteam": "KC", "defteam": "BUF", "down": 4 if four else 3, "qtr": 2, "game_seconds_remaining": 1800.0,
                         "converted": int(rng.random() < 1 / (1 + np.exp(-z))), "scored": int(four),
                         "ydstogo": d, "yardline_100": float(rng.integers(5, 95)), "goal_to_go": 0.0,
                         "is_fourth": float(four), "half_seconds_remaining": float(rng.uniform(0, 1800)),
                         "score_differential": float(rng.integers(-14, 15)), "posteam_timeouts_remaining": 3.0,
                         "posteam_home_field": float(i % 2), "indoor": float(i % 3 == 0), "season_f": 0.0,
                         "off_epa": off, "off_success": 0.45 + off / 2, "def_epa": float(rng.normal(0, 0.1)),
                         "def_success": 0.45})
    df = pd.DataFrame(rows).drop(columns="season_f")
    df["season"] = df["season"].astype("int64")
    df["kickoff_utc"] = df["kickoff_utc"].astype("datetime64[us, UTC]")
    return df.sort_values(["kickoff_utc", "game_id", "play_id"], kind="mergesort").reset_index(drop=True)


@pytest.fixture(scope="module")
def data():
    df = synth()
    return df, F.info_for(df, "synth-build")


# ------------------------------------------------------------------ harness

def test_task_dict_unchanged_without_score_column():
    t = B.Task(key="x", target="y", kind="binary", primary_metric="log_loss")
    assert "score_column" not in t.to_dict()
    assert F.TASK.to_dict()["score_column"] == "scored"


def test_scored_test_keeps_only_scored_rows_and_validates():
    test = pd.DataFrame({"scored": [1, 0, 1], "v": [1, 2, 3]})
    assert B.scored_test(F.TASK, test)["v"].tolist() == [1, 3]
    with pytest.raises(B.BacktestError, match="só 0 e 1"):
        B.scored_test(F.TASK, test.assign(scored=[1, 2, 0]))
    with pytest.raises(B.BacktestError, match="sem linhas pontuadas"):
        B.scored_test(F.TASK, test.assign(scored=0))
    plain = B.Task(key="x", target="y", kind="binary", primary_metric="log_loss")
    assert len(B.scored_test(plain, test)) == 3


# ------------------------------------------------------------------ montagem das linhas

def test_build_rows_labels_by_down_drops_kneels_and_missing_form():
    plays = pl.DataFrame({
        "game_id": ["g1"] * 4, "play_id": [1.0, 2.0, 3.0, 4.0], "season": [2012] * 4, "week": [3] * 4,
        "season_type": ["REG"] * 4, "posteam": ["KC", "KC", "KC", "LV"], "defteam": ["BUF", "BUF", "BUF", "KC"],
        "down": [3, 4, 4, 4], "ydstogo": [5, 1, 2, 3], "yardline_100": [40, 40, 30, 50], "goal_to_go": [0, 0, 0, 0],
        "half_seconds_remaining": [900.0] * 4, "score_differential": [0, 0, 0, 0], "posteam_timeouts_remaining": [3] * 4,
        "posteam_home_field": [True, True, True, False], "roof": ["dome", "dome", "dome", "outdoors"],
        "play_type": ["pass", "run", "pass", "pass"], "qtr": [1] * 4, "game_seconds_remaining": [2700.0] * 4})
    raw = pl.DataFrame({"game_id": ["g1"] * 4, "play_id": [1.0, 2.0, 3.0, 4.0], "qb_kneel": [0.0, 0.0, 1.0, 0.0],
                        "qb_spike": [0.0] * 4, "third_down_converted": [1.0, 0.0, 0.0, 0.0],
                        "fourth_down_converted": [0.0, 1.0, 0.0, 1.0]})
    asof = pl.DataFrame({"game_id": ["g1", "g1"], "team": ["KC", "BUF"], "ewm4_off_epa": [0.1, 0.0],
                         "ewm4_off_success": [0.5, 0.4], "ewm4_def_epa": [0.0, -0.05], "ewm4_def_success": [0.4, 0.42]})
    games = pl.DataFrame({"game_id": ["g1"], "kickoff_utc": [pd.Timestamp("2012-09-20", tz="UTC")]})
    df, counts = F.build_rows(plays, raw, asof, games)
    assert df["play_id"].tolist() == [1, 2]  # 3 ajoelhou; 4 é do LV, sem forma em team_asof
    assert df["converted"].tolist() == [1, 1] and df["scored"].tolist() == [0, 1]
    assert counts["kneel_or_spike"] == 1 and counts["null_features"] == 1
    assert df.loc[1, "off_epa"] == 0.1 and df.loc[1, "def_epa"] == -0.05 and df.loc[0, "indoor"] == 1.0
    with pytest.raises(F.FourthError, match="kickoff"):
        F.build_rows(plays, raw, asof, games.with_columns(pl.lit("g2").alias("game_id")))


# ------------------------------------------------------------------ pyfunc e modelos

def test_design_steps_by_hand_and_table_baseline(data):
    df, _ = data
    row = df.head(1).assign(ydstogo=3.0, is_fourth=1.0)
    np.testing.assert_allclose(pf.design(row, ["log_ydstogo", "dist_steps", "fourth_x_log_ydstogo"])[0],
                               [np.log(3), 0, 0, 1, 1, 1, np.log(3)])
    fit = F.YdsTable().fit(df)
    four = F.fourth_only(df)
    want = four.loc[four.ydstogo == 2, "converted"].mean()
    assert fit.predict(df.head(1).assign(ydstogo=2.0))[0] == pytest.approx(want)
    assert fit.predict(df.head(1).assign(ydstogo=40.0))[0] == pytest.approx(four.loc[four.ydstogo >= 11, "converted"].mean())
    assert F.LeagueRate().fit(df).predict(df.head(3))[0] == pytest.approx(four.converted.mean())


def test_gbm_json_export_equals_sklearn_on_new_rows(data):
    df, _ = data
    tr, te = df[df.season < 2017], df[df.season >= 2017]
    params = F.fit_gbm(tr)
    clf = HistGradientBoostingClassifier(**F.GBM_PARAMS).fit(pf.raw_frame(tr).to_numpy(), tr["converted"])
    np.testing.assert_allclose(pf.predict_params(params, te), clf.predict_proba(pf.raw_frame(te).to_numpy())[:, 1],
                               rtol=0, atol=1e-9)
    assert len(params["trees"]) == F.GBM_PARAMS["max_iter"]
    json.dumps(params)


def test_only_fourth_candidates_ignore_third_downs(data):
    df, _ = data
    assert F.LogitModel("logit_ctx").fit(df).to_json()["n_train"] == int(df.scored.sum())
    assert F.LogitModel("logit_ctx_3rd").fit(df).to_json()["n_train"] == len(df)
    cands, bases = F.make_models()
    assert [m.name for m in cands] == list(F.CANDIDATES) and [m.name for m in bases] == ["league_rate", "ydstogo_table"]
    assert MODELS["fourth"] == "models.fourth" and PR.EXPERIMENT_KEYS["fourth"] == "fourth"


def test_nulls_are_refused_at_prediction(data):
    df, _ = data
    with pytest.raises(ValueError, match="nulos"):
        pf.raw_frame(df.head(2).assign(off_epa=np.nan))


# ------------------------------------------------------------------ backtest, registro, prospectiva

@pytest.fixture
def bt(data):  # por teste: o conftest isola o MLflow de cada teste
    df, info = data
    return df, info, F.run(df, "synth-build")


def test_backtest_scores_only_fourth_downs(bt):
    df, info, res = bt
    assert [s.name for s in F.splits_for(df)] == ["s2018", "s2019"]
    n_scored = int(((df.season >= 2018) & (df.scored == 1)).sum())
    assert all(d["n"] == n_scored for d in res.pooled.values())
    assert res.selected_model in F.CANDIDATES and res.beats_baselines
    assert res.roles["ydstogo_table"] == res.roles["league_rate"] == "baseline"


def test_out_of_sample_predictions_are_the_fold_predictions(bt):
    df, info, res = bt
    oos = F.oos_predictions(res.parent_run_id, res.selected_model)
    tr, te = B.split_frames(df, F.splits_for(df)[1])
    te = F.fourth_only(te)
    want = F.selected_model(res.selected_model).fit(tr).predict(te)
    np.testing.assert_allclose([oos[i] for i in F.attempt_ids(te)], want, atol=1e-12)
    assert len(oos) == int(((df.season >= 2018) & (df.scored == 1)).sum())


def test_register_json_pyfunc_and_sources(bt, tmp_path, monkeypatch):
    df, info, res = bt
    out = F.register(df, info, res.parent_run_id)
    assert out["name"] == "hub-fourth" and out["version"] == "1"
    model = mlflow.pyfunc.load_model("models:/hub-fourth@champion")
    params, mv = F.champion_params()
    tail = F.fourth_only(df).tail(40)
    np.testing.assert_allclose(model.predict(pf.raw_frame(tail)),
                               F.selected_model(res.selected_model).fit(df).predict(tail), atol=1e-12)
    assert mv.tags["selected_model"] == res.selected_model and params["format"] == pf.FORMAT
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "fourth", "2019-10-01T00:00:00Z")
    a = pd.read_parquet(F.predict_all(df, info, tmp_path / "home"))
    assert len(a) == int(df.scored.sum())
    assert set(a.loc[a.season >= 2018, "p_source"]) == {"walk_forward"}
    assert set(a.loc[a.season < 2018, "p_source"]) == {"champion_in_sample"}
    with pytest.raises(F.FourthError, match="data_id"):
        F.register(df, {**info, "build_id": "outro"}, res.parent_run_id)


def test_prospective_eval_uses_fourth_downs_after_cutoff(bt, monkeypatch):
    df, info, res = bt
    F.register(df, info, res.parent_run_id)
    monkeypatch.setattr(F, "load_rows", lambda b, h: (df, info))
    cut = pd.Timestamp("2019-10-01", tz="UTC")
    out = F.prospective_eval(None, "home", cut)
    want = int(((pd.to_datetime(df.kickoff_utc) >= cut) & (df.scored == 1)).sum())
    assert out["n"] == want > 0 and "ydstogo_table.log_loss" in out["reference"]
    assert F.prospective_eval(None, "home", pd.Timestamp("2030-01-01", tz="UTC"))["n"] == 0


def test_card_has_sections(bt):
    df, info, res = bt
    F.register(df, info, res.parent_run_id)
    text = F.card_text(res.parent_run_id, info)
    for s in ("Hiperparâmetros fixos", "Por temporada de teste", "Por jardas para o 1º down", "H-D17", "Viés de seleção"):
        assert s in text


def test_fourth_cutoff_and_modeled(data, monkeypatch):
    df, _ = data
    assert PR.cutoff_for("fourth") == "2026-12-18T00:00:00Z"
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "fourth", "2019-10-01T00:00:00Z")
    m = F.modeled(df)
    assert pd.to_datetime(m.kickoff_utc).max() < pd.Timestamp("2019-10-01", tz="UTC")


def test_cli_accepts_fourth():
    with pytest.raises(SystemExit) as e:
        cli.main(["backtest", "fourth", "--help"])
    assert e.value.code == 0


@pytest.mark.real_data
def test_real_rows_counts_and_no_future_form():
    import hubpaths
    if not (hubpaths.hub_home() / "features" / "current.json").exists():
        pytest.skip("sem cache real do hub")
    df, info = F.load_rows()
    assert info["fourth_attempts"] > 9000 and info["third_downs"] > 100000
    assert info["null_features"] < 1000 and df.groupby(["game_id", "play_id"]).size().max() == 1
    four = F.fourth_only(df)
    assert 0.45 < four.converted.mean() < 0.6
