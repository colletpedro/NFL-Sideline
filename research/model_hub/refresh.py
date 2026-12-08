"""Rotina semanal do hub: aquisição -> build -> integridade -> avaliação prospectiva -> publicação.

    cli.py refresh --out web-ui/public/data/models [--season N] [--skip-acquire] [--check] [--build ID] [--home DIR]

Fail-fast: qualquer etapa que falhe interrompe a rotina e nada é publicado. Ordem:
  1. acquire da temporada atual (pulado com ``--skip-acquire``);
  2. build do feature store;
  3. integridade: champions de ``prospective/freeze.json`` intactos e tabelas congeladas da 4ª descida
     recalculadas idênticas (antes de qualquer publicação);
  4. ``prospective.evaluate`` de cada modelo do freeze (grava no MLflow só se houver dados após o corte);
  5. publicação em ``--out`` (``publish.FILES`` e os ``fourth_games/<ano>.json``).
Relatório JSON em ``<hub_home>/refresh/<UTC>.json`` (nunca dentro de ``--out``).

``--check``: sem acquire, sem build, sem avaliação (que grava no MLflow) e sem escrever em ``--out``; publica num
diretório temporário e mostra quais arquivos mudariam. Nada é gravado em disco fora do temporário.
"""
from __future__ import annotations

import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import publish as PUB
import prospective as PR

STEPS = ("acquire", "build", "integrity", "evaluate", "publish")


class RefreshError(RuntimeError):
    """Falha de uma etapa da rotina (mensagem em português)."""


# ------------------------------------------------------------------ etapas (substituíveis nos testes)

def _acquire(season: int | None, home: Path) -> str:
    import acquire
    seasons = [season] if season else [acquire.current_season()]
    return acquire.acquire(seasons, home)


def _build(acquisition_id, home: Path) -> str:
    import features
    return features.build(None, home)


def _check_champions() -> dict:
    """Todos os champions do freeze.json intactos (versão e params_sha256)."""
    freeze = PR.load_freeze()
    out = {}
    for key in freeze["models"]:
        entry = PR.check_frozen(key, freeze, PR.current_champion(key))
        out[key] = {"champion_version": entry["champion_version"], "params_sha256": entry["params_sha256"]}
    return out


def _check_fourth_tables(build_id, home: Path) -> dict:
    """Tabelas congeladas da 4ª descida recalculadas iguais (``load_frozen_tables`` levanta erro se divergirem)."""
    from models import fourth_decision as FD
    rows, events, bid, _counts = FD.load_inputs(build_id, home)
    fz = FD.load_frozen_tables(events, FD.gain_events(rows), PR.cutoff_for(FD.MODEL_KEY))
    return {"build_id": bid, "through_kickoff_utc": fz["data"]["through_kickoff_utc"]}


def _evaluate(model_key: str, build_id, home: Path) -> dict:
    return PR.evaluate(model_key, build_id, home)


def _payloads(build_id, home: Path) -> dict:
    return PUB.build_payloads(build_id, home)


def _write(payloads: dict, out_dir) -> bool:
    return PUB.write(payloads, out_dir)


# ------------------------------------------------------------------ comparação

def changed_files(payloads: dict, out_dir) -> list[str]:
    """Arquivos de ``out_dir`` que diferem de ``payloads`` (ignorando ``generatedAt``); ausentes contam como mudados."""
    out_dir = Path(out_dir)
    changed = []
    for f in payloads:
        p = out_dir / f
        if not p.exists() or PUB._without_generated(p.read_text()) != json.loads(PUB._dump(payloads[f])):
            changed.append(f)
    if out_dir.exists():  # arquivos que deixam de existir (ex.: layout antigo) também são mudança
        changed += sorted(PUB.existing_files(out_dir) - set(payloads))
    return changed


# ------------------------------------------------------------------ rotina

def _summary_row(res: dict) -> dict:
    metrics = res.get("metrics") or {}
    name = next(iter(metrics), None)
    return {"n": res["n"], "unit": res.get("unit"), "metric": name,
            "value": metrics[name] if name else None, "run_id": res.get("run_id"), "reused": res.get("reused", False)}


