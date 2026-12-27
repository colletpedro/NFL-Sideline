"""Persistência explícita do ciclo de vida de uma execução sazonal do ETL."""

from __future__ import annotations

import re
from typing import Final

from psycopg2.extensions import connection as PgConnection

RUNNING: Final = "RUNNING"
SUCCEEDED: Final = "SUCCEEDED"
FAILED: Final = "FAILED"
MAX_ERROR_MESSAGE_LENGTH: Final = 1_000

START_RUN_SQL = """
INSERT INTO ingestion_runs
    (season, week, status, rows_pbp, rows_games, error_message, started_at, finished_at)
VALUES (%s, NULL, %s, NULL, NULL, NULL, now(), NULL)
RETURNING id;
"""

SUCCEED_RUN_SQL = """
UPDATE ingestion_runs
SET status = %s,
    rows_pbp = %s,
    rows_games = %s,
    error_message = NULL,
    finished_at = now()
WHERE id = %s;
"""

FAIL_RUN_SQL = """
UPDATE ingestion_runs
SET status = %s,
    rows_pbp = %s,
    rows_games = %s,
    error_message = %s,
    finished_at = now()
WHERE id = %s;
"""

# --- Limpeza de segredos -----------------------------------------------------
# Regra geral: na dúvida, esconder. Os limites {0,64} evitam lentidão em textos longos.

_FLAGS = re.IGNORECASE | re.VERBOSE

# "scheme://" e o resto do trecho sem espaços, até outra URL ou outro campo de um JSON.
_URL = re.compile(
    r"""(?P<scheme>(?:https?|\w?)://)(?P<rest>
        (?:(?![,;|][a-z][a-z0-9+.-]*://|["'`][)\]}]*[,:]["'`][\w.-]{1,64}["'`])\S)+)""",
    _FLAGS,
)
_SCHEME = re.compile(r"((?:https?|\w)?://)", re.I)
_USER = re.compile(r"[^\s/:]*(?=:)")
_PORT = re.compile(r""":\d{1,5}(?=/|\?[\w.-]+=|[,;|.)\]}>"'`\\]*$)""")
_AT_FULL_HOST = re.compile(r"(?<!/)@(?=(?:[\w.-]+|\[[0-9a-f:.]+\])(?:/|:\d))", re.I)

# Provedores e tipos de chave conhecidos. Outros nomes "<algo>_key" costumam ser dados
# (game_key, source_key); em maiúsculas, como em variável de ambiente, também são segredo.
_SECRET_KEY = r"""
    (?:api|access|secret|private|ssh|hmac|encryption|signing|auth|master|shared|service|role|anon
      |publishable|client|webhook|supabase|gemini|openai|anthropic|google|aws|stripe|(?<![a-z])app)
    [_\ .-]?keys?
  | (?-i:(?<=[A-Z0-9]_)KEYS?)
"""
# "pass" também é coluna de jogadas: número, booleano ou texto corrido ficam.
_PASS = r"""
    (?: (?<![\w-])pass(?=\\*["'`]|\s*=)
      | (?:(?<=[a-z0-9][_.-])pass|(?<=[a-z])(?-i:Pass))(?:(?-i:_[A-Z0-9_]{1,64}))? )
    (?![\\"'`\])]*\s*[:=]\s*["']?(?:-?\d{1,3}(?:\.\d+)?|true|false|null|none|nan)(?!\w))
"""
_NAME = rf"""
    (?:(?: pass(?:word|wd|phrase|code) | pwd | senha | secret(?!ar) | token(?!s) | jwt
         | connection[_\ .-]?string | supabase[_.-]db[_.-](?:url|user)
         | (?<!invalid\ )credential | {_SECRET_KEY} )
       (?!s?[_.-]?(?:count|type|expir|len|limit|usage|name|missing|encryption|field|col|min_|max_))
       [\w.-]{{0,64}}
     | {_PASS} | (?<![a-z0-9])ps?w | (?<![\w-])(?:auth|sig|signature)(?=\s*=) | x-amz-signature )
"""
_SEPARATOR = r"""
    \\*["'`]?[\])]?\s*(?::=|=>|==|[:=])
    (?!\s+(?:host|hostaddr|port|dbname|database|user|sslmode|table|schema)\s*=)\s*
"""

