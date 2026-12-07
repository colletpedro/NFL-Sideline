"""Avaliação PROSPECTIVA (H-D15): champion CONGELADO avaliado só em jogos com kickoff >= corte.

Regra: o corte (`CUTOFF_UTC`) é fixo e anterior ao primeiro jogo da semana 12 de 2026. Modelo que entrou no hub
depois desse corte tem corte próprio em `MODEL_CUTOFFS` (H-D16: `fg`), gravado na entrada dele no freeze.json; as mesmas
regras valem com esse corte. Nenhum modelo, hiperparâmetro ou
regra pode ser escolhido com dados de kickoff >= corte. O arquivo `prospective/freeze.json` (versionado) guarda, por modelo,
a versão do champion e o `params_sha256` no momento do congelamento; `prospective <modelo>` recusa avaliar se o champion
mudou. O congelamento (`--freeze`) só é aceito enquanto NÃO existe jogo completo com kickoff >= corte nos dados (senão o
champion poderia ter visto dados do período prospectivo).

Cada modelo expõe `prospective_eval(build_id, home, cutoff) -> dict` com `n` (linhas com kickoff >= corte), `unit`,
`metrics`, `reference`, `data_fingerprint`. Com `n == 0` nada é gravado no MLflow ("sem dados após o corte").
Com `n > 0`, grava uma execução `role=prospective` em `hub-<chave>` (idempotente por configuração).

    cli.py prospective ep|ratings|wp_pregame|fg [--freeze] [--build ID] [--home DIR]
"""
from __future__ import annotations

import importlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from mlflow import MlflowClient

import hubtrack

CUTOFF_UTC = "2026-11-25T00:00:00Z"  # H-D15; mudar exige nova decisão (o teste compara com freeze.json)
FREEZE_PATH = Path(__file__).resolve().parent / "prospective" / "freeze.json"
# chave do CLI -> chave do experimento/registro (`hub-<chave>`)
EXPERIMENT_KEYS = {"ep": "ep", "ratings": "ratings", "wp_pregame": "wp-pregame", "fg": "fg", "fourth": "fourth",
                   "wp_ingame": "wp-ingame"}
#: Corte próprio de modelos que entraram no hub depois de H-D15 (H-D16). Antes do 1º kickoff da semana 13 de 2026
#: (`2026-12-04T01:15:00Z`, KC @ LA). Mudar exige nova decisão (o teste compara com freeze.json).
MODEL_CUTOFFS = {"fg": "2026-12-04T00:00:00Z", "fourth": "2026-12-18T00:00:00Z",
                 "wp_ingame": "2026-12-25T00:00:00Z"}  # H-D19: antes do 1º kickoff da semana 16 (2026-12-25T01:15Z)
SELECTION_RULE = "prospectiva H-D15: champion congelado; nada selecionado com dados de kickoff >= corte"


class ProspectiveError(RuntimeError):
    """Violação da regra prospectiva (mensagem em português)."""


def cutoff_for(model_key: str) -> str:
    """Corte do modelo: o próprio (`MODEL_CUTOFFS`, H-D16) ou o global de H-D15."""
    return MODEL_CUTOFFS.get(model_key, CUTOFF_UTC)


def cutoff_ts(model_key: str | None = None) -> pd.Timestamp:
    return pd.Timestamp(CUTOFF_UTC if model_key is None else cutoff_for(model_key))


def after_cutoff(kickoff, cutoff=None) -> "pd.Series":
    """Máscara booleana: kickoff >= corte (inclusive). Kickoff nulo fica de fora."""
    k = pd.to_datetime(pd.Series(kickoff).reset_index(drop=True), utc=True)
    return (k >= pd.Timestamp(CUTOFF_UTC if cutoff is None else cutoff)).fillna(False)


def load_freeze(path=None) -> dict:
    path = Path(path) if path else FREEZE_PATH
    if not path.exists():
        raise ProspectiveError(f"freeze.json ausente em {path}")
    fz = json.loads(path.read_text())
    if fz.get("cutoff_utc") != CUTOFF_UTC:
        raise ProspectiveError(f"corte do freeze.json ({fz.get('cutoff_utc')!r}) difere do fixado em H-D15 ({CUTOFF_UTC!r})")
    return fz


def current_champion(model_key: str):
    """(versão do modelo registrado `hub-<chave>@champion`)."""
    hubtrack.configure()
    name = hubtrack.experiment_name(EXPERIMENT_KEYS[model_key])
    try:
        return MlflowClient().get_model_version_by_alias(name, "champion")
    except Exception as exc:
        raise ProspectiveError(f"{name}@champion inexistente: {exc}") from exc


def check_frozen(model_key: str, freeze: dict, mv) -> dict:
    """Confere que o champion atual é exatamente o congelado (versão e params_sha256). Devolve a entrada do modelo."""
    entry = freeze.get("models", {}).get(model_key)
    if not entry:
        raise ProspectiveError(f"freeze.json sem entrada para {model_key!r}: rode `prospective {model_key} --freeze`")
    if entry.get("cutoff_utc", CUTOFF_UTC) != cutoff_for(model_key):
        raise ProspectiveError(f"corte de {model_key} no freeze.json ({entry.get('cutoff_utc', CUTOFF_UTC)!r}) difere do "
                               f"fixado ({cutoff_for(model_key)!r})")
    got = {"champion_version": str(mv.version), "params_sha256": mv.tags.get("params_sha256")}
    want = {k: entry[k] for k in got}
    if got != want:
        raise ProspectiveError(
            f"o champion de {model_key} mudou desde o congelamento: congelado {want}, atual {got}. A avaliação "
            "prospectiva só vale para o champion congelado (H-D15); regrave o freeze ANTES de haver dados >= corte")
    return entry


