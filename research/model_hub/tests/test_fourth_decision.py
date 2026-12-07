"""Camada de decisão de 4ª descida: estados escritos à mão, transições e checagens (offline, EP linear de mentira)."""
import json

import numpy as np
import pandas as pd
import polars as pl
import pytest

from models import fourth_decision as D


def lin_ep(y, t, pos_to, def_to, home_field, half, roof):
    """EP de mentira: 6 pontos no 1 adversário, ~0 na própria 25, negativo perto do próprio end zone."""
    return 6.0 - 0.08 * np.asarray(y, dtype="float64")


def make_tables(gain=None, punt_start=None, kick=75.0):
    q = list(D.QUANTILES)
    gains = gain if gain is not None else [0.0] * 10 + [3.0] * 6 + [10.0] * 3 + [60.0]
    zones = {str(z): {"n": 500, "q": [punt_start if punt_start is not None else min(80.0, 100 - z + 40)] * len(q)}
             for z in range(10, 100, 5)}
    return {"format": D.TABLES_FORMAT, "quantiles": q, "gain": {"n": 1000, "q": gains},
            "punt": {"zone": 5, "min_n": 100, "zones": zones},
            "kickoff": {"eras": [list(e) for e in D.KICKOFF_ERAS], "by_season": {"2023": {"n": 1000, "mean": kick}}}}


def states(**cols):
    n = len(next(iter(cols.values())))
    base = {"season": 2023, "half_seconds_remaining": 1500.0, "posteam_timeouts_remaining": 3.0,
            "defteam_timeouts_remaining": 3.0, "posteam_is_home": 1.0, "neutral": 0.0, "half": 1.0, "roof": "outdoors",
            "qtr": 1, "game_seconds_remaining": 3300.0, "play_type": "punt"}
    return pd.DataFrame({**{k: [v] * n for k, v in base.items()}, **cols})


def run(df, p, q, tables=None):
    return D.recommend(df, D.values(df, p, q, tables or make_tables(), lin_ep))


def test_fourth_and_one_at_midfield_goes_and_fourth_and_ten_at_own_25_punts():
    df = states(yardline_100=[50.0, 75.0], ydstogo=[1.0, 10.0])
    out = run(df, [0.70, 0.30], [np.nan, np.nan])
    assert list(out["recommended"]) == ["go", "punt"]
    assert out.loc[0, "v_go"] > out.loc[0, "v_punt"] + 0.5
    assert out.loc[1, "v_punt"] > out.loc[1, "v_go"] + 0.5


def test_go_value_matches_hand_formula():
    t = make_tables(gain=[5.0] * 20, kick=75.0)
    df = states(yardline_100=[40.0], ydstogo=[2.0])
    v = D.values(df, [0.6], [np.nan], t, lin_ep)
    succ = 6 - 0.08 * (40 - 2 - 5)
    fail = -(6 - 0.08 * 60)
    assert v.loc[0, "v_go"] == pytest.approx(0.6 * succ + 0.4 * fail)


def test_success_past_the_goal_line_is_a_touchdown():
    t = make_tables(gain=[0.0] * 20, kick=70.0)
    df = states(yardline_100=[3.0], ydstogo=[3.0])  # 4ª e gol na 3: converter = TD
    v = D.values(df, [0.6], [np.nan], t, lin_ep)
    fail = -(6 - 0.08 * 97)
    assert v.loc[0, "v_go"] == pytest.approx(0.6 * 7 + 0.4 * fail)
    assert v.loc[0, "v_go_net"] == pytest.approx(0.6 * (7 - (6 - 0.08 * 70)) + 0.4 * fail)


def test_field_goal_value_miss_spot_and_range():
    t = make_tables(kick=75.0)
    df = states(yardline_100=[10.0, 30.0, 53.0], ydstogo=[5.0, 5.0, 5.0])
    v = D.values(df, [0.5] * 3, [0.9, 0.8, 0.4], t, lin_ep)
    after_score = 6 - 0.08 * 75
    # chute da 10: erro devolve a bola na 20 do adversário (opp yardline_100 = 80)
    assert v.loc[0, "v_fg"] == pytest.approx(0.9 * 3 + 0.1 * -(6 - 0.08 * 80))
    # chute da 30: erro no local do chute, 37 jardas do end zone do chutador -> 63 para o adversário
    assert v.loc[1, "v_fg"] == pytest.approx(0.8 * 3 + 0.2 * -(6 - 0.08 * 63))
    assert v.loc[1, "v_fg_net"] == pytest.approx(v.loc[1, "v_fg"] - 0.8 * after_score)
    assert np.isnan(v.loc[2, "v_fg"])  # 53 + 18 = 71 > 70


