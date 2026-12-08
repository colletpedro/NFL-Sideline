"""H11 - WP dentro do jogo: unidade e alvo, exclusões (empate, prorrogação, < 2013), prior fora da amostra sem vazamento,
features, baselines à mão, GBM em JSON = sklearn (com e sem restrição monotônica), porta de monotonicidade, regra de
seleção e desempate, bootstrap por jogo, métricas por faixa, backtest, registro, prospectiva e cartão."""
import json
import math

import mlflow
import numpy as np
import pandas as pd
import polars as pl
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier

import backtest as B
import cli
import metrics as M
import prospective as PR
from models import MODELS
from models import wp_ingame as W
from models import wp_pregame as WP
from test_wp_pregame import synth_schedule

pf = W.pf
SIGMA = 13.5


def _phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def synth_rows(seasons=range(2013, 2021), games=30, plays=25, seed=3, sigma_true=9.0) -> pd.DataFrame:
    """Jogadas de brinquedo no formato de `build_rows`: ponte browniana do placar até a margem final F ~ N(mu, 9); o
    prior é a chance do mandante com um ruído. σ verdadeiro (9) difere do σ = 13,5 das fórmulas, para os candidatos
    ajustados terem o que aprender."""
    rng = np.random.default_rng(seed)
    rows = []
    for s in seasons:
        for gi in range(games):
            w = gi % 17 + 1
            mu = rng.normal(0, 5)
            F = rng.normal(mu, sigma_true)
            p_home = _phi(mu / sigma_true + rng.normal(0, 0.1))
            kick = pd.Timestamp(f"{s}-09-05", tz="UTC") + pd.Timedelta(days=7 * (w - 1), hours=gi // 17)
            gid = f"{s}_{w:02d}_A{gi:03d}_H{gi:03d}"
            for k in range(plays):
                tau = float(rng.uniform(0.02, 1.0))
                gsr = float(round(tau * 3600))
                s_home = (1 - tau) * F + math.sqrt(tau * (1 - tau)) * sigma_true * rng.normal()
                pos_home = bool(rng.random() < 0.5)
                sgn = 1.0 if pos_home else -1.0
                lg = math.log(p_home / (1 - p_home))
                prior = sgn * lg
                yard = float(rng.integers(1, 100))
                mk = _phi(mu / sigma_true)
                rows.append({
                    "game_id": gid, "play_id": k + 1, "season": s, "week": w, "kickoff_utc": kick, "posteam": "H" if pos_home else "A",
                    "qtr": min(4, 1 + int((3600 - gsr) // 900)), "pos_is_home": float(pos_home), "prior_source": "weekly_refit",
                    "won": int((F > 0) == pos_home), "score_differential": float(round(sgn * s_home)),
                    "game_seconds_remaining": gsr, "half_seconds_remaining": gsr - 1800 if gsr > 1800 else gsr,
                    "yardline_100": yard, "down": int(rng.integers(1, 5)), "ydstogo": float(rng.integers(1, 16)),
                    "goal_to_go": float(yard <= 10), "posteam_timeouts_remaining": float(rng.integers(0, 4)),
                    "defteam_timeouts_remaining": float(rng.integers(0, 4)), "posteam_home_field": float(pos_home),
                    "prior_logit": prior, "market_logit": sgn * math.log(mk / (1 - mk)), "nflverse_wp": 0.5, "nflverse_vegas_wp": 0.5})
    df = pd.DataFrame(rows)
    df["kickoff_utc"] = df["kickoff_utc"].astype("datetime64[us, UTC]")
    for c in ("season", "week", "qtr", "down", "play_id", "won"):
        df[c] = df[c].astype("int64")
    df["nflverse_wp"] = pf.predict_params({"format": pf.FORMAT, "kind": "formula_prior", "sigma": SIGMA}, df)
    df["nflverse_vegas_wp"] = np.clip(df["nflverse_wp"] + 0.01, 0.01, 0.99)
    return df.sort_values(["kickoff_utc", "game_id", "play_id"], kind="mergesort").reset_index(drop=True)


@pytest.fixture(scope="module")
def data():
    df = synth_rows()
    return df, W.info_for(df, "synth-build")


def _raw(**kw):
    base = dict(score_differential=0.0, game_seconds_remaining=3600.0, half_seconds_remaining=1800.0, yardline_100=75.0,
                down=1.0, ydstogo=10.0, goal_to_go=0.0, posteam_timeouts_remaining=3.0, defteam_timeouts_remaining=3.0,
                posteam_home_field=1.0, prior_logit=0.0)
    base.update(kw)
    return pd.DataFrame({k: [v] if np.isscalar(v) else v for k, v in base.items()})


# ------------------------------------------------------------------ constantes do desenho

def test_design_constants_are_the_approved_ones():
    assert W.TASK.key == "wp-ingame" and W.TASK.target == "won" and W.TASK.primary_metric == "log_loss"
    assert W.TASK.metrics == ("log_loss", "brier", "ece", "auc") and W.TASK.score_column is None
    assert "score_column" not in W.TASK.to_dict()
    assert W.GBM_PARAMS == {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 15, "min_samples_leaf": 200,
                            "l2_regularization": 1.0, "early_stopping": False, "random_state": 0}
    assert W.SIGMA == 13.5 == WP.SIGMA and W.LOGIT_C == 1.0 and W.TIE_MARGIN == 0.001 and W.MONO_TOL == 0.005
    assert (W.BOOT_REPS, W.BOOT_SEED) == (2000, 0)
    assert W.CANDIDATES == ("logit_score_time", "logit_state", "gbm_state_mono", "gbm_state_free")
    assert W.BASELINES == ("prior_only", "formula", "formula_prior") and W.REFERENCES == ("nflverse_wp", "nflverse_vegas_wp", "market_prior")
    cands, bases, refs = W.make_models()
    assert [m.name for m in cands] == list(W.CANDIDATES) and [m.name for m in bases] == list(W.BASELINES)
    assert [m.name for m in refs] == list(W.REFERENCES)
    assert W.GBM_FEATURES.index("prior_logit") == 11 and set(W.MONOTONIC_FEATURES) == {"score_differential", "z", "prior_logit"}
    assert W.monotonic_cst() == [1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1]
    assert MODELS["wp_ingame"] == "models.wp_ingame"
    assert PR.EXPERIMENT_KEYS["wp_ingame"] == "wp-ingame" and PR.cutoff_for("wp_ingame") == "2026-12-25T00:00:00Z"
    assert W.BANDS[0][0] == ">2700" and W.BANDS[-1][0] == "<=120" and len(W.BANDS) == 7


def test_cli_accepts_wp_ingame():
    with pytest.raises(SystemExit) as e:
        cli.main(["backtest", "wp_ingame", "--help"])
    assert e.value.code == 0


# ------------------------------------------------------------------ unidade, alvo e exclusões

def _plays(rows):
    cols = {"game_id": [], "play_id": [], "season": [], "week": [], "posteam": [], "qtr": []}
    for r in rows:
        for k in cols:
            cols[k].append(r[k])
    n = len(rows)
    return pl.DataFrame({**cols, "down": [1] * n, "ydstogo": [10.0] * n, "yardline_100": [75.0] * n, "goal_to_go": [0] * n,
                         "half_seconds_remaining": [900.0] * n, "game_seconds_remaining": [900.0] * n,
                         "score_differential": [3.0] * n, "posteam_timeouts_remaining": [3.0] * n,
                         "defteam_timeouts_remaining": [2.0] * n, "posteam_home_field": [r["home"] for r in rows],
                         "wp": [0.6] * n, "vegas_wp": [0.7] * n, "ep_eligible": [True] * n})


def _games(rows):
    return pd.DataFrame([{"game_id": g, "kickoff_utc": pd.Timestamp(k, tz="UTC"), "home_team": "H", "result": r,
                          "completed": c, "tie": (r == 0) if c else False, "home_moneyline": hm, "away_moneyline": am}
                         for g, k, r, c, hm, am in rows])


def test_build_rows_unit_target_and_exclusions():
    games = _games([("ok", "2014-09-10", 7.0, True, -200.0, 170.0),     # mandante vence
                    ("lose", "2014-09-17", -3.0, True, 100.0, -120.0),  # mandante perde; mercado favorece o visitante
                    ("tie", "2014-09-24", 0.0, True, -110.0, -110.0),
                    ("old", "2012-09-10", 3.0, True, -110.0, -110.0),
                    ("open", "2014-10-01", np.nan, False, -110.0, -110.0),
                    ("nopr", "2015-09-10", 3.0, True, np.nan, np.nan)])
    plays = _plays([
        {"game_id": "ok", "play_id": 1, "season": 2014, "week": 1, "posteam": "H", "qtr": 1, "home": True},
        {"game_id": "ok", "play_id": 2, "season": 2014, "week": 1, "posteam": "A", "qtr": 4, "home": False},
        {"game_id": "ok", "play_id": 3, "season": 2014, "week": 1, "posteam": "H", "qtr": 5, "home": True},   # prorrogação
        {"game_id": "lose", "play_id": 1, "season": 2014, "week": 2, "posteam": "H", "qtr": 2, "home": True},
        {"game_id": "lose", "play_id": 2, "season": 2014, "week": 2, "posteam": "A", "qtr": 3, "home": False},
        {"game_id": "tie", "play_id": 1, "season": 2014, "week": 3, "posteam": "H", "qtr": 1, "home": True},
        {"game_id": "old", "play_id": 1, "season": 2012, "week": 1, "posteam": "H", "qtr": 1, "home": True},
        {"game_id": "open", "play_id": 1, "season": 2014, "week": 4, "posteam": "H", "qtr": 1, "home": True},
        {"game_id": "nopr", "play_id": 1, "season": 2015, "week": 1, "posteam": "H", "qtr": 1, "home": True}])
    prior = pd.DataFrame({"game_id": ["ok", "lose", "tie", "old", "open", "nopr"],
                          "p_home_prior": [0.8, 0.4, 0.5, 0.5, 0.5, np.nan]})
    df, c = W.build_rows(plays, games, prior)
    assert c["eligible_plays"] == 9 and c["eligible_games"] == 6
    assert (c["incomplete_plays"], c["tie_plays"], c["tie_games"], c["overtime_plays"], c["before_first_season_plays"],
            c["without_prior_plays"], c["null_features_plays"]) == (1, 1, 1, 1, 1, 1, 0)
    assert df[["game_id", "play_id"]].values.tolist() == [["ok", 1], ["ok", 2], ["lose", 1], ["lose", 2]]
    assert df["won"].tolist() == [1, 0, 0, 1]  # alvo: quem tem a bola venceu o jogo
    assert df["pos_is_home"].tolist() == [1.0, 0.0, 1.0, 0.0] and df["posteam_home_field"].tolist() == [1.0, 0.0, 1.0, 0.0]
    lg = math.log(0.8 / 0.2)
    np.testing.assert_allclose(df["prior_logit"], [lg, -lg, math.log(0.4 / 0.6), -math.log(0.4 / 0.6)])  # sinal pela posse
    assert (df["qtr"] <= 4).all() and set(df["prior_source"]) == {"weekly_refit"}
    # mercado: prob. justa do mandante, na perspectiva de quem tem a bola
    mk = (200 / 300) / ((200 / 300) + (100 / 270))
    np.testing.assert_allclose(df["market_logit"].iloc[0], math.log(mk / (1 - mk)))
    assert df["nflverse_wp"].tolist() == [0.6] * 4 and df["nflverse_vegas_wp"].tolist() == [0.7] * 4  # mesma perspectiva do posteam
    with pytest.raises(pl.exceptions.ColumnNotFoundError):
        W.build_rows(plays.drop("vegas_wp"), games, prior)
    # linha com feature nula sai e é contada (nada é imputado)
    bad = plays.with_columns(pl.when(pl.col("play_id") == 2).then(None).otherwise(pl.col("defteam_timeouts_remaining")).alias("defteam_timeouts_remaining"))
    df2, c2 = W.build_rows(bad, games, prior)
    assert c2["null_features_plays"] == 2 and len(df2) == 2  # as jogadas 2 de `ok` e de `lose`
    with pytest.raises(W.WpIngameError, match="ausente em `games`"):
        W.build_rows(plays, games[games.game_id != "ok"], prior)


def test_load_rows_uses_the_frozen_champion_prior_only_for_played_games_after_the_cutoff(monkeypatch):
    import features
    games = _games([("a", "2020-09-10", 7.0, True, -110.0, -110.0), ("b", "2020-12-30", 3.0, True, -110.0, -110.0),
                    ("c", "2021-01-05", np.nan, False, -110.0, -110.0)]).assign(season=2020)
    plays = _plays([{"game_id": g, "play_id": 1, "season": 2020, "week": 1, "posteam": "H", "qtr": 1, "home": True} for g in ("a", "b")])
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "wp_ingame", "2020-12-01T00:00:00Z")
    monkeypatch.setattr(W.WP, "load_games", lambda b, h: (games, {"build_id": "x"}))
    monkeypatch.setattr(features, "load_tables", lambda b, h: {"plays": plays})
    monkeypatch.setattr(W, "load_vegas_wp", lambda b, h: plays.select("game_id", "play_id", "vegas_wp"))
    monkeypatch.setattr(W, "weekly_prior", lambda allg: pd.DataFrame({"game_id": ["a", "b", "c"], "p_home_prior": [0.6, 0.6, 0.6]}))
    called = []
    monkeypatch.setattr(W.WP, "champion_params", lambda: ({"k": 1}, None))
    monkeypatch.setattr(W, "frozen_prior", lambda allg, params: called.append(list(allg["game_id"])) or pd.DataFrame(
        {"game_id": allg["game_id"].to_numpy(), "p_home_prior": 0.9}))
    df, info = W.load_rows("x", "home")
    r = df.set_index("game_id")
    assert r.loc["a", "prior_source"] == "weekly_refit" and r.loc["b", "prior_source"] == "frozen_champion"
    np.testing.assert_allclose([r.loc["a", "prior_logit"], r.loc["b", "prior_logit"]], [math.log(0.6 / 0.4), math.log(0.9 / 0.1)])
    assert info["rows_after_cutoff"] == 1 and info["games_after_cutoff"] == 1
    # sem jogo disputado depois do corte, o champion do pré-jogo nem é consultado
    called.clear()
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "wp_ingame", "2021-06-01T00:00:00Z")
    monkeypatch.setattr(W.WP, "champion_params", lambda: (_ for _ in ()).throw(AssertionError("não deveria consultar")))
    df2, _ = W.load_rows("x", "home")
    assert set(df2["prior_source"]) == {"weekly_refit"} and not called
    # jogo disputado depois do corte sem champion registrado: erro explícito (nunca cai no refit semanal)
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "wp_ingame", "2020-12-01T00:00:00Z")
    monkeypatch.setattr(W.WP, "champion_params", lambda: (_ for _ in ()).throw(RuntimeError("sem champion")))
    with pytest.raises(W.WpIngameError, match="não está registrado"):
        W.load_rows("x", "home")


