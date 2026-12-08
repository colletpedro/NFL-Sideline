"""Exporter público (ADR-013): bootstrap, escrita atômica e contrato dos JSON versionados em web-ui/public/data/models."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

import publish as P

REPO = Path(__file__).resolve().parents[3]
PUBLISHED = REPO / "web-ui" / "public" / "data" / "models"


# ------------------------------------------------------------------ bootstrap

def test_bootstrap_identical_losses_is_zero():
    loss = np.array([0.5, 0.7, 0.2, 0.9])
    r = P.cluster_bootstrap(loss, loss, ["a", "b", "c", "d"])
    assert r["diff"] == 0 and r["lo"] == 0 and r["hi"] == 0 and r["clusters"] == 4


def test_bootstrap_is_deterministic_and_brackets_point():
    rng = np.random.default_rng(1)
    m, r, c = rng.random(300), rng.random(300), np.repeat(np.arange(30), 10)
    a = P.cluster_bootstrap(m, r, c)
    b = P.cluster_bootstrap(m, r, c)
    assert a == b
    assert a["lo"] <= a["diff"] <= a["hi"]
    assert a["diff"] == pytest.approx(m.mean() - r.mean(), abs=1e-6)


def test_bootstrap_sqrt_compares_rmse():
    se_m, se_r = np.array([4.0, 16.0]), np.array([9.0, 9.0])
    r = P.cluster_bootstrap(se_m, se_r, [1, 2], transform="sqrt")
    assert r["diff"] == pytest.approx(np.sqrt(10.0) - 3.0, abs=1e-6)


def test_bootstrap_resamples_whole_clusters():
    # um cluster com 9 unidades ruins e nove clusters bons de 1 unidade: o IC tem de refletir 10 clusters, não 18 linhas
    m = np.array([1.0] * 9 + [0.0] * 9)
    r = np.zeros(18)
    c = [0] * 9 + list(range(1, 10))
    out = P.cluster_bootstrap(m, r, c)
    assert out["clusters"] == 10
    assert out["lo"] == 0.0  # reamostras sem o cluster 0 existem


def test_bootstrap_rejects_bad_input():
    with pytest.raises(P.PublishError):
        P.cluster_bootstrap([1.0], [1.0, 2.0], [1, 2])
    with pytest.raises(P.PublishError):
        P.cluster_bootstrap([np.nan], [1.0], [1])


def test_weekly_groups_by_week():
    import pandas as pd
    f = pd.DataFrame({"season": [2026] * 3, "week": [12, 12, 13], "a": [1.0, 3.0, 4.0], "b": [np.nan, 1.0, 9.0]})
    rows = P.weekly(f, {"x": "a", "y": "b"})
    assert rows == [{"season": 2026, "week": 12, "n": 2, "x": 2.0, "y": 1.0},
                    {"season": 2026, "week": 13, "n": 1, "x": 4.0, "y": 9.0}]
    assert P.weekly(f, {"x": "a"}, "sqrt")[1]["x"] == 2.0


# ------------------------------------------------------------------ escrita

def _payloads(v=1):
    return {f: {"contract": P.CONTRACT, "schemaVersion": 1, "v": v} for f in P.FILES}


def test_write_is_atomic_and_skips_when_only_generated_at_changes(tmp_path):
    out = tmp_path / "site" / "models"
    assert P.write(_payloads(), out, now="2026-12-01T00:00:00Z") is True
    first = (out / "index.json").read_text()
    assert json.loads(first)["generatedAt"] == "2026-12-01T00:00:00Z"
    assert P.write(_payloads(), out, now="2026-12-02T00:00:00Z") is False
    assert (out / "index.json").read_text() == first
    assert P.write(_payloads(2), out, now="2026-12-02T00:00:00Z") is True
    assert json.loads((out / "ep.json").read_text())["v"] == 2
    assert sorted(p.name for p in out.parent.iterdir()) == ["models"]  # sem temporários nem backup


def test_write_requires_all_files(tmp_path):
    p = _payloads()
    p.pop("ep.json")
    with pytest.raises(P.PublishError):
        P.write(p, tmp_path / "models")


# ------------------------------------------------------------------ contrato dos arquivos publicados

def _published():
    if not PUBLISHED.exists():
        pytest.skip("JSON do hub ainda não publicados")
    idx = json.loads((PUBLISHED / "index.json").read_text())
    names = (*P.FILES, *(P.games_file(s) for s in idx["fourthGamesSeasons"]))
    return {f: json.loads((PUBLISHED / f).read_text()) for f in names}


def test_published_files_follow_contract():
    files = _published()
    assert sorted(p.relative_to(PUBLISHED).as_posix() for p in PUBLISHED.rglob("*") if p.is_file()) == sorted(files)
    assert files["index.json"]["fourthGamesSeasons"] and files["index.json"]["fourthGamesSeasons"] == sorted(
        files["index.json"]["fourthGamesSeasons"])
    for name, d in files.items():
        assert d["contract"] == "model-hub" and d["schemaVersion"] == 1, name
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", d["generatedAt"])
        assert set(d["dataThrough"]) == {"season", "week", "lastGameUtc"}
    keys = [m["key"] for m in files["index.json"]["models"]]
    assert keys == list(P.MODEL_ORDER) == ["wp_pregame", "ratings", "ep", "fg", "fourth", "wp_ingame"]
    assert files["index.json"]["prospective"]["cutoffUtc"] == "2026-11-25T00:00:00Z"
    for m in files["index.json"]["models"]:
        detail = files[f"{m['key']}.json"]
        assert detail["champion"] == m["champion"]
        assert detail["prospective"]["n"] == m["headline"]["n"]
        assert detail["prospective"]["cutoffUtc"] == m["cutoffUtc"] == P.PR.cutoff_for(m["key"])
    assert files["fg.json"]["prospective"]["cutoffUtc"] == "2026-12-04T00:00:00Z"  # H-D16
    assert files["wp_ingame.json"]["prospective"]["cutoffUtc"] == "2026-12-25T00:00:00Z"  # H-D19


def test_index_entries_carry_the_headline_interval_and_freeze_week():
    files = _published()
    expected_week = {"wp_pregame": 12, "ratings": 12, "ep": 12, "fg": 13, "fourth": 15, "wp_ingame": 16}
    for m in files["index.json"]["models"]:
        prospective = files[f"{m['key']}.json"]["prospective"]
        assert m["pairedInterval"] == prospective[P.HEADLINE_INTERVAL[m["key"]]]
        assert (m["metricUnit"], m["digits"]) == P.METRIC_DISPLAY[m["headline"]["metric"]]
        assert m["frozenBeforeWeek"] == expected_week[m["key"]]


def test_freeze_week_is_the_first_week_with_a_kickoff_at_or_after_the_cutoff():
    import pandas as pd
    games = pd.DataFrame({"season": [2025, 2026, 2026, 2026, 2026],
                          "week": [18, 11, 12, 12, 13],
                          "kickoff_utc": pd.to_datetime(["2026-01-04T18:00Z", "2026-11-22T18:00Z", "2026-11-26T18:00Z",
                                                          "2026-11-29T18:00Z", "2026-12-04T01:15Z"], utc=True)})
    assert P.freeze_week(games, 2026, "2026-11-25T00:00:00Z") == 12
    assert P.freeze_week(games, 2026, "2026-12-04T00:00:00Z") == 13
    assert P.freeze_week(games, 2026, "2027-01-01T00:00:00Z") is None


def test_published_intervals_bracket_point_estimates():
    for name, d in _published().items():
        if name == "index.json" or P.is_games_file(name):
            continue
        for k, ci in d["prospective"].items():
            if k.startswith("vs") and ci is not None:
                assert ci["lo"] <= ci["diff"] <= ci["hi"], (name, k)


def test_published_market_gap_rules():
    wp = _published()["wp_pregame.json"]
    assert wp["marketNotice"] == P.MARKET_NOTICE
    games = wp["prospective"]["games"] + (wp["upcoming"]["games"] if wp["upcoming"] else [])
    for g in games:
        if g["pHomeMarket"] is None or g["pHomeModel"] is None:
            assert g["modelMinusMarketPp"] is None and g["largeGap"] is False
        else:
            assert g["modelMinusMarketPp"] == pytest.approx(100 * (g["pHomeModel"] - g["pHomeMarket"]), abs=0.02)
            assert g["largeGap"] == (abs(g["modelMinusMarketPp"]) > wp["largeGapThresholdPp"])


def test_published_files_have_no_forbidden_content():
    notice = P.MARKET_NOTICE.lower()
    for name, d in _published().items():
        text = json.dumps(d, ensure_ascii=False)
        assert "/Users/" not in text and "<home>" not in text and "run_id" not in text.lower(), name
        assert not re.search(r"\b[0-9a-f]{32}\b", text), f"{name}: id de execução do MLflow"
        rest = text.lower().replace(json.dumps(notice, ensure_ascii=False)[1:-1], "")
        for word in ("edge", "value bet", "lock", "best bet"):
            assert not re.search(rf"\b{word}\b", rest), f"{name}: '{word}' fora do aviso"  # palavra inteira: "blocked" passa


def test_large_gap_threshold_matches_wp_module():
    from models import wp_pregame as WP
    assert P.LARGE_GAP_PP == WP.LARGE_DISAGREEMENT_PP


def test_published_prospective_rows_are_after_cutoff():
    files = _published()
    cutoff = files["index.json"]["prospective"]["cutoffUtc"]
    for name in ("wp_pregame.json", "ratings.json"):
        games = files[name]["prospective"]["games"]
        assert games and all(g["kickoffUtc"] >= cutoff for g in games), name
        up = files[name]["upcoming"]
        assert up is None or all(g["homeScore"] is None and g["kickoffUtc"] >= cutoff for g in up["games"])


def test_published_ratings_margins_come_from_frozen_champion():
    rt = _published()["ratings.json"]
    frozen = {t["team"]: t["ratingAtFreeze"] for t in rt["ranking"]["teams"]}
    for g in rt["prospective"]["games"] + (rt["upcoming"]["games"] if rt["upcoming"] else []):
        expected = 2.0 * (not g["neutral"]) + frozen[g["home"]] - frozen[g["away"]]
        assert g["predMargin"] == pytest.approx(expected, abs=0.03), g["gameId"]


def test_published_headlines_compare_the_same_games():
    files = _published()
    for m in files["index.json"]["models"]:
        refs = files[f"{m['key']}.json"]["prospective"]["references"]
        if m["key"] == "wp_pregame":
            assert m["headline"]["value"] == refs["market"]["modelLogLossSameGames"]
            assert m["headline"]["n"] == refs["market"]["n"]
        if m["key"] == "ratings":
            assert m["headline"]["value"] == refs["market"]["modelRmseSameGames"]


# ------------------------------------------------------------------ FG: kickers

def test_kicker_line_by_hand_and_signal_rules():
    r = P.kicker_line(made=3, expected=2.0, var=1.0, attempts=4)
    assert r["fgoe"] == 1.0 and r["fgoeLow90"] == round(1 - P.Z90, 2) and r["signal"] == "few_kicks"
    assert P.kicker_line(12, 9.0, 1.0, 12)["signal"] == "above"
    assert P.kicker_line(6, 9.0, 1.0, 12)["signal"] == "below"
    assert P.kicker_line(10, 9.0, 1.0, 12)["signal"] == "inconclusive"


def test_fg_kickers_accumulate_by_week_and_by_team():
    import pandas as pd
    rows = pd.DataFrame({
        "season": 2026, "week": [1, 1, 3, 3, 4], "kickoff_utc": pd.to_datetime([1, 2, 3, 4, 5], unit="D", utc=True),
        "posteam": ["KC", "KC", "KC", "BUF", "BUF"], "kicker_player_id": ["k1", "k1", "k1", "k1", "k2"],
        "kicker_player_name": ["A", "A", "A", "A", "B"], "made": [1, 0, 1, 1, 1], "p": [0.5, 0.5, 0.8, 0.9, 0.6]})
    k = P.fg_kickers(rows)
    assert k["season"] == 2026 and k["throughWeek"] == 4
    a = next(r for r in k["rows"] if r["kickerId"] == "k1")
    assert a["teams"] == ["KC", "BUF"] and a["attempts"] == 4 and a["made"] == 3 and a["expected"] == 2.7
    kc = k["byTeam"]["KC"][0]["byWeek"]
    assert [w["throughWeek"] for w in kc] == [1, 3] and [w["attempts"] for w in kc] == [2, 3]
    assert kc[-1]["expected"] == 1.8 and kc[-1]["fgoeHigh90"] == round(0.2 + P.Z90 * (0.25 + 0.25 + 0.16) ** 0.5, 2)
    assert [t for t in k["byTeam"]] == ["BUF", "KC"] and [x["kickerId"] for x in k["byTeam"]["BUF"]] == ["k1", "k2"]


def test_published_fg_kickers_are_consistent():
    fg = _published()["fg.json"]
    k = fg["kickers"]
    assert k["minSignalAttempts"] == P.MIN_SIGNAL_KICKS and k["season"] == fg["dataThrough"]["season"]
    for r in k["rows"] + [w for ks in k["byTeam"].values() for kk in ks for w in kk["byWeek"]]:
        assert r["fgoe"] == pytest.approx(r["made"] - r["expected"], abs=0.011)
        assert r["fgoeLow90"] <= r["fgoe"] <= r["fgoeHigh90"]
        want = ("few_kicks" if r["attempts"] < P.MIN_SIGNAL_KICKS else "above" if r["fgoeLow90"] > 0
                else "below" if r["fgoeHigh90"] < 0 else "inconclusive")
        assert r["signal"] == want
    for team, ks in k["byTeam"].items():
        for kk in ks:
            weeks = [w["throughWeek"] for w in kk["byWeek"]]
            assert weeks == sorted(set(weeks)) and weeks[-1] <= k["throughWeek"], team
            att = [w["attempts"] for w in kk["byWeek"]]
            assert att == sorted(att), team
    total = sum(r["attempts"] for r in k["rows"])
    assert total == sum(kk["byWeek"][-1]["attempts"] for ks in k["byTeam"].values() for kk in ks)


def test_published_fourth_down_is_consistent():
    d = _published()["fourth.json"]
    assert d["key"] == "fourth" and d["backtest"]["selected"] == d["champion"]["algorithm"]
    for r in d["reality"]["rows"]:
        assert r["lo"] <= r["bias"] <= r["hi"]
        assert r["bias"] == pytest.approx(r["realized"] - r["predicted"], abs=2e-3)
    cells = d["map"]["cells"]
    assert {c["recommended"] for c in cells} <= {"go", "fg", "punt"}
    for c in cells:
        assert c["toGo"] <= c["yardsToGoal"]
        if c["recommended"] == "fg":
            assert c["yardsToGoal"] + 18 <= 70
        if c["recommended"] == "punt":
            assert c["yardsToGoal"] >= 30
        if c["margin"] is not None:
            best = max(v for v in (c["go"], c["fg"], c["punt"] if c["yardsToGoal"] >= 30 else None) if v is not None)
            assert c[c["recommended"]] == pytest.approx(best, abs=1e-3)
    for c in d["calls"]["rows"]:
        assert c["chosen"] != c["recommended"] and c["pointsLeft"] > 0
    assert d["prospective"]["cutoffUtc"] == "2026-12-18T00:00:00Z"


def test_published_fourth_games_are_consistent():
    files = _published()
    seasons = files["index.json"]["fourthGamesSeasons"]
    assert files["fourth.json"]["teams"]["season"] in seasons
    for season in seasons:
        fg = files[P.games_file(season)]
        assert fg["season"] == season
        if season == files["fourth.json"]["teams"]["season"]:
            assert fg["throughWeek"] == files["fourth.json"]["teams"]["throughWeek"]
        assert fg["games"]
        options = {"go", "fg", "punt"}
        for game_id, plays in fg["games"].items():
            assert re.fullmatch(rf"{season}_\d\d_[A-Z]+_[A-Z]+", game_id) and plays
            order = [(p["quarter"], -p["clock"]) for p in plays]
            assert order == sorted(order), game_id  # na ordem do jogo: o relógio do jogo só diminui
            for p in plays:
                assert p["recommended"] in options
                assert p[p["recommended"]] is not None
                assert p["team"] in game_id.split("_")[2:]
                assert 1 <= p["quarter"] <= 5 and p["clock"] >= 0
                if p["pointsLeft"] is not None:
                    assert p["pointsLeft"] >= 0 and p[p["chosen"]] is not None
                elif p["chosen"] in options:
                    assert p[p["chosen"]] is None
                assert (p["converted"] is None) == (p["chosen"] != "go")
                assert isinstance(p["close"], bool) and isinstance(p["late"], bool)
        assert sum(len(v) for v in fg["games"].values()) > 1000


def test_write_creates_one_file_per_season_and_removes_stale_files(tmp_path):
    out = tmp_path / "models"
    out.mkdir()
    (out / "fourth_games.json").write_text("{}")  # layout antigo
    payloads = {f: {"contract": "model-hub"} for f in P.FILES}
    payloads["index.json"] = {"contract": "model-hub", "fourthGamesSeasons": [2026, 2027]}
    payloads[P.games_file(2026)] = {"season": 2026}
    payloads[P.games_file(2027)] = {"season": 2027}
    assert P.write(payloads, out, now="2026-12-08T00:00:00Z")
    assert P.existing_files(out) == set(payloads)
    assert not P.write(payloads, out)  # nada mudou
    with pytest.raises(P.PublishError):
        P.write({k: v for k, v in payloads.items() if k != P.games_file(2027)}, out)


# ------------------------------------------------------------------ WP dentro do jogo

def _ingame_frame(n_games=3, per=4):
    import pandas as pd
    rng = np.random.default_rng(3)
    rows = []
    for g in range(n_games):
        for i in range(per):
            rows.append({"game_id": f"g{g}", "play_id": i, "season": 2026, "week": 16 + g % 2, "won": float(g % 2),
                         "nflverse_wp": float(rng.uniform(0.2, 0.8)), "nflverse_vegas_wp": float(rng.uniform(0.2, 0.8)),
                         "prior_logit": 0.1, "game_seconds_remaining": 1800.0 - 100 * i, "score_differential": 3.0,
                         "half_seconds_remaining": 900.0 - 100 * i, "yardline_100": 50.0, "down": 1.0, "ydstogo": 10.0,
                         "goal_to_go": 0.0, "posteam_timeouts_remaining": 3.0, "defteam_timeouts_remaining": 3.0,
                         "posteam_home_field": 1.0})
    return pd.DataFrame(rows)


def test_ingame_prospective_is_empty_without_games():
    import pandas as pd
    out = P.ingame_prospective(_ingame_frame().iloc[0:0], np.array([]), "2026-12-25T00:00:00Z")
    assert out["n"] == 0 and out["games"] == 0 and out["weekly"] == []
    assert out["metrics"]["logLoss"] is None and out["vsNflverse"] is None and out["vsVegas"] is None
    assert out["references"]["nflverse"] == {"logLoss": None, "modelLogLossSameGames": None, "n": 0}


def test_ingame_prospective_compares_the_same_plays_and_skips_missing_references():
    f = _ingame_frame()
    f.loc[0, "nflverse_vegas_wp"] = np.nan
    p = np.full(len(f), 0.6)
    out = P.ingame_prospective(f, p, "2026-12-25T00:00:00Z")
    assert out["n"] == 12 and out["games"] == 3
    assert out["references"]["nflverse"]["n"] == 12 and out["references"]["vegas"]["n"] == 11
    y = f["won"].to_numpy()
    want = float(P.binary_log_loss(y, p).mean())
    assert out["metrics"]["logLoss"] == pytest.approx(want, abs=1e-6)
    assert out["references"]["nflverse"]["modelLogLossSameGames"] == pytest.approx(want, abs=1e-6)
    ref = float(P.binary_log_loss(y, f["nflverse_wp"]).mean())
    assert out["vsNflverse"]["diff"] == pytest.approx(want - ref, abs=1e-6)
    assert out["vsNflverse"]["lo"] <= out["vsNflverse"]["diff"] <= out["vsNflverse"]["hi"] and out["vsNflverse"]["clusters"] == 3
    assert out["weekly"][0]["week"] == 16 and sum(w["n"] for w in out["weekly"]) == 12


def test_published_ingame_is_consistent_and_honest():
    d = _published()["wp_ingame.json"]
    assert d["key"] == "wp_ingame" and d["backtest"]["selected"] == d["champion"]["algorithm"] == d["backtest"]["comparisons"]["model"]
    assert PUBLISHED.joinpath("wp_ingame.json").stat().st_size < 100_000
    rows = {r["reference"]: r for r in d["backtest"]["comparisons"]["rows"]}
    assert set(rows) == set(P.WPI_REFERENCES)
    for r in rows.values():
        for ci in (r["logLoss"], r["brier"]):
            assert ci["lo"] <= ci["diff"] <= ci["hi"]
    # as frases da página dependem destes fatos: bate baselines e o wp do nflverse, perde para o vegas_wp
    for name in ("prior_only", "formula", "formula_prior", "nflverse_wp"):
        assert rows[name]["logLoss"]["hi"] < 0, name
    assert rows["nflverse_vegas_wp"]["logLoss"]["lo"] > 0
    assert all(b["vs"]["vegas"]["lo"] > 0 for b in d["bands"]["rows"])
    assert all(s["model"] > s["vegas"] for s in d["backtest"]["bySeason"])
    assert all(s["model"] < s["nflverse"] for s in d["backtest"]["bySeason"][:5])
    early = [b for b in d["bands"]["rows"] if b["band"] in (">2700", "1800-2700", "900-1800")]
    assert all(b["vs"]["nflverse"]["hi"] < 0 for b in early)
    assert sum(b["n"] for b in d["bands"]["rows"]) == next(r["n"] for r in d["backtest"]["rows"] if r["selected"])
    for b in d["bands"]["rows"]:
        for ci in b["vs"].values():
            assert ci["lo"] <= ci["diff"] <= ci["hi"]
    cal = d["calibrationByBand"]
    assert cal["decilesChecked"] == 10 * len(cal["bands"]) == 40
    for a in cal["alerts"]:
        assert abs(a["actual"] - a["pred"]) > 0.03 - 1e-3 and a["n"] >= 1000 and a["diff"] == pytest.approx(a["actual"] - a["pred"], abs=2e-3)
    assert d["prospective"]["cutoffUtc"] == "2026-12-25T00:00:00Z" == P.PR.cutoff_for("wp_ingame")


def test_published_ingame_example_is_a_real_ordered_game():
    d = _published()["wp_ingame.json"]
    e = d["example"]
    assert re.fullmatch(r"\d{4}_\d\d_[A-Z]+_[A-Z]+", e["gameId"]) and e["season"] == d["dataThrough"]["season"]
    assert e["week"] <= d["dataThrough"]["week"] and e["gameId"].split("_")[2:] == [e["away"], e["home"]]
    clocks = [p["clock"] for p in e["points"]]
    assert clocks == sorted(clocks, reverse=True) and clocks[0] >= 3500 and len(clocks) > 50
    for p in e["points"]:
        assert all(p[k] is None or 0 <= p[k] <= 1 for k in ("model", "nflverse", "vegas"))
    assert (e["points"][-1]["model"] > 0.5) == (e["homeScore"] > e["awayScore"])
