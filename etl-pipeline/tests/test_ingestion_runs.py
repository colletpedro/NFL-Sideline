from __future__ import annotations

import random
import re
import time

import pytest

from nfl_sideline_etl import ingestion_runs


class RecordingCursor:
    def __init__(self, connection: "RecordingConnection") -> None:
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql: str, params: tuple[object, ...]) -> None:
        self.connection.executed.append((sql, params))
        if self.connection.fail_execute:
            raise RuntimeError("status write failed")

    def fetchone(self) -> tuple[int]:
        return (self.connection.run_id,)


class RecordingConnection:
    def __init__(self, *, run_id: int = 41, fail_execute: bool = False) -> None:
        self.run_id = run_id
        self.fail_execute = fail_execute
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self) -> RecordingCursor:
        return RecordingCursor(self)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def test_start_run_records_running_with_database_timestamp_and_parameters() -> None:
    conn = RecordingConnection(run_id=77)
    assert ingestion_runs.start_run(conn, 2025) == 77
    sql, params = conn.executed[0]
    assert params == (2025, "RUNNING")
    assert "%s" in sql
    assert "VALUES (%s, NULL, %s" in " ".join(sql.split())
    assert "now()" in sql
    assert conn.commits == 1


def test_finish_run_succeeded_records_counts_timestamp_and_null_error() -> None:
    conn = RecordingConnection()
    ingestion_runs.finish_run_succeeded(conn, 41, rows_pbp=123, rows_games=18)
    sql, params = conn.executed[0]
    assert params == ("SUCCEEDED", 123, 18, 41)
    assert "error_message = NULL" in sql
    assert "finished_at = now()" in sql
    assert conn.commits == 1


def test_finish_run_failed_rolls_back_stage_then_records_failure() -> None:
    conn = RecordingConnection()
    ingestion_runs.finish_run_failed(
        conn,
        41,
        rows_pbp=9,
        rows_games=2,
        error_message="stage=metrics exception=ValueError: bad data",
    )
    _, params = conn.executed[0]
    assert params == (
        "FAILED",
        9,
        2,
        "stage=metrics exception=ValueError: bad data",
        41,
    )
    assert conn.rollbacks == 1
    assert conn.commits == 1


def test_failed_status_write_rolls_back_and_raises() -> None:
    conn = RecordingConnection(fail_execute=True)
    with pytest.raises(RuntimeError, match="status write failed"):
        ingestion_runs.finish_run_failed(
            conn,
            41,
            rows_pbp=0,
            rows_games=0,
            error_message="safe",
        )
    assert conn.rollbacks == 2


def test_error_sanitization_redacts_credentials_and_removes_newlines() -> None:
    url_secret = "super-" + "secret"
    password = "hunter" + "2"
    token = "a" + "bc"
    api_key = "qwert" + "y"
    url_token = "url-" + "secret"
    database_url = "postgresql" + "://admin:" + url_secret + "@localhost/db"
    error = RuntimeError(
        f"failed {database_url}\n"
        f"password={password} token={token} API_KEY={api_key} "
        "SUPABASE_DB_USER=postgres SUPABASE_DB_URL=jdbc:postgresql://localhost/db "
        f"https://example.test/path?token={url_token}&ok=1"
    )
    message = ingestion_runs.sanitize_error_message("games_market", error)
    assert message.startswith("stage=games_market exception=RuntimeError:")
    assert "\n" not in message
    for secret in (
        url_secret, password, token, api_key, url_token, "SUPABASE_DB_USER=postgres",
        "SUPABASE_DB_URL=jdbc:postgresql://localhost/db",
    ):
        assert secret not in message
    assert "[REDACTED]" in message


def test_error_sanitization_is_limited_to_one_thousand_characters() -> None:
    message = ingestion_runs.sanitize_error_message("metrics", ValueError("x" * 2_000))
    assert len(message) == ingestion_runs.MAX_ERROR_MESSAGE_LENGTH == 1_000


# Segredos inventados, montados em partes para não parecerem credenciais reais.
HEAD = "abc"
TAIL = "123"
SECRET = HEAD + TAIL
PG = "postgresql" + "://"
HTTPS = "https" + "://"
MASK = "[REDACTED]"
PREFIX = "stage=metrics exception=RuntimeError: "