# ------------------------------------------------------------------ prior pré-jogo fora da amostra

@pytest.fixture(scope="module")
def sched():
    return synth_schedule(seasons=range(2011, 2017), weeks=6, pending_from=(2016, 5), seed=11)


def _allg(sched):
    return WP.with_features(sched, "synth")[0]


def test_weekly_prior_uses_only_earlier_kickoffs_and_matches_a_manual_fit(sched, monkeypatch):
    allg = _allg(sched)
    seen = []
    real = WP.fit_logit

    def spy(feats, y, names, c=1.0):
        seen.append((pd.to_datetime(feats["kickoff_utc"], utc=True).max(), len(feats)))
        return real(feats, y, names, c)
    monkeypatch.setattr(W.WP, "fit_logit", spy)
    pr = W.weekly_prior(allg, first_season=2013)
    k = pd.to_datetime(allg["kickoff_utc"], utc=True)
    groups = allg[allg["season"] >= 2013].groupby(["season", "week"]).groups
    firsts = [k.loc[list(ix)].min() for _key, ix in sorted(groups.items())]
    assert len(seen) == len(firsts)
    for (train_max, n), first in zip(seen, firsts):
        assert train_max < first  # nenhum jogo de kickoff >= ao 1º kickoff da semana entra no ajuste
    # conferência manual de uma semana: 2014, semana 3
    monkeypatch.undo()
    sub = allg[(allg.season == 2014) & (allg.week == 3)]
    t0 = k[sub.index].min()
    tr = allg[allg["completed"] & ~allg["tie"] & (k < t0)]
    fit = WP.fit_logit(tr, tr["home_win"].astype("int64"), WP.FEATURE_SETS["logit_combo"])
    want = WP.pf.predict_features(fit, sub)
    got = pr.set_index("game_id").loc[sub["game_id"], "p_home_prior"].to_numpy()
    np.testing.assert_allclose(got, want, atol=1e-12)
    assert pr.set_index("game_id").loc[sub["game_id"].iloc[0], "prior_train_n"] == len(tr)
    assert pr["game_id"].is_unique and set(allg.loc[allg.season >= 2013, "game_id"]) == set(pr["game_id"])
    assert pr["p_home_prior"].notna().all() and pr["p_home_prior"].between(0.01, 0.99).all()


