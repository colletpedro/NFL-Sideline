"""Rotina semanal `refresh`: ordem das etapas, fail-fast, --check, --skip-acquire e relatório (tudo offline)."""
import json

import pytest

import cli
import publish as PUB
import refresh as R

KEYS = ("wp_pregame", "ratings", "ep", "fg", "fourth")


def _payloads(tag="a"):
    out = {f: {"contract": "model-hub", "tag": tag, "file": f} for f in PUB.FILES}
    out["index.json"]["dataThrough"] = {"season": 2026, "week": 13, "lastGameUtc": "2026-12-01T01:15:00Z"}
    return out


class Calls(list):
    state: dict


@pytest.fixture
def calls(monkeypatch):
    log = Calls()
    state = {"payload_tag": "a"}

    def rec(name, ret=None):
        def fn(*a, **k):
            log.append(name)
            return ret
        return fn

    monkeypatch.setattr(R, "_acquire", rec("acquire", "acq1"))
    monkeypatch.setattr(R, "_build", rec("build", "b" * 64))
    monkeypatch.setattr(R, "_check_champions", rec("champions", {k: {"champion_version": "1", "params_sha256": "x"} for k in KEYS}))
    monkeypatch.setattr(R, "_check_fourth_tables", rec("tables", {"build_id": "b", "through_kickoff_utc": "t"}))

    def ev(key, build_id, home):
        log.append(f"evaluate:{key}")
        return {"n": 3, "unit": "games", "metrics": {"logLoss": 0.5}, "run_id": "r", "reused": False}
    monkeypatch.setattr(R, "_evaluate", ev)
    monkeypatch.setattr(R, "_payloads", lambda b, h: (log.append("payloads"), _payloads(state["payload_tag"]))[1])

    real_write = PUB.write

    def wr(payloads, out):
        log.append("write")
        return real_write(payloads, out)
    monkeypatch.setattr(R, "_write", wr)
    log.state = state
    return log


def test_order_of_steps(calls, tmp_path):
    rep = R.run(tmp_path / "out", tmp_path / "home", log=lambda *_: None)
    assert calls == ["acquire", "build", "champions", "tables", *[f"evaluate:{k}" for k in KEYS], "payloads", "write"]
    assert rep["published"] is True and sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(PUB.FILES)
    assert rep["models"]["ep"]["n"] == 3 and rep["dataThrough"]["week"] == 13


def test_skip_acquire(calls, tmp_path):
    R.run(tmp_path / "out", tmp_path / "home", skip_acquire=True, log=lambda *_: None)
    assert "acquire" not in calls and calls[0] == "build"


def test_failfast_frozen_check_blocks_publish(calls, tmp_path, monkeypatch):
    def boom():
        calls.append("champions")
        raise RuntimeError("o champion de ep mudou")
    monkeypatch.setattr(R, "_check_champions", boom)
    with pytest.raises(R.RefreshError, match="champions"):
        R.run(tmp_path / "out", tmp_path / "home", log=lambda *_: None)
    assert calls == ["acquire", "build", "champions"] and not (tmp_path / "out").exists()


def test_failfast_fourth_tables_blocks_publish(calls, tmp_path, monkeypatch):
    def boom(*a):
        raise RuntimeError("tabelas divergem")
    monkeypatch.setattr(R, "_check_fourth_tables", boom)
    with pytest.raises(R.RefreshError, match="tabelas"):
        R.run(tmp_path / "out", tmp_path / "home", log=lambda *_: None)
    assert "payloads" not in calls and "write" not in calls and not (tmp_path / "out").exists()


def test_failfast_acquire_stops_everything(calls, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "_acquire", lambda *a: (_ for _ in ()).throw(OSError("rede")))
    with pytest.raises(R.RefreshError, match="acquire"):
        R.run(tmp_path / "out", tmp_path / "home", log=lambda *_: None)
    assert calls == []


def test_check_does_not_write_out_and_reports_changes(calls, tmp_path):
    out = tmp_path / "out"
    R.run(out, tmp_path / "home", skip_acquire=True, log=lambda *_: None)
    before = {p.name: p.read_text() for p in out.iterdir()}
    calls.clear()
    calls.state["payload_tag"] = "b"
    rep = R.run(out, tmp_path / "home", check=True, log=lambda *_: None)
    assert {p.name: p.read_text() for p in out.iterdir()} == before
    assert rep["published"] is False and sorted(rep["changed"]) == sorted(PUB.FILES)
    assert not any(c in calls for c in ("acquire", "build")) and not any(c.startswith("evaluate") for c in calls)
    assert not (tmp_path / "home").exists() or not (tmp_path / "home" / "refresh").exists()


def test_check_without_changes_and_missing_out(calls, tmp_path):
    out = tmp_path / "out"
    R.run(out, tmp_path / "home", log=lambda *_: None)
    assert R.run(out, tmp_path / "home", check=True, log=lambda *_: None)["changed"] == []
    assert len(R.run(tmp_path / "nova", tmp_path / "home", check=True, log=lambda *_: None)["changed"]) == len(PUB.FILES)
    assert not (tmp_path / "nova").exists()


def test_report_saved_outside_out(calls, tmp_path, capsys):
    out, home = tmp_path / "out", tmp_path / "home"
    assert cli.main(["refresh", "--out", str(out), "--home", str(home), "--skip-acquire"]) == 0
    files = list((home / "refresh").glob("*.json"))
    assert len(files) == 1
    rep = json.loads(files[0].read_text())
    assert rep["mode"] == "refresh" and rep["published"] is True and set(rep["models"]) == set(KEYS)
    assert sorted(p.name for p in out.iterdir()) == sorted(PUB.FILES)
    text = capsys.readouterr().out
    assert "dados até: 2026 semana 13" in text and "relatório:" in text and "acquire" not in calls


def test_cli_check_writes_no_report(calls, tmp_path, capsys):
    out, home = tmp_path / "out", tmp_path / "home"
    assert cli.main(["refresh", "--check", "--out", str(out), "--home", str(home)]) == 0
    assert not out.exists() and not (home / "refresh").exists()
    assert "check: nada foi gravado" in capsys.readouterr().out


def test_cli_failure_exit_2(calls, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(R, "_check_champions", lambda: (_ for _ in ()).throw(RuntimeError("mudou")))
    assert cli.main(["refresh", "--out", str(tmp_path / "o"), "--home", str(tmp_path), "--skip-acquire"]) == 2
    assert "erro:" in capsys.readouterr().err and not (tmp_path / "o").exists()


def test_failure_saves_a_partial_report(calls, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(R, "_payloads", lambda b, h: (_ for _ in ()).throw(RuntimeError("não casa")))
    args = type("A", (), {"home": str(tmp_path / "home"), "out": str(tmp_path / "out"), "season": None,
                          "skip_acquire": True, "check": False, "build": None})()
    with pytest.raises(R.RefreshError, match="montar payloads"):
        R.cmd_refresh(args)
    saved = list((tmp_path / "home" / "refresh").glob("*.json"))
    assert len(saved) == 1 and "relatório parcial" in capsys.readouterr().err
    rep = json.loads(saved[0].read_text())
    assert "montar payloads" in rep["failed"] and rep["steps"][-1] == {"step": "montar payloads", "status": "failed", "error": "não casa"}
    assert set(rep["models"]) == set(KEYS)