def sanitize(text: str) -> str:
    message = ingestion_runs.sanitize_error_message("metrics", RuntimeError(text))
    assert message.startswith(PREFIX)
    return message.removeprefix(PREFIX)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"PGPASSWORD={SECRET}", f"PGPASSWORD={MASK}"),
        (f"AWS_SESSION_TOKEN={SECRET}", f"AWS_SESSION_TOKEN={MASK}"),
        (f'{{"password": "{SECRET}"}}', f'{{"password": {MASK}}}'),
        (f"{PG}admin:ab@c123@localhost/db", f"{PG}***:***@localhost/db"),
        (f"password='{HEAD} {TAIL}'", f"password={MASK}"),
    ],
)
def test_error_sanitization_redacts_reported_leaks(text: str, expected: str) -> None:
    assert sanitize(text) == expected
    assert sanitize(f"antes {text} depois") == f"antes {expected} depois"


@pytest.mark.parametrize(
    "key",
    [
        "PGPASSWORD", "DB_PASSWORD", "SUPABASE_DB_PASSWORD", "MYSQL_PWD", "DB_PASS",
        "db.password", "password_prod", "PASSWORD2", "dbPassword", "passwordHash",
        "passphrase", "senha", "senha_do_banco","AWS_SESSION_TOKEN",
        "GITHUB_TOKEN", "access_token", "refreshToken", "id-token", "TOKEN_PROD",
        "CLIENT_SECRET", "clientSecret", "SECRET_KEY", "GEMINI_API_KEY", "x-api-key",
        "apiKey", "api key", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
        "SUPABASE_SERVICE_ROLE_KEY", "private_key", "ENCRYPTION_KEY", "connection string",
        "SUPABASE_DB_URL", "SUPABASE_DB_USER", "DB_CREDENTIALS",
    ],
)
@pytest.mark.parametrize(
    "template",
    [
        "{key}={secret}", "{key} = {secret}", "{key}: {secret}", "'{key}': '{secret}'",
        '"{key}":"{secret}"', '"{key}" : "{secret}"', "{key}='{secret}'",
        '{key} => "{secret}"', "{key}=b'{secret}'", "environ['{key}'] = '{secret}'",
        r'{{\"{key}\": \"{secret}\"}}',
    ],
)
def test_error_sanitization_redacts_key_and_quote_variations(key: str, template: str) -> None:
    for name in {key, key.upper(), key.lower()}:
        text = template.format(key=name, secret=SECRET)
        message = sanitize(f"antes {text} table=games")
        assert HEAD not in message and TAIL not in message
        assert name in message
        assert message.startswith("antes ") and message.endswith(" table=games")


@pytest.mark.parametrize(
    "value",
    [
        r'"abc\" 123"', r"'abc\' 123'", "'abc'' 123'", "'abc, 123'", '"abc; 123"',
        "\"abc' 123\"", "'abc\" 123'", "'abc'x 123'", r'"abc\\"', r'\"abc\\\" 123\"',
        "abc,123", "abc;123", "abc&123", "abc'123", "abc@123", "abc:123", "abc=123",
        "['abc x', 'x 123']", "SecretStr('abc 123')", "'abc\n123'", "Bearer abc123",
    ],
)
def test_error_sanitization_redacts_entire_value(value: str) -> None:
    assert SECRET not in value or value.startswith("Bearer")
    message = sanitize(f"antes token={value} host=localhost dbname=nfl")
    assert "abc" not in message and "123" not in message
    assert message.endswith(f"{MASK} host=localhost dbname=nfl")


def test_error_sanitization_redacts_rest_of_message_when_quote_never_closes() -> None:
    assert sanitize("em games password='abc 123 x") == f"em games password={MASK}"


def test_error_sanitization_redacts_nested_quoted_value() -> None:
    message = sanitize("connection string=password='abc 123' table=games")
    assert message == f"connection string={MASK} table=games"


@pytest.mark.parametrize(
    ("credentials", "suffix"),
    [
        ("admin:abc123", "localhost:5432/nfl"),
        ("admin:ab@c@123", "localhost/nfl"),
        ("admin:abc:123", "localhost/nfl"),
        ("admin:abc/123", "localhost/nfl"),
        ("admin:abc@x/123", "db/nfl"),
        ("admin:123/abc", "localhost/nfl"),
        ("admin:abc?123#x", "localhost/nfl"),
        (":abc123", "localhost:6379/0"),
        ("admin@corp:abc123", "localhost/nfl"),
        ("postgres.ref:123/abc", "aws.pooler.test:5432/postgres"),
        ("admin:abc123", "db:5432/nfl?email=a@b.test"),
        ("admin:abc123", "h1.test:5432,h2.test:5432/nfl"),
    ],
)
def test_error_sanitization_redacts_url_password_and_keeps_host(
    credentials: str, suffix: str
) -> None:
    message = sanitize(f'falha em "{PG}{credentials}@{suffix}", table=games')
    assert message == f'falha em "{PG}***:***@{suffix}", table=games'