def test_changing_a_result_never_changes_the_prior_of_games_up_to_it(sched):
    base = _allg(sched)
    pr = W.weekly_prior(base).set_index("game_id")["p_home_prior"]
    x = base[(base.season == 2014) & (base.week == 3)].iloc[1]
    mut = sched.copy()
    i = mut.index[mut["game_id"] == x["game_id"]][0]
    mut.loc[i, "result"] = (-mut.loc[i, "result"] - 7.0) if mut.loc[i, "result"] != 0 else 14.0
    pr2 = W.weekly_prior(_allg(mut)).set_index("game_id")["p_home_prior"]
    kx = pd.to_datetime(x["kickoff_utc"], utc=True)
    k = pd.to_datetime(base.set_index("game_id")["kickoff_utc"], utc=True).reindex(pr.index)
    up_to = (k <= kx).to_numpy()
    assert up_to.sum() > 10
    np.testing.assert_array_equal(pr[up_to].to_numpy(), pr2[up_to].to_numpy())  # nenhum jogo com kickoff <= X mudou
    assert (np.abs(pr[~up_to] - pr2[~up_to]) > 1e-9).any()  # os posteriores sentem o resultado (o teste não é vácuo)


def test_prior_is_nan_when_a_feature_is_missing_and_never_imputed(sched):
    allg = _allg(sched).copy()
    idx = allg.index[(allg.season == 2015) & (allg.week == 2)][0]
    allg.loc[idx, "asof_off_epa_diff"] = np.nan
    pr = W.weekly_prior(allg).set_index("game_id")["p_home_prior"]
    assert np.isnan(pr[allg.loc[idx, "game_id"]]) and pr.notna().sum() == len(pr) - 1


