"""H-D15: avaliação prospectiva do champion congelado (corte fixo, sem dados antes de existirem)."""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from mlflow import MlflowClient

import cli
import hubtrack
import prospective as PR
from models import MODELS
from models import ep as EP
from models import ratings as RT
from models import wp_pregame as W


def test_freeze_file_matches_decision_and_covers_all_models():
    fz = PR.load_freeze()
    assert fz["decision"] == "H-D15" and fz["cutoff_utc"] == PR.CUTOFF_UTC == "2026-11-25T00:00:00Z"
    assert set(fz["models"]) == set(MODELS) == set(PR.EXPERIMENT_KEYS)
    for key, e in fz["models"].items():
        assert e["experiment"] == hubtrack.experiment_name(PR.EXPERIMENT_KEYS[key])
        assert str(e["champion_version"]).isdigit() and len(e["params_sha256"]) == 64 and e["selected_model"]
    assert fz["status"].startswith("congelado em ") and "PROVISORIO" not in fz["status"]  # freeze final (79fcaad)


def test_freeze_with_other_cutoff_is_refused(tmp_path):
    f = tmp_path / "freeze.json"
    f.write_text(json.dumps({"cutoff_utc": "2026-12-01T00:00:00Z", "models": {}}))
    with pytest.raises(PR.ProspectiveError, match="corte"):
        PR.load_freeze(f)


def test_after_cutoff_is_inclusive_and_ignores_nulls():
    k = ["2026-11-24T23:59:59Z", "2026-11-25T00:00:00Z", "2026-11-26T01:00:00Z", None]
    assert PR.after_cutoff(k).tolist() == [False, True, True, False]
    assert PR.after_cutoff(pd.to_datetime(pd.Series(k), utc=True), "2026-11-26T00:00:00Z").tolist() == [False, False, True, False]


def test_wp_metrics_by_hand_and_market_reference():
    post = pd.DataFrame({"home_win": [1, 0], "home_moneyline": [-200.0, np.nan], "away_moneyline": [170.0, np.nan]})
    post["neutral"] = False
    m, ref = W.prospective_metrics(post, [0.8, 0.4])
    assert m["log_loss"] == pytest.approx(-(np.log(0.8) + np.log(0.6)) / 2)
    assert m["brier"] == pytest.approx(((0.2) ** 2 + 0.4 ** 2) / 2) and m["accuracy"] == 1.0
    assert ref["coin.log_loss"] == pytest.approx(np.log(2))
    mk = 200 / 300 / (200 / 300 + 100 / 270)
    assert ref["market.log_loss"] == pytest.approx(-np.log(mk))  # só a linha com par válido
    with pytest.raises(W.WpError, match="sem feature"):
        W.prospective_metrics(post, [0.8, np.nan])


def test_ratings_metrics_by_hand():
    post = pd.DataFrame({"result": [10.0, -3.0], "spread_line": [7.0, np.nan]})
    m, ref = RT.prospective_metrics(post, [4.0, -3.0])
    assert m["rmse"] == pytest.approx(np.sqrt(36 / 2)) and m["mae"] == pytest.approx(3.0) and m["winner_acc"] == 1.0
    assert ref["zero.rmse"] == pytest.approx(np.sqrt((100 + 9) / 2))
    assert ref["market.rmse"] == pytest.approx(3.0) and ref["model_on_market_rows.rmse"] == pytest.approx(6.0)


def test_ep_metrics_by_hand():
    post = pd.DataFrame({"next_score_type": ["TD", "NO_SCORE"], "next_score_points": [7.0, 0.0]})
    P = np.zeros((2, 7)); P[0, 0] = 1.0; P[1, 6] = 1.0  # certeza correta
    for i, c in enumerate(EP.NFLVERSE_COLUMNS):
        post[c] = P[:, i]
    m, ref = EP.prospective_metrics(post, P)
    assert m["log_loss"] == pytest.approx(0.0, abs=1e-9) and m["ep_bias"] == pytest.approx(0.0) and m["ep_mae"] == pytest.approx(0.0)
    assert ref["nflverse.log_loss"] == pytest.approx(0.0, abs=1e-9)


def test_ep_card_declares_selection_on_test_and_noise():
    text = " ".join(EP.limitations({"dropped_invalid_rows": 0, "ep_eligible": 1}))
    for needle in ("DEPOIS", "viés", "1,2830", "1,2827", "ruído", "prospectiva", "H-D15", "2026-11-25T00:00Z"):
        assert needle in text


# ---- fluxo (champion e módulo falsos; MLflow real e isolado)

def _champ(version="3", sha="a" * 64):
    return SimpleNamespace(version=version, tags={"params_sha256": sha, "model_code_sha256": "c" * 64, "selected_model": "m"})