def test_error_sanitization_handles_neighbouring_and_http_urls() -> None:
    assert sanitize(f"{PG}a:{SECRET}@h1/x,{PG}b:{SECRET}@h2/y") == (
        f"{PG}***:***@h1/x,{PG}***:***@h2/y"
    )
    assert sanitize(f"{HTTPS}{SECRET}@git.test/repo") == f"{HTTPS}***:***@git.test/repo"
    assert sanitize(f"{HTTPS}u:{SECRET}@npm.test/@scope/pkg") == (
        f"{HTTPS}***:***@npm.test/@scope/pkg"
    )


@pytest.mark.parametrize(
    "name", ["token", "access_token", "db_password", "client_secret", "apikey", "key",
             "X-Amz-Security-Token", "X-Amz-Signature", "X-Amz-Credential"],
)
def test_error_sanitization_redacts_query_and_keeps_other_parameters(name: str) -> None:
    text = f"GET {HTTPS}api.test/v1?season=2025&{name}={{}}&table=games falhou"
    assert sanitize(text.format(SECRET)) == text.format(MASK)
    text = f"GET {HTTPS}api.test/v1?{name}={{}}&table=games falhou"
    assert sanitize(text.format(SECRET)) == text.format(MASK)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"Authorization: Bearer {SECRET} host=x", f"Authorization: Bearer {MASK} host=x"),
        (f"authorization=basic {SECRET}== host=x", f"authorization=basic {MASK} host=x"),
        (f"{{'Authorization': 'Bearer {SECRET}', 'a': 1}}", f"{{'Authorization': {MASK}, 'a': 1}}"),
        (f"Proxy-Authorization: {SECRET} x", f"Proxy-Authorization: {MASK} x"),
        (f"enviado Bearer {SECRET} para x", f"enviado Bearer {MASK} para x"),
    ],
)
def test_error_sanitization_redacts_authorization(text: str, expected: str) -> None:
    assert sanitize(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("password=x host=localhost dbname=nfl", f"password={MASK} host=localhost dbname=nfl"),
        ("password=x;host=localhost,port=5432", f"password={MASK};host=localhost,port=5432"),
        # "pass" sozinho é ambíguo: também é coluna de jogadas (ver mensagens intactas).
        ("user=ana pass=abc123 host=x", f"user=ana pass={MASK} host=x"),
        ("{'pass': 'abc 123', 'week': 1}", f"{{'pass': {MASK}, 'week': 1}}"),
        ("password= host=localhost dbname=nfl","password= host=localhost dbname=nfl"),
        (
            '{"host":"localhost","password":"x","table":"games"}',
            f'{{"host":"localhost","password":{MASK},"table":"games"}}',
        ),
        ('dsn="host=localhost password=x" table=games', f'dsn="host=localhost password={MASK}" table=games'),
        ("Key (token)=(x) already exists.", f"Key (token)={MASK} already exists."),
    ],
)
def test_error_sanitization_keeps_text_around_secret(text: str, expected: str) -> None:
    assert sanitize(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "connect(host='h', password='abc 123', dbname='nfl') failed",
            f"connect(host='h', password={MASK}, dbname='nfl') failed",
        ),
        ("password = 'abc 123' host = h", f"password = {MASK} host = h"),
        ("password: \"abc 123\"; table games", f"password: {MASK}; table games"),
        ("password='abc 123'. Tabela games", f"password={MASK}. Tabela games"),
        ("{'password': None, 'host': 'h'}", f"{{'password': {MASK}, 'host': 'h'}}"),
        ("x_password='' host=y", f"x_password={MASK} host=y"),
        ("password==abc123 em games", f"password=={MASK} em games"),
        ("--password=abc123 --host=h", f"--password={MASK} --host=h"),
        ("AWS_SECRET_ACCESS_KEY=ab/c+1=2 region=us", f"AWS_SECRET_ACCESS_KEY={MASK} region=us"),
        ("password=abc123, host=h, tabela \"games\"", f"password={MASK}, host=h, tabela \"games\""),
        (
            f"jdbc:{PG}localhost/db?user=a&password=ab@c123&ssl=true",
            f"jdbc:{PG}localhost/db?user=a&password={MASK}&ssl=true",
        ),
        (
            f"{PG}localhost:5432/db?password=abc@123&sslmode=require",
            f"{PG}localhost:5432/db?password={MASK}&sslmode=require",
        ),
        (f"{PG}h:5432/db?password=abc@123", f"{PG}h:5432/db?password={MASK}"),
        (f"{PG}admin:ab#c123@localhost/db", f"{PG}***:***@localhost/db"),
        (f"{PG}admin:ab'c123@localhost/db", f"{PG}***:***@localhost/db"),
        (
            f"url='{PG}admin:ab@c123@localhost/db' table=games",
            f"url='{PG}***:***@localhost/db' table=games",
        ),
        (
            "POSTGRESQL+psycopg2" + "://admin:ab@c123@localhost:5432/db?sslmode=require (retry)",
            "POSTGRESQL+psycopg2://***:***@localhost:5432/db?sslmode=require (retry)",
        ),
        (f"SUPABASE_DB_URL={PG}a:b,c=d@h/db table=games", f"SUPABASE_DB_URL={MASK} table=games"),
        ("Authorization: 'Basic abc123==' x", f"Authorization: {MASK} x"),
        ("Authorization: Digest abc123 x", f"Authorization: Digest {MASK} x"),
        (
            "{'headers': {'Authorization': 'Bearer abc.123'}, 'url': 'http://h/x'}",
            f"{{'headers': {{'Authorization': {MASK}}}, 'url': 'http://h/x'}}",
        ),
    ],
)
def test_error_sanitization_on_realistic_messages(text: str, expected: str) -> None:
    assert sanitize(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        'password authentication failed for user "postgres"',
        'invalid dsn: missing "=" after "password" in connection info string',
        "authorization failed: user x",
        'connection to server at "localhost" (127.0.0.1), port 5432 failed: FATAL: '
        'password authentication failed for user "postgres"',
        'relation "games" does not exist',
        "KeyError: 'SUPABASE_DB_PASSWORD'",
        "SUPABASE_DB_URL, SUPABASE_DB_USER e SUPABASE_DB_PASSWORD ausentes",
        "Bearer token missing",
        "Key (game_id)=(2025_01_KC_BUF) already exists.",
        "primary_key=game_id foreign key: team_id sort_key=week",
        "pass=1 pass_attempts=30 {'pass': 0.25} first pass: loading games",
        "max_tokens=4096 token_count: 12 token_type=bearer secretary=ana",
        f"falha em {PG}localhost:5432/nfl table=games",
        f"falha em {PG}postgres@localhost:5432/nfl",
        f"GET {HTTPS}api.test:8443/users/@me e {HTTPS}api.test/pkg@1.2",
        f"{PG}localhost:5432/caminho@algo",
        f'{{"url":"{HTTPS}api.test:80","email":"a@b.test"}}',
        "contato: ana@nfl.test, linha 3: coluna 4",
    ],
)
def test_error_sanitization_leaves_ordinary_messages_intact(text: str) -> None:
    assert sanitize(text) == text