def test_punt_value_uses_zone_quantiles_and_touchback():
    t = make_tables(punt_start=80.0)  # touchback em todas as zonas
    df = states(yardline_100=[35.0], ydstogo=[8.0])
    v = D.values(df, [0.4], [0.5], t, lin_ep)
    assert v.loc[0, "v_punt"] == pytest.approx(-(6 - 0.08 * 80))


def test_punt_not_an_option_inside_30_and_missing_zone_is_nan():
    t = make_tables()
    del t["punt"]["zones"]["90"]
    df = states(yardline_100=[25.0, 92.0], ydstogo=[10.0, 10.0])
    out = run(df, [0.3, 0.3], [0.9, np.nan], t)
    assert out.loc[0, "recommended"] in ("go", "fg")
    assert np.isnan(out.loc[1, "v_punt"])
    assert out.loc[1, "recommended"] == "go" and np.isnan(out.loc[1, "margin"])


def test_possession_change_swaps_timeouts_and_home_field():
    seen = []

    def spy(y, t, pos_to, def_to, home_field, half, roof):
        seen.append((np.asarray(pos_to)[0], np.asarray(def_to)[0], np.asarray(home_field)[0], np.asarray(t)[0]))
        return lin_ep(y, t, pos_to, def_to, home_field, half, roof)
    df = states(yardline_100=[50.0], ydstogo=[1.0], posteam_timeouts_remaining=[3.0], defteam_timeouts_remaining=[1.0])
    D.values(df, [0.5], [np.nan], make_tables(), spy)
    assert (1.0, 3.0, 0.0, 1494.0) in seen      # adversário: timeouts trocados, sem mando, 6 s depois
    assert (3.0, 1.0, 1.0, 1494.0) in seen      # próprio time depois de converter
    df2 = df.assign(neutral=1.0)
    seen.clear()
    D.values(df2, [0.5], [np.nan], make_tables(), spy)
    assert all(h == 0.0 for *_x, h, _t in seen)  # campo neutro: ninguém tem mando


def test_recommend_chosen_left_on_table_close_and_late():
    df = states(yardline_100=[50.0, 50.0, 50.0], ydstogo=[1.0, 1.0, 1.0],
                play_type=["punt", "run", "field_goal"], qtr=[1, 4, 5], game_seconds_remaining=[3000.0, 300.0, 100.0])
    out = run(df, [0.7] * 3, [np.nan] * 3)
    assert list(out["chosen"]) == ["punt", "go", "fg"]
    assert out.loc[0, "left_on_table"] == pytest.approx(out.loc[0, "v_go"] - out.loc[0, "v_punt"])
    assert out.loc[1, "left_on_table"] == pytest.approx(0.0)
    assert np.isnan(out.loc[2, "left_on_table"])  # FG sem q (NaN): opção indisponível
    assert list(out["late_game"]) == [False, True, True]
    assert out["close_call"].dtype == bool


def test_kickoff_start_uses_same_rule_era_or_latest_season():
    t = {"kickoff": {"by_season": {"2014": {"n": 100, "mean": 78.0}, "2015": {"n": 300, "mean": 76.0},
                                   "2022": {"n": 100, "mean": 75.0}, "2023": {"n": 100, "mean": 74.0}}}}
    assert D.kickoff_start(t, 2015) == pytest.approx((78 * 100 + 76 * 300) / 400)
    assert D.kickoff_start(t, 2023) == pytest.approx(74.5)
    assert D.kickoff_start(t, 2024) == pytest.approx(74.0)  # regra nova sem dados: temporada mais recente