def run(out_dir, home: Path, season: int | None = None, skip_acquire: bool = False, check: bool = False,
        build_id: str | None = None, log=print) -> dict:
    """Executa a rotina e devolve o relatório. Ver o docstring do módulo."""
    out_dir, home = Path(out_dir), Path(home)
    report = {"startedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": "check" if check else "refresh",
              "out": str(out_dir), "steps": [], "models": {}}

    def step(name, fn, *a, **kw):
        log(f"[{len(report['steps']) + 1}] {name}")
        try:
            res = fn(*a, **kw)
        except Exception as exc:
            report["steps"].append({"step": name, "status": "failed", "error": str(exc)})
            err = RefreshError(f"etapa '{name}' falhou: {exc}")
            err.report = report  # cmd_refresh grava o relatório parcial
            raise err from exc
        report["steps"].append({"step": name, "status": "ok"})
        return res

    if check or skip_acquire:
        log("aquisição pulada")
        report["steps"].append({"step": "acquire", "status": "skipped"})
    else:
        report["acquisition_id"] = step("acquire", _acquire, season, home)
    if check:
        log("build pulado")
        report["steps"].append({"step": "build", "status": "skipped"})
    else:
        build_id = step("build", _build, report.get("acquisition_id"), home)
    report["build_id"] = build_id

    report["champions"] = step("integrity: champions congelados", _check_champions)
    report["fourth_tables"] = step("integrity: tabelas congeladas da 4ª descida", _check_fourth_tables, build_id, home)
    build_id = build_id or report["fourth_tables"].get("build_id")  # build atual resolvido (modo --check)
    report["build_id"] = build_id

    if check:
        log("avaliação prospectiva pulada (grava no MLflow)")
        report["steps"].append({"step": "evaluate", "status": "skipped"})
    else:
        for key in report["champions"]:
            report["models"][key] = _summary_row(step(f"evaluate {key}", _evaluate, key, build_id, home))

    payloads = step("montar payloads", _payloads, build_id, home)
    idx = payloads["index.json"]
    report["dataThrough"] = idx["dataThrough"]
    report["changed"] = changed_files(payloads, out_dir)
    if check:
        tmp = Path(tempfile.mkdtemp(prefix="hub-refresh-check-"))
        try:
            step("publicar em diretório temporário", _write, payloads, tmp / "models")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        report["published"] = False
    else:
        report["published"] = bool(step("publish", _write, payloads, out_dir))
    return report


def save_report(report: dict, home: Path) -> Path:
    d = Path(home) / "refresh"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n")
    return path


def format_summary(report: dict) -> str:
    dt = report["dataThrough"]
    lines = ["", f"modo: {report['mode']} · build {str(report.get('build_id'))[:12]}",
             f"dados até: {dt['season']} semana {dt['week']} (último jogo {dt['lastGameUtc']})"]
    if report["models"]:
        lines.append("avaliação prospectiva:")
        for key, m in report["models"].items():
            val = f"{m['metric']} = {m['value']:.5f}" if m["metric"] else "sem métrica"
            lines.append(f"  {key:11s} n={m['n']} {m['unit'] or ''} · {val}" if m["n"] else
                         f"  {key:11s} n=0 (sem dados após o corte)")
    else:
        lines.append("avaliação prospectiva: não executada neste modo")
    ch = report["changed"]
    lines.append(f"arquivos que mudam em {report['out']}: " + (", ".join(ch) if ch else "nenhum (só generatedAt)"))
    if report["mode"] == "check":
        lines.append("check: nada foi gravado")
    else:
        lines.append("publicado: " + ("sim, arquivos gravados" if report["published"] else "não, sem mudança"))
    return "\n".join(lines)


def cmd_refresh(args) -> None:
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    try:
        report = run(args.out, home, season=args.season, skip_acquire=args.skip_acquire, check=args.check,
                     build_id=args.build)
    except RefreshError as exc:
        partial = getattr(exc, "report", None)
        if partial is not None and not args.check:
            partial["failed"] = str(exc)
            print(f"relatório parcial: {save_report(partial, home)}", file=__import__("sys").stderr)
        raise
    print(format_summary(report))
    if not args.check:
        print(f"relatório: {save_report(report, home)}")


# ------------------------------------------------------------------ cobertura da semana (antes do refresh)

def week_coverage(home: Path, season: int, week: int | None = None) -> list[dict]:
    """Por jogo do calendário de ``season`` (e ``week``; padrão: a última semana com PBP na aquisição atual), diz se o PBP
    está completo: tem jogadas, o placar final do PBP bate com o do calendário e o relógio chegou a zero."""
    import acquire
    import polars as pl
    home = Path(home)
    man = acquire.resolve_acquisition(None, home)
    files = {k: home / man["seasons"][str(season)][k]["path"] for k in ("schedules", "pbp")}
    pbp = pl.read_parquet(files["pbp"])
    week = week or int(pbp["week"].max())
    sched = pl.read_parquet(files["schedules"]).filter((pl.col("season") == season) & (pl.col("week") == week))
    agg = (pbp.filter(pl.col("week") == week).group_by("game_id")
           .agg(plays=pl.len(), home=pl.col("total_home_score").max(), away=pl.col("total_away_score").max(),
                clock=pl.col("game_seconds_remaining").min()))
    rows = []
    for r in sched.sort("gameday", "gametime").iter_rows(named=True):
        a = agg.filter(pl.col("game_id") == r["game_id"]).to_dicts()
        a = a[0] if a else None
        complete = bool(a) and a["clock"] == 0 and a["home"] == r["home_score"] and a["away"] == r["away_score"]
        rows.append({"game_id": r["game_id"], "kickoff": f"{r['gameday']} {r['gametime']}", "plays": a["plays"] if a else 0,
                     "complete": complete})
    return rows


def cmd_coverage(args) -> None:
    from hubpaths import hub_home
    rows = week_coverage(Path(args.home) if args.home else hub_home(), args.season, args.week)
    for r in rows:
        print(f"{'ok ' if r['complete'] else 'FALTA'} {r['game_id']:18s} {r['kickoff']}  {r['plays']} jogadas")
    missing = [r for r in rows if not r["complete"]]
    print(f"{len(rows) - len(missing)}/{len(rows)} jogos com PBP completo" + ("" if not missing else " - NÃO publique ainda"))
    if missing:
        raise RefreshError("há jogos da semana sem PBP completo")
