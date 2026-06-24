"""Django DB instrumentation via ``connection.execute_wrapper``.

Mirrors Ruby Salopulse::Instrumentation::ActiveRecordSubscriber: captures SQL
query text, duration_ms and dialect for each executed statement and forwards it
to the client.
"""

import time

from .. import context
from ..client import Client

_INTERNAL_PREFIXES = ("SHOW ", "EXPLAIN ", "PRAGMA ", "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE SAVEPOINT")


def _is_internal(sql):
    stripped = (sql or "").lstrip()
    upper = stripped.upper()
    return any(upper.startswith(prefix) for prefix in _INTERNAL_PREFIXES)


def make_wrapper(client=None):
    """Return an execute_wrapper callable suitable for ``connection.execute_wrapper``."""

    client = client or Client.instance()

    def wrapper(execute, sql, params, many, context_):
        if client.disabled() or context.suppressed():
            return execute(sql, params, many, context_)

        start = time.monotonic()
        try:
            return execute(sql, params, many, context_)
        finally:
            try:
                if not _is_internal(sql):
                    duration_ms = (time.monotonic() - start) * 1000
                    client.capture_sql(query=sql, duration_ms=duration_ms)
            except Exception:
                # Never let instrumentation break a query.
                pass

    return wrapper


def install(connection, client=None):
    """Install the wrapper on a Django DB connection for the current scope.

    Django's ``execute_wrapper`` is a context manager; the middleware installs it
    per request. Returns the context manager.
    """
    return connection.execute_wrapper(make_wrapper(client))