def test_transition_events_punt_and_kickoff_next_play():
    plays = pl.DataFrame({
        "game_id": ["G"] * 8, "order_sequence": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0], "season": [2020] * 8,
        "season_type": ["REG"] * 8,
        "posteam": ["A", "A", "A", "B", "B", "B", "A", "A"],
        "play_type": ["kickoff", "run", "punt", "no_play", "pass", "kickoff", "kickoff", "run"],
        "down": [None, 1, 4, 1, 1, None, None, 1],
        "yardline_100": [35.0, 75.0, 60.0, 80.0, 82.0, 35.0, 35.0, 70.0]})
    games = pl.DataFrame({"game_id": ["G"], "kickoff_utc": [pd.Timestamp("2020-09-13T17:00Z")]})
    ev = D.transition_events(plays, games)
    assert ev["punt"]["start"].tolist() == [82.0]          # pula o no_play; outro time; 1ª descida
    assert ev["kickoff"]["start"].tolist() == [75.0, 70.0]  # o kickoff seguido de re-kick fica fora


def test_gain_events_only_with_room_and_clipped():
    rows = pd.DataFrame({"play_type": ["pass", "run", "pass", "punt"], "converted": [1, 1, 1, -1],
                         "yardline_100": [60.0, 25.0, 70.0, 50.0], "ydstogo": [5.0, 3.0, 4.0, 5.0],
                         "yards_gained": [12.0, 30.0, 2.0, 0.0], "season": [2020] * 4,
                         "kickoff_utc": [pd.Timestamp("2020-09-13T17:00Z")] * 4})
    g = D.gain_events(rows)
    assert g["gain"].tolist() == [7.0, 27.0, 0.0]  # punt fora; ganho abaixo do marcador vira 0


def test_cluster_ci_contains_mean_and_is_deterministic():
    rng = np.random.default_rng(1)
    v = rng.normal(0.3, 2.0, 2000)
    g = np.repeat(np.arange(200), 10)
    a, b = D.cluster_ci(v, g), D.cluster_ci(v, g)
    assert a == b and a[0] < v.mean() < a[1]


def test_reality_check_bias_sign_and_excludes_late():
    dec = pd.DataFrame({"game_id": ["g1", "g1", "g2", "g2"], "season": [2020] * 4, "late_game": [False, False, False, True],
                        "chosen": ["go", "punt", "go", "go"], "v_chosen": [1.0, -0.5, 2.0, 9.0],
                        "next_score_points": [3.0, -3.0, 7.0, -7.0]})
    r = D.reality_check(dec)
    assert r["by_action"]["go"]["n"] == 2
    assert r["by_action"]["go"]["bias"] == pytest.approx(((3 - 1) + (7 - 2)) / 2)
    assert r["by_action"]["all"]["n"] == 3


def test_frozen_tables_roundtrip_and_tamper_detection(tmp_path):
    ts = pd.to_datetime(["2025-10-01T17:00Z"] * 300 + ["2026-12-20T17:00Z"] * 50, utc=True)
    rng = np.random.default_rng(0)
    seasons = np.r_[[2025] * 300, [2026] * 50]
    ev = {"punt": pd.DataFrame({"season": seasons, "kickoff_utc": ts, "yardline_100": 40.0,
                                "start": rng.integers(60, 95, 350).astype(float)}),
          "kickoff": pd.DataFrame({"season": seasons, "kickoff_utc": ts, "yardline_100": 35.0,
                                   "start": rng.integers(60, 80, 350).astype(float)})}
    gains = pd.DataFrame({"season": seasons, "kickoff_utc": ts, "gain": rng.integers(0, 30, 350).astype(float)})
    rows = pd.DataFrame({"kickoff_utc": ts[:300]})
    cut = "2026-12-18T00:00:00Z"
    path = tmp_path / "t.json"
    t = D.freeze_tables(ev, gains, rows, cut, "build", path)
    assert t["data"]["through_kickoff_utc"] == "2025-10-01T17:00:00Z"
    assert t["punt"]["zones"]["40"]["n"] == 300
    D.load_frozen_tables(ev, gains, cut, path)  # eventos depois do corte não mudam nada
    ev2 = {**ev, "punt": ev["punt"].assign(start=ev["punt"]["start"] + 1)}
    with pytest.raises(D.DecisionError, match="diferem"):
        D.load_frozen_tables(ev2, gains, cut, path)
    with pytest.raises(D.DecisionError, match="prospectivos"):
        D.freeze_tables(ev, gains, pd.DataFrame({"kickoff_utc": ts}), cut, "build", path)
    assert json.loads(path.read_text())["format"] == D.TABLES_FORMAT