@pytest.mark.parametrize(
    "template", ["password={}", "password='{} x'", '{{"token": "{}"}}', PG + "u:{}@localhost/db"]
)
def test_error_sanitization_redacts_before_truncating(template: str) -> None:
    secret = "Z9" * 40
    for padding in range(850, 1_001, 5):
        message = ingestion_runs.sanitize_error_message(
            "metrics", RuntimeError("x" * padding + " " + template.format(secret))
        )
        assert "Z9" not in message
        assert len(message) <= 1_000


@pytest.mark.parametrize(
    "unit",
    ["'", '"', "\\", "@", ":", "a", "://", "a:b@", "://a:b@", "token_", "password", "password='",
     "password=(", "token ", "password=x,", "&a", "?key=", "bearer ", "=\"a", "a.", "1/", "[\"a\",",
     "http://h:80/", "x://h:80/,", "x://a:b@h,", "@h.a/", "@h.a/b?c=", "\",", "a_key", "x://a.b:1?"],
)
def test_error_sanitization_stays_fast_on_repetitive_input(unit: str) -> None:
    for start in ("", "password=", "password='", f"{PG}u:"):
        started = time.perf_counter()
        sanitize(start + unit * (100_000 // len(unit)))
        assert time.perf_counter() - started < 2


START = "Zq7"
END = "wXk9"


@pytest.mark.parametrize(
    "password",
    [f"{START}{quote}{mark}{END}" for quote in "'\"`" for mark in ",;:.)]}>&\"'\\"]
    + [f"{START}://{END}", f"{START}@c?d={END}", f"{START}@c/e?d={END}", f"{START}@c.d?e={END}",
       f"{START}@c.d/e?f={END}", f"123#{END}", f"2025?{END}", f"123?a={END}", f"123,{END}",
       f"123'.{END}", f"123/{END}", f"123/x?a={END}", "12345"],
)
@pytest.mark.parametrize("scheme", [PG, HTTPS])
def test_error_sanitization_redacts_symbols_in_url_password(scheme: str, password: str) -> None:
    for quote in ("", "'", '"'):
        message = sanitize(f"em {quote}{scheme}app:{password}@db.interno/nfl{quote} fim")
        assert message == f"em {quote}{scheme}***:***@db.interno/nfl{quote} fim"


@pytest.mark.parametrize("quote", ["'", '"', "`"])
@pytest.mark.parametrize("mark", list(".):]}>&\"'\\") + ["&w=", ",", ";"])
def test_error_sanitization_redacts_bare_value_with_inner_quote(quote: str, mark: str) -> None:
    for value in (f"{START}{quote}{mark}{END}", f"{quote}{START}{quote}{mark}{END}"):
        if quote == mark and value.startswith(quote):
            continue  # Aspa dobrada sem fechamento: coberta pelo teste de aspa aberta.
        message = sanitize(f"em password={value} fim")
        assert message == f"em password={MASK} fim"


@pytest.mark.parametrize(
    "key",
    ["SUPABASE_PASS", "APP_PASS", "DATABASE_PASS", "ETL_PASS", "FTP_PASS", "db.pass", "APP_PASS_PROD",
     "SUPABASE_KEY", "GEMINI_KEY", "SSH_KEY", "OPENAI_KEY", "GOOGLE_KEY", "AWS_KEY", "APP_KEY",
     "HMAC_KEY", "SUPABASE_PUBLISHABLE_KEY", "GEMINI_KEY_2", "geminiKey", "aws.secret.key",
     "api.key", "secret.key", "gemini.key", "password.prod", "token.prod", "credentials",
     "credential", "aws.credentials", "supabase.db.url"],
)
def test_error_sanitization_redacts_generic_key_names(key: str) -> None:
    names = {key} if key in ("geminiKey", "APP_PASS_PROD") else {key, key.lower(), key.upper()}
    for name in names:
        for template in ("{}={}", "{} = {}", "'{}': '{}'", '"{}":"{}"', "{}='{}'"):
            message = sanitize(f"em {template.format(name, START + END)} table=games")
            assert START not in message and END not in message
            assert name in message and message.endswith(" table=games")


@pytest.mark.parametrize(
    "text",
    [
        "primary_key=a sort_key=b game_key=c partition_key=d gameKey=e foreign_key: f",
        "third_down_pass=1 qb_pass: 0.25 pass_attempts=30 bypass=x compass=y monkey=z",
        "invalid credentials: user postgres",
        "/etc/ssl/server.key: No such file or directory",
        'unique constraint "teams_abbr_key" DETAIL: Key (abbr)=(KC) already exists.',
        f'{{"url":"{HTTPS}h.test:80/x","email":"a@b.test"}}',
        f'{{"url":"{HTTPS}h.test","email":"a@b.test"}}',
        f"{PG}h.test:5432/nfl?email=a@b.test",
        f"{HTTPS}h.test:80,{PG}h:5432/nfl",
        f"{HTTPS}api:8080/users/@me",
    ],
)
def test_error_sanitization_leaves_similar_names_and_urls_intact(text: str) -> None:
    assert sanitize(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            f'{{"dsn":"{PG}a:{START}@h/nfl","email":"x@y.test","table":"games"}}',
            f'{{"dsn":"{PG}***:***@h/nfl","email":"x@y.test","table":"games"}}',
        ),
        (f"{PG}a:{START}@h/nfl?password=b@{END}&ssl=1", f"{PG}***:***@h/nfl?password={MASK}&ssl=1"),
        (f"{HTTPS}h.test:80?token=b@{END}&x=1", f"{HTTPS}h.test:80?token={MASK}&x=1"),
        (f"{HTTPS}h.test/x?token={START},w={END}&x=1", f"{HTTPS}h.test/x?token={MASK}&x=1"),
    ],
)
def test_error_sanitization_separates_neighbouring_fields(text: str, expected: str) -> None:
    assert sanitize(text) == expected