# Fim de um valor: outro campo secreto colado nele, ou pontuação e depois espaço, fim da mensagem
# ou vírgula com outro campo.
_NEXT_SECRET = rf"(?={_NAME}{_SEPARATOR})"
_CLOSERS = r"""[)\]}>.:"'`\\]{0,16}"""
_NEXT_JSON = r"""\s|$|[\[({\\]*["'`][\w.-]{1,64}\\*["'`][\])]?\s*[:=,)\]}]"""
_END = rf"(?:{_NEXT_SECRET}|(?={_CLOSERS}(?:\s|$|[,;](?:{_NEXT_JSON}|[\w.-]{{1,64}}\s*[:=]))))"
_END_IN_QUERY = (
    rf"(?:{_NEXT_SECRET}"
    rf"|(?={_CLOSERS}(?:\s|$|[,;](?:{_NEXT_JSON})|&[a-z_][\w.%\[\]-]{{0,63}}=)))"
)
_CLOSING = r"""(?=[\s,;:.)\]}>&\\"'`]|$)"""
# Entre aspas (simples ou escapadas); sem fechamento, o resto da mensagem é segredo.
_QUOTED = rf"""
    (?:[\w.-]{{1,64}}=)?[bruf]{{0,2}}
    (?: (?P<q>["'`]) (?:\\(?:.|$)|(?P=q){{2}}|(?!(?P=q){_CLOSING})[^\\])* (?:(?P=q)|$)
      | (?P<e>\\{{1,16}}["'`]) (?:(?!(?<!\\)(?P=e){_CLOSING}).)* (?:(?P=e)|$) )
"""
_GROUP = r"""
    \w{0,64}[\[({] (?: [^\s\[\](){}"'`]*
      | (?:[\s,:\[({]*[bruf]{0,2}(?:'[^']*'|"[^"]*"))+ ) \s*[\])}]+
"""
_VALUE = rf"(?!\[REDACTED\])(?=\S)(?:{_GROUP}|{_QUOTED})?\S*?"

_SECRET_PATTERNS = (
    # ?token=..., &client_secret=...
    rf"(?P<key>[?&](?:[\w.%\[\]-]{{0,64}}?{_NAME}|key){_SEPARATOR}){_VALUE}{_END_IN_QUERY}",
    # Authorization: Bearer ...; de um esquema desconhecido, escondemos as duas palavras.
    rf"""(?P<key>authorization{_SEPARATOR}
        (?:(?:bearer|basic|token|apikey|digest|negotiate|oauth)\s+(?!\w+=\w))?)
        (?:[a-z]+\s+(?=[^\s=]+(?:\s|$)))?{_VALUE}{_END}""",
    # PGPASSWORD=..., "password": "...", password='...'
    rf"(?P<key>{_NAME}{_SEPARATOR}(?:bearer\s+)?){_VALUE}{_END}",
    # --password ...
    rf"(?P<key>--[\w-]{{0,64}}?(?:password|passwd|pwd|pass|token|secret|key)\s+)(?!-){_VALUE}{_END}",
    r"(?P<key>(?<!\w)bearer\s+)(?=[^\s\d]{0,200}\d|\S{20})\S+",
    # Formatos conhecidos, mesmo sem nome ao lado: AWS, Anthropic/OpenAI, GitHub, Google e JWT.
    r"""(?P<key>)(?<![\w-])(?:(?:AKIA|ASIA)[0-9A-Z]{12,}|sk-[\w-]{16,}|gh[a-z]_\w{20,}
        |github_pat_\w{20,}|AIza[\w-]{30,}|eyJ[\w-]{8,}\.[\w.-]+)""",
)
_SECRET_FIELD = re.compile(_NAME + _SEPARATOR, _FLAGS)
_SECRETS = tuple(re.compile(pattern, _FLAGS) for pattern in _SECRET_PATTERNS)