def test_frozen_prior_follows_the_champion_features(sched):
    allg = _allg(sched)
    tr = allg[allg["completed"] & ~allg["tie"]]
    params = WP.fit_logit(tr, tr["home_win"].astype("int64"), WP.FEATURE_SETS["logit_combo"])
    out = W.frozen_prior(allg.head(5), params)
    np.testing.assert_allclose(out["p_home_prior"], WP.pf.predict_features(params, allg.head(5)))


# ------------------------------------------------------------------ features e baselines à mão

def test_prior_logit_orientation_and_derived_terms_by_hand():
    np.testing.assert_allclose(pf.prior_logit_for_pos([0.8, 0.8], [True, False]), [math.log(4), -math.log(4)])
    r = _raw(score_differential=7.0, game_seconds_remaining=900.0, ydstogo=4.0, down=3.0, prior_logit=0.5,
             posteam_timeouts_remaining=2.0)
    dv = pf.derived(pf.raw_frame(r))
    assert dv["tau"][0] == pytest.approx(0.25) and dv["z"][0] == pytest.approx(7 / math.sqrt(0.26))
    assert dv["prior_sqrt_tau"][0] == pytest.approx(0.25) and dv["log_ydstogo"][0] == pytest.approx(math.log(4))
    assert (dv["down_2"][0], dv["down_3"][0], dv["down_4"][0]) == (0.0, 1.0, 0.0) and dv["late"][0] == pytest.approx(0.75)
    X = pf.design(r, ["z", "posteam_timeouts_remaining*late", "down_3*late", "prior_sqrt_tau"])
    np.testing.assert_allclose(X[0], [7 / math.sqrt(0.26), 2 * 0.75, 0.75, 0.25])
    with pytest.raises(ValueError, match="termo desconhecido"):
        pf.design(r, ["inexistente"])
    assert W.TERMS["logit_state"][:4] == W.SCORE_TIME and len(W.TERMS["logit_state"]) == 4 + 2 * len(W.STATE)
    assert W.TERMS["logit_state"][-1] == "defteam_timeouts_remaining*late"


def test_baselines_by_hand_and_the_hand_written_states_of_the_design():
    one = {"format": pf.FORMAT, "kind": "formula", "sigma": SIGMA}
    fp = {"format": pf.FORMAT, "kind": "formula_prior", "sigma": SIGMA}
    po = {"format": pf.FORMAT, "kind": "prior_only"}
    # s = +14 com 2 min: > 0,97; s = -21 no início do 4º quarto: < 0,05; s = 0 e prior 0,5 no 1º snap: 0,5
    assert pf.predict_params(one, _raw(score_differential=14.0, game_seconds_remaining=120.0))[0] > 0.97
    assert pf.predict_params(fp, _raw(score_differential=14.0, game_seconds_remaining=120.0))[0] > 0.97
    assert pf.predict_params(one, _raw(score_differential=-21.0, game_seconds_remaining=900.0))[0] < 0.05
    assert pf.predict_params(fp, _raw(score_differential=-21.0, game_seconds_remaining=900.0))[0] < 0.05
    assert pf.predict_params(fp, _raw())[0] == pytest.approx(0.5) and pf.predict_params(one, _raw())[0] == pytest.approx(0.5)
    # fórmula exata
    assert pf.predict_params(one, _raw(score_differential=7.0, game_seconds_remaining=1800.0))[0] == pytest.approx(
        _phi(7 / (SIGMA * math.sqrt(0.5))))
    # com tempo cheio o prior sai inteiro: Φ(σ Φ⁻¹(p) / σ) = p; sem tempo, o prior some
    p0 = 0.7
    pl_ = pf.logit(p0)
    assert pf.predict_params(fp, _raw(prior_logit=pl_))[0] == pytest.approx(p0, abs=1e-9)
    assert pf.predict_params(fp, _raw(prior_logit=pl_, score_differential=3.0, game_seconds_remaining=0.0))[0] == pytest.approx(
        _phi(3.0 / (SIGMA * math.sqrt(1 / 3600))))
    assert pf.predict_params(po, _raw(prior_logit=pl_, score_differential=21.0))[0] == pytest.approx(p0)
    # τ_ef evita a divisão por zero no apito final: empate no placar = 0,5
    assert pf.predict_params(one, _raw(game_seconds_remaining=0.0))[0] == pytest.approx(0.5)


def test_raw_frame_refuses_nulls_overtime_and_bad_downs():
    with pytest.raises(ValueError, match="nulos"):
        pf.raw_frame(_raw(prior_logit=np.nan))
    with pytest.raises(ValueError, match="regulação"):
        pf.raw_frame(_raw(game_seconds_remaining=3700.0))
    with pytest.raises(ValueError, match="down"):
        pf.raw_frame(_raw(down=5.0))
    with pytest.raises(ValueError, match="ydstogo"):
        pf.raw_frame(_raw(ydstogo=0.0))
    with pytest.raises(ValueError, match="colunas ausentes"):
        pf.raw_frame(_raw().drop(columns="prior_logit"))
    with pytest.raises(ValueError, match="formato"):
        pf.predict_params({"format": "x", "kind": "prior_only"}, _raw())