def legacy_sanitize(text: str) -> str:
    """Limpeza anterior, copiada para provar que nada que ela escondia voltou a aparecer."""
    text = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)([^\s/:@]+):([^\s/@]+)@", r"\1***:***@", text)
    text = re.sub(
        r"(?i)([?&](?:password|token|api[_-]?key|secret)=)[^&#\s]+", r"\1[REDACTED]", text
    )
    return re.sub(
        r"(?i)\b(supabase_db_(?:url|user|password)|gemini_api_key"
        r"|(?:supabase_db_)?(?:password|passwd|pwd|token|api[_ -]?key|secret)"
        r"|aws_access_key_id|aws_secret_access_key|connection[_ -]?string"
        r")\b\s*([:=])\s*([^\s,;]+)", r"\1\2[REDACTED]", text,
    )


@pytest.mark.parametrize(
    "template",
    [PG + "app:{}@db.interno/nfl fim", PG + "app:{}@localhost:5432/nfl", HTTPS + "ana:{}@git.interno/repo",
     "url='" + PG + "app:{}@db.interno/nfl' fim", "password={} fim", "token: {} fim",
     "'secret={}' fim", "password='{}' fim", 'api_key="{}", host=x', "SUPABASE_DB_URL={} fim",
     '["' + HTTPS + 'a.test/x","' + HTTPS + 'u:{}@b.test/y"]',
     HTTPS + "u:zz@a.test/x?next=" + PG + "app:{}@db.interno/nfl"],
)
def test_error_sanitization_never_reveals_what_legacy_version_hid(template: str) -> None:
    generator = random.Random(template)
    in_url = "@" in template  # Nas URLs, nada da senha pode aparecer, com ou sem precedente.
    symbols = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~a1"
    for _ in range(6_000):
        middle = "".join(generator.choices(symbols, k=generator.randint(1, 6)))
        start = generator.choice([START, "482"])
        text = template.format(f"{start}{middle}{END}")
        legacy, message = legacy_sanitize(text), sanitize(text)
        for piece in (start, END):
            allowed = piece in legacy and not in_url
            assert allowed or piece not in message, (text, message)