def _mask_credentials(scheme: str, rest: str) -> str:
    """Troca "usuario:senha@" (ou "token@" em http) por "***:***@" e preserva o host."""
    is_http = scheme.lower().startswith("http")
    # Um "@" que vem depois de outro campo secreto (https://u:s@h;token=a@b) é do valor dele.
    field = _SECRET_FIELD.search(rest, rest.find("@") + 1) if "@" in rest else None
    end = field.start() if field else len(rest)
    if user := _USER.match(rest):
        # A senha pode ter "@": vale o último seguido de um host completo, ou o último de todos.
        full_hosts = [at.start() for at in _AT_FULL_HOST.finditer(rest, user.end(), end)]
        at = full_hosts[-1] if full_hosts else rest.rfind("@", user.end(), end)
        # host:5432/a@b não é senha; usuario:123/abc@host/db é.
        clear_host = user[0] == "localhost" or (is_http and "." in user[0])
        if _PORT.match(rest, user.end()) and (clear_host or not full_hosts):
            at = -1
    else:
        at = re.split(r"[/?#]", rest[:end], maxsplit=1)[0].rfind("@") if is_http else -1
    return f"{scheme}***:***{rest[at:]}" if at >= 0 else scheme + rest


def _mask_url(url: re.Match[str]) -> str:
    """Limpa o trecho inteiro, cuja senha pode ter "://", e depois cada URL colada nele."""
    masked = _mask_credentials(url["scheme"], url["rest"])
    before, *urls = _SCHEME.split(masked)
    return before + "".join(map(_mask_credentials, urls[::2], urls[1::2]))


def sanitize_error_message(stage: str, exc: BaseException) -> str:
    """Produz mensagem de auditoria sem quebras, credenciais ou payloads extensos."""
    message = " ".join(str(exc).splitlines()).strip()
    message = _URL.sub(_mask_url, message)
    for secret in _SECRETS:
        message = secret.sub(r"\g<key>[REDACTED]", message)
    sanitized = f"stage={stage} exception={type(exc).__name__}:"
    if message:
        sanitized += f" {message}"
    return sanitized[:MAX_ERROR_MESSAGE_LENGTH]


def start_run(conn: PgConnection, season: int) -> int:
    """Insere RUNNING com timestamp do banco e commita antes do pipeline."""
    try:
        with conn.cursor() as cursor:
            cursor.execute(START_RUN_SQL, (season, RUNNING))
            row = cursor.fetchone()
        if not row:
            raise RuntimeError("INSERT de ingestion_runs não retornou id")
        run_id = int(row[0])
        conn.commit()
        return run_id
    except Exception:
        conn.rollback()
        raise


def finish_run_succeeded(
    conn: PgConnection,
    run_id: int,
    *,
    rows_pbp: int,
    rows_games: int,
) -> None:
    """Fecha a execução com SUCCEEDED e contagens finais."""
    try:
        with conn.cursor() as cursor:
            cursor.execute(SUCCEED_RUN_SQL, (SUCCEEDED, rows_pbp, rows_games, run_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def finish_run_failed(
    conn: PgConnection,
    run_id: int,
    *,
    rows_pbp: int,
    rows_games: int,
    error_message: str,
) -> None:
    """Faz rollback da etapa e fecha a execução com FAILED."""
    conn.rollback()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                FAIL_RUN_SQL,
                (FAILED, rows_pbp, rows_games, error_message, run_id),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# Nomes curtos mantidos como aliases internos convenientes.
succeed_run = finish_run_succeeded


def fail_run(
    conn: PgConnection,
    run_id: int,
    *,
    stage: str,
    error: BaseException,
    rows_pbp: int,
    rows_games: int,
) -> None:
    finish_run_failed(
        conn,
        run_id,
        rows_pbp=rows_pbp,
        rows_games=rows_games,
        error_message=sanitize_error_message(stage, error),
    )