def test_references_refuse_missing_inputs(data):
    df, _ = data
    n = W.NflverseWp().fit(df)
    with pytest.raises(W.WpIngameError, match="wp"):
        n.predict(df.head(3).assign(nflverse_wp=[0.5, np.nan, 0.5]))
    v = W.NflverseVegasWp().fit(df)
    with pytest.raises(W.WpIngameError, match="vegas_wp"):
        v.predict(df.head(3).assign(nflverse_vegas_wp=[0.5, np.nan, 0.5]))
    np.testing.assert_allclose(v.predict(df.head(3)), df.head(3)["nflverse_vegas_wp"])
    m = W.MarketPrior().fit(df)
    with pytest.raises(W.WpIngameError, match="moneyline"):
        m.predict(df.head(3).assign(market_logit=[0.1, np.nan, 0.2]))
    np.testing.assert_allclose(m.predict(df.head(3)), W.FormulaPrior().fit(df).predict(df.head(3).assign(prior_logit=df.head(3)["market_logit"])))


# ------------------------------------------------------------------ candidatos: logística e GBM em JSON

def test_logit_fit_reproduces_sklearn_standardization_and_is_json(data):
    df, _ = data
    f = W.LogitModel("logit_state").fit(df)
    js = f.to_json()
    json.dumps(js)
    X = pf.design(df, js["terms"])
    np.testing.assert_allclose(js["mean"], X.mean(axis=0))
    assert js["n_train"] == len(df) and js["intercept"] != 0.0 and len(js["coef"]) == len(W.TERMS["logit_state"])
    p = f.predict(df)
    assert p.shape == (len(df),) and ((p > 0) & (p < 1)).all()
    # sinais esperados: quem lidera mais tende a vencer; prior alto também
    sc = W.LogitModel("logit_score_time").fit(df).to_json()
    assert sc["coef"][sc["terms"].index("z")] > 0 and sc["coef"][sc["terms"].index("prior_sqrt_tau")] > 0


@pytest.mark.parametrize("monotone", [True, False])
def test_gbm_json_export_equals_sklearn_on_new_rows(data, monotone):
    df, _ = data
    tr, te = df[df.season < 2019], df[df.season >= 2019]
    params = W.fit_gbm(tr, monotone)  # já confere 1e-9 no ajuste
    cst = W.monotonic_cst() if monotone else None
    clf = HistGradientBoostingClassifier(**W.GBM_PARAMS, monotonic_cst=cst).fit(pf.feature_matrix(tr, W.GBM_FEATURES), tr["won"])
    np.testing.assert_allclose(pf.predict_params(params, te), clf.predict_proba(pf.feature_matrix(te, W.GBM_FEATURES))[:, 1],
                               rtol=0, atol=1e-9)
    assert len(params["trees"]) == W.GBM_PARAMS["max_iter"] and params["equivalence_max_abs_diff"] <= 1e-9
    assert (params["monotonic_cst"] is not None) == monotone
    if monotone:
        assert params["monotonic_cst"]["z"] == 1 and params["monotonic_cst"]["score_differential"] == 1
        assert params["monotonic_cst"]["prior_logit"] == 1 and params["monotonic_cst"]["yardline_100"] == 0
    json.dumps(params)


def test_gbm_equivalence_failure_is_loud(data, monkeypatch):
    df, _ = data
    monkeypatch.setattr(W, "GBM_EQUIV_TOL", -1.0)
    with pytest.raises(W.WpIngameError, match="difere do sklearn"):
        W.fit_gbm(df[df.season < 2016], True, check_rows=50)


# ------------------------------------------------------------------ porta de monotonicidade

def test_monotonicity_gate_passes_good_models_and_fails_a_reversed_one(data):
    df, _ = data
    fp = {"format": pf.FORMAT, "kind": "formula_prior", "sigma": SIGMA}
    r = W.monotonicity_report(fp)
    assert r["passes"] and r["score_max_drop"] == 0.0 and r["prior_max_drop"] == 0.0
    good = W.LogitModel("logit_score_time").fit(df).to_json()
    assert W.monotonicity_report(good)["passes"]
    bad = json.loads(json.dumps(good))
    bad["coef"][bad["terms"].index("z")] = -3.0
    bad["coef"][bad["terms"].index("score_differential")] = -3.0
    rb = W.monotonicity_report(bad)
    assert not rb["passes"] and rb["score_max_drop"] > W.MONO_TOL
    bad2 = json.loads(json.dumps(good))
    bad2["coef"][bad2["terms"].index("prior_sqrt_tau")] = -5.0
    r2 = W.monotonicity_report(bad2)
    assert not r2["passes"] and r2["prior_max_drop"] > W.MONO_TOL
    mono = W.fit_gbm(df, True)
    assert W.monotonicity_report(mono)["passes"]  # a restrição garante a porta


def test_monotonicity_tolerance_is_five_tenths_of_a_point(monkeypatch):
    base = {"format": pf.FORMAT, "kind": "formula_prior", "sigma": SIGMA}
    real = pf.predict_params

    def bumpy(params, df):
        p = real(base, df)
        return np.clip(p - 0.004 * (df["score_differential"].to_numpy() % 2), 0, 1)  # quedas de 0,4 pp: dentro da tolerância

    monkeypatch.setattr(pf, "predict_params", bumpy)
    assert W.monotonicity_report({})["passes"]
    monkeypatch.setattr(pf, "predict_params", lambda p, d: np.clip(real(base, d) - 0.02 * (d["score_differential"].to_numpy() % 2), 0, 1))
    assert not W.monotonicity_report({})["passes"]


# ------------------------------------------------------------------ regra de seleção e desempate

LL = {"prior_only": 0.62, "formula": 0.52, "formula_prior": 0.48, "logit_score_time": 0.47, "logit_state": 0.455,
      "gbm_state_mono": 0.4545, "gbm_state_free": 0.452}
ALL_PASS = {c: True for c in W.CANDIDATES}


def test_choose_picks_lowest_log_loss_among_gate_passers():
    d = W.choose(LL, {**ALL_PASS, "gbm_state_free": False}, lambda a, b: (-0.002, -0.0001))
    assert d["selected"] == "gbm_state_mono" and not d["tiebreak"]["applied"]  # logístico a 0,0005: IC exclui zero
    assert d["eligible"] == ["gbm_state_mono", "logit_state", "logit_score_time"] and d["beats_baselines"]
    assert d["best_baseline"] == "formula_prior" and d["ranking"][0] == "gbm_state_free"