def test_fail_run_records_sanitized_message_after_rollback() -> None:
    conn = RecordingConnection()
    ingestion_runs.fail_run(
        conn, 41, stage="metrics", error=RuntimeError(f"PGPASSWORD={SECRET} table=games"),
        rows_pbp=1, rows_games=2,
    )
    _, params = conn.executed[0]
    assert params == ("FAILED", 1, 2, f"{PREFIX}PGPASSWORD={MASK} table=games", 41)
    assert conn.rollbacks == 1


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"Authorization: OAuth {SECRET} fim", f"Authorization: OAuth {MASK} fim"),
        (f"Authorization: Esquema {SECRET} fim", f"Authorization: {MASK} fim"),
        (f"x?token={START},`{END}&b=1", f"x?token={MASK}&b=1"),
        (f"psql --password {SECRET} --host h", f"psql --password {MASK} --host h"),
        (f"DB_PW={SECRET} x", f"DB_PW={MASK} x"),
        (f"NOVO_FORNECEDOR_KEY={SECRET} x", f"NOVO_FORNECEDOR_KEY={MASK} x"),
        ("id " + "AKIA" + "EXAMPLE123456 negado", f"id {MASK} negado"),
        ("chave " + "sk-ant-" + "exemplo-0123456789 x", f"chave {MASK} x"),
        ("jwt " + "eyJ" + "hbGciOiJI.eyJzdWIi.abc-_1 x", f"jwt {MASK} x"),
    ],
)
def test_error_sanitization_redacts_known_formats(text: str, expected: str) -> None:
    assert sanitize(text) == expected


