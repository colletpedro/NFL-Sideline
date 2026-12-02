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
    return {f: json.loads((PUBLISHED / f).read_text()) for f in P.FILES}


def test_published_files_follow_contract():
    files = _published()
    assert sorted(p.name for p in PUBLISHED.iterdir()) == sorted(P.FILES)
    for name, d in files.items():
        assert d["contract"] == "model-hub" and d["schemaVersion"] == 1, name
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", d["generatedAt"])
        assert set(d["dataThrough"]) == {"season", "week", "lastGameUtc"}
    keys = [m["key"] for m in files["index.json"]["models"]]
    assert keys == ["wp_pregame", "ratings", "ep"]
    for m in files["index.json"]["models"]:
        detail = files[f"{m['key']}.json"]
        assert detail["champion"] == m["champion"]
        assert detail["prospective"]["n"] == m["headline"]["n"]
        assert detail["prospective"]["cutoffUtc"] == files["index.json"]["prospective"]["cutoffUtc"] == "2026-11-25T00:00:00Z"


def test_published_intervals_bracket_point_estimates():
    for name, d in _published().items():
        if name == "index.json":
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
            assert word not in rest, f"{name}: '{word}' fora do aviso"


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