def test_choose_tiebreak_gives_the_logit_only_when_margin_small_and_ci_includes_zero():
    free_out = {**ALL_PASS, "gbm_state_free": False}
    d = W.choose(LL, free_out, lambda a, b: (-0.001, 0.002))
    assert d["selected"] == "logit_state" and d["tiebreak"]["applied"] and d["tiebreak"]["margin_log_loss"] == pytest.approx(0.0005)
    big = dict(LL, gbm_state_mono=0.450)  # GBM melhor por 0,005: o desempate não vale mesmo com IC incluindo zero
    d2 = W.choose(big, free_out, lambda a, b: (-0.01, 0.01))
    assert d2["selected"] == "gbm_state_mono" and not d2["tiebreak"]["applied"] and d2["tiebreak"]["margin_log_loss"] > 0.001
    d3 = W.choose(LL, free_out, lambda a, b: (0.0001, 0.003))  # IC exclui zero
    assert d3["selected"] == "gbm_state_mono"
    # logístico melhor que o GBM: nada a desempatar
    d4 = W.choose(dict(LL, logit_state=0.44), free_out, lambda a, b: (_ for _ in ()).throw(AssertionError("não deveria chamar")))
    assert d4["selected"] == "logit_state" and not d4["tiebreak"]["applied"]


def test_choose_requires_gate_and_beating_the_best_baseline():
    d = W.choose(LL, {c: False for c in W.CANDIDATES}, lambda a, b: (0, 0))
    assert d["selected"] == "none" and not d["beats_baselines"] and "monotonicidade" in d["reason"]
    weak = dict(LL, formula_prior=0.40)
    d2 = W.choose(weak, ALL_PASS, lambda a, b: (-1, 1))
    assert d2["selected"] == "none" and not d2["beats_baselines"] and "formula_prior" in d2["reason"]
    # sem a porta barrando ninguém, o melhor GBM (0,452) supera a melhor logística (0,455) por 0,003 > 0,001: sem desempate
    assert W.choose(LL, ALL_PASS, lambda a, b: (-1, 1))["selected"] == "gbm_state_free"


# ------------------------------------------------------------------ métricas por jogo, faixas e bootstrap

def test_game_mean_log_loss_by_hand_differs_from_pooled():
    test = pd.DataFrame({"game_id": ["a", "a", "a", "b"], "won": [1, 1, 1, 0]})
    p = np.array([0.9, 0.9, 0.9, 0.5])
    per_game = (-math.log(0.9) + -math.log(0.5)) / 2
    assert W.game_mean_log_loss(test, p) == pytest.approx(per_game)
    assert M.log_loss_binary(test["won"], p) != pytest.approx(per_game)
    np.testing.assert_allclose(W.play_log_loss([1, 0], [0.8, 0.8]), [-math.log(0.8), -math.log(0.2)])
    assert W.play_log_loss([1, 0], [0.8, 0.8]).mean() == pytest.approx(M.log_loss_binary([1, 0], [0.8, 0.8]))


def test_band_edges_are_exclusive_below_and_inclusive_above():
    sec = np.array([3600, 2700.5, 2700, 1800, 900, 901, 600, 300, 120, 119, 0])
    labels = [next(b for b, lo, hi in W.BANDS if lo < s <= hi) for s in sec]
    assert labels == [">2700", ">2700", "1800-2700", "900-1800", "600-900", "900-1800", "300-600", "120-300", "<=120", "<=120", "<=120"]
    allm = np.vstack([W.band_mask(sec, lo, hi) for _b, lo, hi in W.BANDS]).sum(axis=0)
    assert (allm == 1).all()  # as 7 faixas particionam [0, 3600]


def test_game_bootstrap_resamples_whole_games_and_is_paired():
    gid = np.repeat(np.arange(40), 10)
    v = np.repeat(np.arange(40) / 40.0, 10)  # valor constante dentro do jogo
    b = W.GameBootstrap(gid, reps=500, seed=0)
    r = b.interval(v)
    assert r["point"] == pytest.approx(v.mean()) and r["lo"] < r["point"] < r["hi"] and r["games"] == 40
    # iid por jogada daria um intervalo muito mais estreito: o bootstrap por jogo respeita a correlação interna
    iid = np.random.default_rng(1).choice(v, size=(500, len(v))).mean(axis=1)
    assert (r["hi"] - r["lo"]) > 2.5 * (np.quantile(iid, 0.975) - np.quantile(iid, 0.025))
    # reprodutível e pareado: a diferença de duas séries com a mesma estrutura tem a sua própria incerteza (zero aqui)
    r2 = W.GameBootstrap(gid, reps=500, seed=0).interval(v)
    assert r == r2
    d = b.interval(v - v)
    assert d["lo"] == d["hi"] == d["point"] == 0.0
    shifted = b.interval((v + 0.1) - v)
    assert shifted["lo"] == pytest.approx(0.1) and shifted["hi"] == pytest.approx(0.1)
    # máscara (faixa de tempo): só as jogadas marcadas contam
    m = np.arange(len(v)) % 10 < 5
    assert b.interval(v, m)["n"] == int(m.sum()) and b.interval(v, m)["point"] == pytest.approx(v[m].mean())
    assert b.idx.shape == (500, 40)