@pytest.fixture
def flow(tmp_path, monkeypatch):
    fz = tmp_path / "freeze.json"
    fz.write_text(json.dumps({"decision": "H-D15", "cutoff_utc": PR.CUTOFF_UTC, "models": {
        "wp_pregame": {"experiment": "hub-wp-pregame", "champion_version": "3", "params_sha256": "a" * 64, "selected_model": "m"}}}))
    monkeypatch.setattr(PR, "FREEZE_PATH", fz)
    state = {"n": 0, "champ": _champ()}

    def fake_eval(build_id, home, cutoff):
        assert cutoff == pd.Timestamp(PR.CUTOFF_UTC)
        base = {"n": state["n"], "unit": "jogos", "build_id": "b1", "metrics": {}, "reference": {}, "data_fingerprint": None}
        if state["n"]:
            base |= {"metrics": {"log_loss": 0.65, "brier": 0.23}, "reference": {"market.log_loss": 0.62},
                     "data_fingerprint": f"fp{state['n']}"}
        return base
    monkeypatch.setattr(PR, "module_for", lambda key: SimpleNamespace(prospective_eval=fake_eval))
    monkeypatch.setattr(PR, "current_champion", lambda key: state["champ"])
    return state, fz


def _runs():
    hubtrack.configure()
    return MlflowClient().search_runs([hubtrack.experiment("wp-pregame")], filter_string="tags.role = 'prospective'")


def test_no_data_after_cutoff_says_so_without_error_and_writes_nothing(flow, capsys):
    assert cli.main(["prospective", "wp_pregame"]) == 0
    out = capsys.readouterr().out
    assert "sem dados após o corte" in out and "2026-11-25T00:00:00Z" in out
    assert _runs() == []


def test_with_data_logs_prospective_run_once_and_is_idempotent(flow, capsys):
    state, _ = flow
    state["n"] = 5
    assert cli.main(["prospective", "wp_pregame"]) == 0
    runs = _runs()
    assert len(runs) == 1
    r = runs[0]
    assert r.data.tags["role"] == "prospective" and r.info.status == "FINISHED"
    assert r.data.tags["champion_version"] == "3" and r.data.tags["cutoff_utc"] == PR.CUTOFF_UTC
    assert r.data.metrics["n"] == 5 and r.data.metrics["log_loss"] == pytest.approx(0.65)
    assert r.data.metrics["ref.market.log_loss"] == pytest.approx(0.62)
    assert "gravada" in capsys.readouterr().out
    assert cli.main(["prospective", "wp_pregame"]) == 0  # mesmos dados: reutiliza
    assert len(_runs()) == 1 and "REUTILIZADA" in capsys.readouterr().out
    state["n"] = 6  # dados novos: nova execução (avaliação cumulativa)
    assert cli.main(["prospective", "wp_pregame"]) == 0
    assert len(_runs()) == 2


def test_changed_champion_is_refused(flow, capsys):
    state, _ = flow
    state["n"] = 5
    state["champ"] = _champ("4", "b" * 64)
    assert cli.main(["prospective", "wp_pregame"]) == 2
    assert "mudou desde o congelamento" in capsys.readouterr().err and _runs() == []
    state["champ"] = _champ("3", "b" * 64)  # mesma versão, parâmetros diferentes
    assert cli.main(["prospective", "wp_pregame"]) == 2


def test_freeze_writes_current_champion_only_before_cutoff_data(flow, capsys):
    state, fz = flow
    state["champ"] = _champ("7", "d" * 64)
    assert cli.main(["prospective", "wp_pregame", "--freeze"]) == 0
    e = json.loads(fz.read_text())["models"]["wp_pregame"]
    assert (e["champion_version"], e["params_sha256"], e["experiment"]) == ("7", "d" * 64, "hub-wp-pregame")
    assert json.loads(fz.read_text())["cutoff_utc"] == PR.CUTOFF_UTC
    state["n"] = 2  # já há jogo completo >= corte: congelar invalidaria a avaliação
    state["champ"] = _champ("8", "e" * 64)
    assert cli.main(["prospective", "wp_pregame", "--freeze"]) == 2
    assert "prospectivos" in capsys.readouterr().err
    assert json.loads(fz.read_text())["models"]["wp_pregame"]["champion_version"] == "7"


def test_missing_model_entry_asks_for_freeze(flow, capsys):
    state, fz = flow
    d = json.loads(fz.read_text()); d["models"] = {}; fz.write_text(json.dumps(d))
    assert cli.main(["prospective", "wp_pregame"]) == 2
    assert "--freeze" in capsys.readouterr().err
