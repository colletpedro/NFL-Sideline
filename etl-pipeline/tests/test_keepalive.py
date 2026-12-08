from __future__ import annotations

import keepalive


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        self.conn.executed.append(sql)

    def fetchone(self):
        return (len(self.conn.executed),)


class FakeConnection:
    def __init__(self):
        self.executed: list[str] = []
        self.session = None
        self.rolled_back = False
        self.closed = False

    def set_session(self, **kwargs):
        self.session = kwargs

    def cursor(self):
        return FakeCursor(self)

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_keepalive_is_read_only_and_closes():
    conn = FakeConnection()
    results = keepalive.run(lambda: conn)
    assert conn.session == {"readonly": True, "autocommit": False}
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in conn.executed)
    assert set(results) == {"teams", "games", "last_ingestion"}
    assert conn.rolled_back and conn.closed