def test_wp_artifacts_bands_calibration_alerts_and_ids(data):
    df, _ = data
    test = df[df.season >= 2018].reset_index(drop=True)
    pred = np.full(len(test), 0.5)
    art = W.wp_artifacts(test, pred)
    assert set(art) == {"by_season.json", "by_time_band.json", "calibration.json", "calibration_by_band.json", "oos_pred.json"}
    assert sum(r["n"] for r in art["by_time_band.json"]["rows"]) == len(test)
    assert [r["season"] for r in art["by_season.json"]["rows"]] == [2018, 2019, 2020]
    o = art["oos_pred.json"]
    assert o["n"] == len(test) and o["ids_sha256"] == W.ids_sha256(W.row_ids(test)) and len(o["p"]) == len(test)
    assert art["calibration_by_band.json"]["alerts"] == [] or all(abs(a["diff"]) > W.ALERT_GAP for a in art["calibration_by_band.json"]["alerts"])
    # um previsto muito errado no fim do jogo dispara o alerta (n suficiente) e só no 4º quarto
    big = pd.concat([test] * 40, ignore_index=True)
    late = big["game_seconds_remaining"].to_numpy() <= 900
    wrong = np.where(late, np.where(big["won"].to_numpy() == 1, 0.2, 0.8), 0.5)
    alerts = W.wp_artifacts(big, wrong)["calibration_by_band.json"]["alerts"]
    assert alerts and all(a["band"] in W.FOURTH_QUARTER_BANDS and a["n"] >= W.ALERT_MIN_N for a in alerts)
    # piso por decil: 1.000 jogadas (a faixa <=120 tem ~1.846 por decil e antes nunca disparava)
    assert W.ALERT_MIN_N == 1000 and W.ALERT_GAP == 0.03
    mid = pd.concat([test] * 8, ignore_index=True).assign(game_seconds_remaining=60.0)  # tudo na faixa <=120: decis de ~1.800
    ws = np.where(mid["won"].to_numpy() == 1, 0.2, 0.8) + 1e-5 * (np.arange(len(mid)) % 97)
    got = W.wp_artifacts(mid, ws)["calibration_by_band.json"]["alerts"]
    assert any(a["band"] == "<=120" and 1000 <= a["n"] < 2000 for a in got)
    assert W.EXTRA_METRICS["game_mean_log_loss"](test, pred) == pytest.approx(math.log(2))


# ------------------------------------------------------------------ backtest, seleção do desenho, registro, prospectiva, cartão

def _fake_backtest_build(monkeypatch, games):
    """O build do backtest ("synth-build") só conhece `games` (ids de jogos já disputados)."""
    import features
    tables = {"games": pl.DataFrame({"game_id": list(games), "completed": [True] * len(games)})}
    monkeypatch.setattr(features, "load_tables", lambda build_id, home=None: tables)


@pytest.fixture
def bt(data, monkeypatch):  # por teste: o conftest isola o MLflow de cada teste
    df, info = data
    _fake_backtest_build(monkeypatch, df["game_id"].unique())
    res = W.run(df, "synth-build")
    ds = W.finalize(res, df)
    return df, info, res, ds


def test_backtest_pools_all_test_rows_and_models_beat_the_formulas(bt):
    df, info, res = bt[0], bt[1], bt[2]
    assert [s.name for s in W.splits_for(df)] == ["s2018", "s2019", "s2020"]
    n = int((df.season >= 2018).sum())
    assert all(d["n"] == n for d in res.pooled.values())
    assert res.roles["formula"] == res.roles["prior_only"] == res.roles["formula_prior"] == "baseline"
    assert res.roles["nflverse_wp"] == res.roles["nflverse_vegas_wp"] == res.roles["market_prior"] == "reference"
    assert set(res.pooled) == {*W.CANDIDATES, *W.BASELINES, *W.REFERENCES}
    assert all("game_mean_log_loss" in d for d in res.pooled.values())
    best = min(res.pooled[c]["log_loss"] for c in W.CANDIDATES)
    assert best < min(res.pooled[b]["log_loss"] for b in W.BASELINES)


def test_finalize_applies_the_design_rule_and_overwrites_the_tags(bt):
    df, info, res, ds = bt
    d = ds["decision"]
    assert d["selected"] in W.CANDIDATES and d["beats_baselines"]
    tags = mlflow.MlflowClient().get_run(res.parent_run_id).data.tags
    assert tags["selected_model"] == d["selected"] and tags["beats_baselines"] == "true" and tags["design_selection"] == "H-D19"
    assert tags["harness_selected_model"] == res.selected_model
    assert ds["monotonicity"]["gbm_state_mono"]["passes"] and set(ds["monotonicity"]) == set(W.CANDIDATES)
    assert ds["comparisons"]["bootstrap"] == {"unit": "jogo", "reps": 2000, "seed": 0, "level": 0.95, "paired": True}
    assert set(ds["comparisons"]["by_band"]["nflverse_wp"]) == {b for b, _l, _h in W.BANDS}
    assert set(ds["comparisons"]["by_band"]["nflverse_vegas_wp"]) == {b for b, _l, _h in W.BANDS}
    assert "nflverse_vegas_wp" in ds["comparisons"]["pooled"]
    assert ds["test_games"] == df.loc[df.season >= 2018, "game_id"].nunique()
    # idempotente: reaplicar dá a mesma decisão
    again = W.finalize(res, df)
    assert again["decision"]["selected"] == d["selected"] and again["comparisons"] == ds["comparisons"]
    assert W.latest_parent(only_beating=True, data_id="synth-build").info.run_id == res.parent_run_id


def test_out_of_sample_predictions_are_the_fold_predictions_in_harness_order(bt):
    df, info, res, ds = bt
    sel = ds["decision"]["selected"]
    oos = W.oos_predictions(res.parent_run_id, sel, df)
    tr, te = B.split_frames(df, W.splits_for(df)[1])
    want = W.selected_model(sel).fit(tr).predict(te)
    got = np.array([oos[i] for i in W.row_ids(te)])
    np.testing.assert_allclose(got, want, atol=1e-12)
    assert len(oos) == int((df.season >= 2018).sum())
    # a recomputação do log loss pooled reproduz o do harness
    assert W.test_frame(df)["won"].shape[0] == len(oos)
    with pytest.raises(W.WpIngameError, match="não casa"):
        W.oos_array(res.parent_run_id, sel, W.test_frame(df).iloc[::-1].reset_index(drop=True))


def test_games_after_the_backtest_build_stay_out_of_the_hash_but_changed_history_still_fails(bt, monkeypatch):
    df, info, res, ds = bt
    sel = ds["decision"]["selected"]
    base = W.oos_predictions(res.parent_run_id, sel, df)
    # um jogo novo (entre o build do backtest e o corte): não pertence ao backtest, a conferência segue passando
    new = df[df["game_id"] == df["game_id"].iloc[-1]].copy()
    new["game_id"] = "2020_99_NEW_GAME"
    both = pd.concat([df, new], ignore_index=True)
    assert W.oos_predictions(res.parent_run_id, sel, both) == base
    # histórico DENTRO do recorte reescrito: o erro continua e não manda refazer o backtest
    changed = both.copy()
    first = changed[changed["game_id"] == df["game_id"].iloc[-1]].index[0]
    changed.loc[first, "play_id"] = int(changed.loc[first, "play_id"]) + 100000
    with pytest.raises(W.WpIngameError, match="decisão registrada") as e:
        W.oos_predictions(res.parent_run_id, sel, changed)
    assert "rode `backtest" not in str(e.value)