def test_error_sanitization_keeps_source_keys_and_counters() -> None:
    text = "source_key=nflverse stat_key: epa home_key=KC api_keys_missing=2 token_count=4"
    assert sanitize(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f'["{HTTPS}a.test/x","{HTTPS}u:{SECRET}@b.test/y"]', f'["{HTTPS}a.test/x","{HTTPS}{{}}@b.test/y"]'),
        (f"{HTTPS}a.test/login?next={HTTPS}u:{SECRET}@h.test/x", f"{HTTPS}a.test/login?next={HTTPS}{{}}@h.test/x"),
        (f"dict(a='{HTTPS}a.test/x',b='{HTTPS}u:{SECRET}@h/db')", f"dict(a='{HTTPS}a.test/x',b='{HTTPS}{{}}@h/db')"),
        (f"{HTTPS}a.test/x\\n{PG}u:{SECRET}@h/db", f"{HTTPS}a.test/x\\n{PG}{{}}@h/db"),
        (f"{HTTPS}proxy.test/{HTTPS}u:{SECRET}@h.test/x", f"{HTTPS}proxy.test/{HTTPS}{{}}@h.test/x"),
        (f"{HTTPS}a.test:443/{HTTPS}u:{SECRET}@h/x", f"{HTTPS}a.test:443/{HTTPS}{{}}@h/x"),
        # Quando a primeira URL também tem credencial.
        (f"{PG}u:{SECRET}@h/x?next={HTTPS}v:{SECRET}@h2", f"{PG}{{}}@h/x?next={HTTPS}{{}}@h2"),
        # O primeiro host some: não dá para saber se ele era parte do token.
        (f"{HTTPS}{SECRET}@h/x?next={HTTPS}u:{SECRET}@h2/y", f"{HTTPS}{{}}@h2/y"),
    ],
)
def test_error_sanitization_redacts_every_url_glued_together(text: str, expected: str) -> None:
    assert sanitize(text) == expected.replace("{}", "***:***")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"{{'secret': '{SECRET}'}}\"token: {SECRET} x", f"{{'secret': {MASK} x"),
        (f"{HTTPS}u:{SECRET}@h)(api_key=a@{SECRET} x", f"{HTTPS}***:*** x"),
    ],
)
def test_error_sanitization_redacts_glued_secret_fields(text: str, expected: str) -> None:
    assert sanitize(text) == expected


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("login with password=Password2024: authentication failed", "2024"),
        ("SUPABASE_DB_PASSWORD=SuperSecret2024: connection refused", "Secret2024"),
        ("token=secret_Ab12Cd34Ef56: 401 Unauthorized", "Ab12Cd34Ef56"),
        (f"{HTTPS}h.test/x?token=secret_Zebra99: 404 Client Error", "Zebra99"),
        ("AWS_SECRET_ACCESS_KEY=abcd/1234jwtQWERTYUIOP= region=us", "QWERTYUIOP"),
        (f"{PG}u:My@SecretZebra99:x@h/db", "Zebra99"),
        ("password=pwd=Zebra99; x", "Zebra99"),
        # O limite da busca cai no meio do separador do campo.
        ("password=Hunter2token" + " " * 60 + "= host=x", "Hunter2"),
        # O nome do segundo campo some junto com a senha da URL; o valor dele também precisa sumir.
        (f"{PG}u:a@jwt_b=@h/db\"token: Zebra99 x", "Zebra99"),
        (f"{PG}u:a@secret:b:@h/db\"PGPASSWORD=c|{HTTPS}Zebra99/d@h/x fim", "Zebra99"),
        (f"{HTTPS}a@/Zebra99@h.test/x", "Zebra99"),
        # URL colada depois de uma query: a senha pode ter "/", "?" ou "#".
        (f"{HTTPS}h.test/x?token=a&b=1|{HTTPS}Zebra99/c@h.test/x failed", "Zebra99"),
        (f"{HTTPS}h.test/x?token=a&b=1{HTTPS}c#Zebra99@h.test/x failed", "Zebra99"),
    ],
)
def test_error_sanitization_never_splits_value_that_contains_a_field_name(
    text: str, secret: str
) -> None:
    assert secret not in sanitize(text)


def test_error_sanitization_hides_whole_message_when_masking_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(message: str) -> str:
        raise AttributeError(message)

    monkeypatch.setattr(ingestion_runs, "_mask_secrets", broken)

    sanitized = ingestion_runs.sanitize_error_message(
        "pbp", RuntimeError(f"falha original password={SECRET}")
    )

    assert sanitized == "stage=pbp exception=RuntimeError: [REDACTED]"
