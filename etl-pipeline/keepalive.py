"""Consulta leve e somente leitura para manter o projeto Supabase (plano Free) ativo.

O Supabase pausa projetos Free sem atividade de banco em 7 dias. O workflow
`supabase_keepalive.yml` roda este script todo dia, com as mesmas credenciais do
ETL semanal. Ele não escreve nada: abre uma transação READ ONLY, faz algumas
contagens e sai.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import load_metrics

PROJECT_ROOT = Path(__file__).resolve().parent.parent

QUERIES: tuple[tuple[str, str], ...] = (
    ("teams", "SELECT count(*) FROM teams"),
    ("games", "SELECT count(*) FROM games"),
    ("last_ingestion", "SELECT max(started_at) FROM ingestion_runs"),
)


def run(connection_factory=None) -> dict[str, object]:
    factory = connection_factory or (
        lambda: load_metrics.connect(load_metrics._read_db_config(PROJECT_ROOT))
    )
    conn = factory()
    try:
        conn.set_session(readonly=True, autocommit=False)
        results: dict[str, object] = {}
        with conn.cursor() as cur:
            for name, sql in QUERIES:
                cur.execute(sql)
                results[name] = cur.fetchone()[0]
        conn.rollback()
        return results
    finally:
        conn.close()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    try:
        results = run()
    except Exception as exc:  # noqa: BLE001 - só registramos o tipo, sem segredos
        logging.error("Keepalive falhou: %s", type(exc).__name__)
        return 1
    logging.info("Keepalive ok: %s", ", ".join(f"{k}={v}" for k, v in results.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