def module_for(model_key: str):
    from models import MODELS
    return importlib.import_module(MODELS[model_key])


def freeze_model(model_key: str, build_id, home, path=None) -> dict:
    """Grava no freeze.json o champion atual de `model_key`. Recusa se já houver dado completo com kickoff >= corte."""
    path = Path(path) if path else FREEZE_PATH
    cut = cutoff_for(model_key)
    res = module_for(model_key).prospective_eval(build_id, home, cutoff_ts(model_key))
    if res["n"] > 0:
        raise ProspectiveError(f"já existem {res['n']} {res['unit']} com kickoff >= {cut}: o champion pode ter visto "
                               "dados prospectivos; congelar agora invalidaria a avaliação (H-D15)")
    mv = current_champion(model_key)
    fz = json.loads(path.read_text()) if path.exists() else {"decision": "H-D15", "cutoff_utc": CUTOFF_UTC, "models": {}}
    if fz.get("cutoff_utc") != CUTOFF_UTC:
        raise ProspectiveError("o corte do freeze.json difere do fixado em H-D15")
    fz["models"][model_key] = {"experiment": hubtrack.experiment_name(EXPERIMENT_KEYS[model_key]),
                               "champion_version": str(mv.version), "params_sha256": mv.tags.get("params_sha256"),
                               "selected_model": mv.tags.get("selected_model")}
    if cut != CUTOFF_UTC:
        fz["models"][model_key]["cutoff_utc"] = cut
    fz["status"] = f"congelado em {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} (último modelo: {model_key})"
    path.write_text(json.dumps(fz, indent=2, sort_keys=True) + "\n")
    return fz["models"][model_key]


def evaluate(model_key: str, build_id=None, home=None, freeze_path=None) -> dict:
    """Avalia o champion congelado em jogos com kickoff >= corte e grava no MLflow se houver dados.
    Devolve {"n", "unit", "metrics", "reference", "run_id", "reused", ...}; com n == 0 não grava nada."""
    freeze = load_freeze(freeze_path)
    mv = current_champion(model_key)
    entry = check_frozen(model_key, freeze, mv)
    cut = cutoff_for(model_key)
    res = module_for(model_key).prospective_eval(build_id, home, cutoff_ts(model_key))
    res = {**res, "model_key": model_key, "cutoff_utc": cut, "champion_version": entry["champion_version"]}
    if res["n"] == 0:
        res.update(run_id=None, reused=False)
        return res
    exp_key = EXPERIMENT_KEYS[model_key]
    config = {"cutoff_utc": cut, "entry": entry, "data_fingerprint": res["data_fingerprint"], "n": res["n"]}
    config_sha = hubtrack.sha256_json(config)
    exp_id = hubtrack.experiment(exp_key)
    found = MlflowClient().search_runs(
        [exp_id], filter_string=f"tags.role = 'prospective' and tags.config_sha256 = '{config_sha}' "
                                "and attributes.status = 'FINISHED'", max_results=1)
    if found:
        res.update(run_id=found[0].info.run_id, reused=True)
        return res
    tags = hubtrack.build_tags(exp_key, "prospective", mv.tags.get("model_code_sha256", "unknown"),
                               res.get("build_id", build_id or "unknown"), config_sha, SELECTION_RULE, 0,
                               champion_version=entry["champion_version"], params_sha256=entry["params_sha256"],
                               selected_model=entry["selected_model"], cutoff_utc=cut)
    run_id = hubtrack.start_run(exp_key, tags, run_name=f"hub-{exp_key} · prospectiva ≥ {cut[:10]} (n={res['n']})")
    try:
        hubtrack.log_params(run_id, {"cutoff_utc": cut, "champion_version": entry["champion_version"],
                                     "unit": res["unit"]})
        hubtrack.log_metrics(run_id, {"n": res["n"], **res["metrics"], **{f"ref.{k}": v for k, v in res["reference"].items()}})
        hubtrack.log_json(run_id, {k: v for k, v in res.items()}, "prospective.json")
        hubtrack.finish_run(run_id)
    except BaseException:
        hubtrack.finish_run(run_id, "FAILED")
        raise
    res.update(run_id=run_id, reused=False)
    return res


def cmd_prospective(args) -> None:
    from hubpaths import hub_home
    home = Path(args.home) if args.home else hub_home()
    if args.freeze:
        e = freeze_model(args.model, args.build, home)
        print(f"congelado {args.model}: champion v{e['champion_version']} ({e['selected_model']}), "
              f"params_sha256 {e['params_sha256'][:12]}; corte {cutoff_for(args.model)}")
        return
    res = evaluate(args.model, args.build, home)
    if res["n"] == 0:
        print(f"sem dados após o corte ({res['cutoff_utc']}): 0 {res['unit']} com kickoff >= corte; champion v{res['champion_version']} "
              "congelado e intacto, nada gravado")
        return
    print(f"prospectiva {args.model}: n={res['n']} {res['unit']} (champion v{res['champion_version']}) "
          f"{'REUTILIZADA' if res['reused'] else 'gravada'} em {res['run_id']}")
    for k, v in {**res["metrics"], **{f"ref.{k}": v for k, v in res["reference"].items()}}.items():
        print(f"  {k} = {v:.5f}")
