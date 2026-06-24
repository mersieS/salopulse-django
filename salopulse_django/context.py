"""Per-request context — mirrors Ruby Salopulse::RequestContext.

Uses thread-local storage, matching the Ruby ``Thread.current`` model. Each HTTP
request opens a context; SQL events are collected against it for N+1 detection
and flushed at request end.
"""

import threading
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager

_local = threading.local()


def start(endpoint, http_method, source="http", request_id=None, parent_request_id=None):
    ctx = {
        "request_id": request_id or str(uuid.uuid4()),
        "parent_request_id": parent_request_id,
        "endpoint": endpoint,
        "http_method": http_method,
        "source": source,
        "sql_events": [],  # list of (event, fingerprint)
        "sql_fingerprint_counts": defaultdict(int),
        "started_at": time.monotonic(),
        "user": None,
        "tags": {},
    }
    _local.context = ctx
    return ctx


def current():
    return getattr(_local, "context", None)


def active():
    return current() is not None


def clear():
    _local.context = None


def set_user(attrs):
    ctx = current()
    if ctx is not None:
        ctx["user"] = attrs


def set_tag(key, value):
    ctx = current()
    if ctx is not None:
        ctx["tags"][key] = value


def record_sql_event(event, fingerprint):
    ctx = current()
    if ctx is None:
        return False
    # 1-based capture position so the backend can reconstruct query order; the
    # whole batch shares one enqueue timestamp.
    data = event.get("data")
    if isinstance(data, dict):
        data["sequence"] = len(ctx["sql_events"]) + 1
    ctx["sql_events"].append((event, fingerprint))
    ctx["sql_fingerprint_counts"][fingerprint] += 1
    return True


def elapsed_ms():
    ctx = current()
    if ctx is None:
        return 0
    return int((time.monotonic() - ctx["started_at"]) * 1000)


def suppressed():
    return getattr(_local, "suppressed", False) is True


@contextmanager
def with_suppression():
    previous_ctx = getattr(_local, "context", None)
    previous_suppress = getattr(_local, "suppressed", False)
    _local.context = None
    _local.suppressed = True
    try:
        yield
    finally:
        _local.context = previous_ctx
        _local.suppressed = previous_suppress