def test_register_json_pyfunc_predict_all_and_prospective(bt, tmp_path, monkeypatch):
    df, info, res, ds = bt
    out = W.register(df, info, res.parent_run_id)
    sel = ds["decision"]["selected"]
    assert out["name"] == "hub-wp-ingame" and out["version"] == "1" and out["selected_model"] == sel
    model = mlflow.pyfunc.load_model("models:/hub-wp-ingame@champion")
    params, mv = W.champion_params()
    tail = df.tail(40)
    np.testing.assert_allclose(model.predict(pf.raw_frame(tail)), W.selected_model(sel).fit(df).predict(tail), atol=1e-9)
    assert mv.tags["selected_model"] == sel and params["format"] == pf.FORMAT
    with pytest.raises(W.WpIngameError, match="data_id"):
        W.register(df, {**info, "build_id": "outro"}, res.parent_run_id)
    # previsões em lote: walk-forward no teste, champion dentro da amostra antes; depois do corte, champion prospectivo
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "wp_ingame", "2021-01-01T00:00:00Z")
    a = pd.read_parquet(W.predict_all(df, {**info, "cutoff_utc": "2021-01-01T00:00:00Z"}, tmp_path / "home"))
    assert len(a) == len(df)
    assert set(a.loc[a.season >= 2018, "p_source"]) == {"walk_forward"} and set(a.loc[a.season < 2018, "p_source"]) == {"champion_in_sample"}
    pos_home = df["pos_is_home"].to_numpy() == 1.0
    np.testing.assert_allclose(a["p_home"].to_numpy(), np.where(pos_home, a["p_pos"], 1 - a["p_pos"]))
    # prospectiva: só jogadas com kickoff >= corte
    monkeypatch.setattr(W, "load_rows", lambda b, h: (df, info))
    cut = pd.Timestamp("2020-10-01", tz="UTC")
    pe = W.prospective_eval(None, "home", cut)
    want = int((pd.to_datetime(df.kickoff_utc) >= cut).sum())
    assert pe["n"] == want > 0 and pe["games"] == df[pd.to_datetime(df.kickoff_utc) >= cut]["game_id"].nunique()
    assert {"prior_only.log_loss", "formula.log_loss", "formula_prior.log_loss"} <= set(pe["reference"])
    assert pe["metrics"]["log_loss_se_bootstrap_games"] > 0
    assert W.prospective_eval(None, "home", pd.Timestamp("2030-01-01", tz="UTC"))["n"] == 0


def test_card_has_the_design_sections(bt):
    df, info, res, ds = bt
    W.register(df, info, res.parent_run_id)
    text = W.card_text(res.parent_run_id, info)
    for s in ("Regra de seleção do desenho (H-D19)", "porta de monotonicidade", "Comparação pareada", "Por faixa de tempo restante",
              "4º quarto", "Contagens dos dados", "Limitações", "Prior pré-jogo fora da amostra", "nflverse_wp", "market_prior",
              "H-D19", "Hiperparâmetros fixos", "Champion"):
        assert s in text, s


def test_cutoff_and_modeled(data, monkeypatch):
    df, _ = data
    assert PR.cutoff_for("wp_ingame") == "2026-12-25T00:00:00Z"
    monkeypatch.setitem(PR.MODEL_CUTOFFS, "wp_ingame", "2019-10-01T00:00:00Z")
    m = W.modeled(df)
    assert pd.to_datetime(m.kickoff_utc).max() < pd.Timestamp("2019-10-01", tz="UTC") and len(m) < len(df)
    info = W.info_for(df, "x")
    assert info["rows_after_cutoff"] == len(df) - len(m) and info["rows_before_cutoff"] == len(m)


# ------------------------------------------------------------------ dados reais

@pytest.mark.real_data
def test_real_rows_counts_match_the_design_and_prior_has_no_nulls():
    import hubpaths
    if not (hubpaths.hub_home() / "features" / "current.json").exists():
        pytest.skip("sem cache real do hub")
    df, info = W.load_rows()
    assert info["tie_games"] == 14 and info["tie_plays"] == 2571 and info["without_prior_plays"] == 0
    assert info["null_features_plays"] == 0 and info["overtime_games"] == 242 and info["incomplete_plays"] >= 0
    assert info["rows"] > 549000 and info["seasons"][0] == 2013 and (df["qtr"] <= 4).all()
    assert df.groupby(["game_id", "play_id"]).size().max() == 1 and df["prior_logit"].abs().max() < 4
    assert df["won"].isin([0, 1]).all() and 0.49 < df["won"].mean() < 0.52
    assert info["test_rows"] >= 349407  # 2018..semana 12 de 2026 no build do desenho (só cresce)
    assert info["prior_games_train_n_min"] > 500  # 1ª semana de 2013 treinada com os jogos de 2011-2012


def test_limitations_state_the_honest_reference_and_known_weaknesses():
    txt = " ".join(W.limitations({"tie_games": 14, "cutoff_utc": "2026-12-25T00:00:00Z"}))
    assert "não usa a linha de aposta" in txt and "prior pré-jogo" in txt and "perde em todas as temporadas" in txt
    assert "últimos 2 minutos" in txt and "subestima quem lidera" in txt and "rotulados pelo vencedor final" in txt
    assert "logo é otimista para eles" not in txt


@pytest.mark.real_data
def test_vegas_wp_loader_matches_raw_pbp_and_does_not_touch_the_build():
    import features
    from hubpaths import hub_home
    home = hub_home()
    if not (home / "features" / "current.json").exists():
        pytest.skip("sem feature store")
    bid = features.resolve_build(None, home).name
    v = W.load_vegas_wp(bid, home)
    plays = features.load_tables(bid, home)["plays"].filter(pl.col("ep_eligible"))
    j = plays.select("game_id", "play_id").join(v, on=["game_id", "play_id"], how="left", validate="1:1")
    assert j.height == plays.height and j["vegas_wp"].null_count() == plays["wp"].null_count()
