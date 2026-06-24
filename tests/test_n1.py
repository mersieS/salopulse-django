import pytest

import salopulse_django
from salopulse_django import context
from salopulse_django.client import Client


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        "salopulse_django.transport.Transport.send_batch",
        lambda self, events: True,
    )
    c = Client.instance()
    c.reset()
    captured = []
    salopulse_django.init(
        dsn="https://key@host",
        n1_threshold=3,
        before_send=lambda e: captured.append(e) or e,
    )
    yield c, captured
    c.reset()


def test_n1_detected_when_threshold_reached(client):
    c, captured = client
    context.start(endpoint="/users", http_method="GET")
    try:
        for i in range(3):
            c.capture_sql(query="SELECT * FROM users WHERE id = {0}".format(i),
                          duration_ms=1)
        c.flush_request_scope_events()
    finally:
        context.clear()
    c.flush(timeout=1)

    sql_events = [e for e in captured if e["type"] == "sql"]
    assert len(sql_events) == 3
    assert all(e["data"]["n1_detected"] is True for e in sql_events)
    # sequence numbers are 1-based and ordered
    assert [e["data"]["sequence"] for e in sql_events] == [1, 2, 3]


def test_n1_not_detected_below_threshold(client):
    c, captured = client
    context.start(endpoint="/users", http_method="GET")
    try:
        c.capture_sql(query="SELECT * FROM users WHERE id = 1", duration_ms=1)
        c.capture_sql(query="SELECT * FROM posts WHERE id = 1", duration_ms=1)
        c.flush_request_scope_events()
    finally:
        context.clear()
    c.flush(timeout=1)

    sql_events = [e for e in captured if e["type"] == "sql"]
    assert all(e["data"]["n1_detected"] is False for e in sql_events)


def test_sql_without_context_enqueued_directly(client):
    c, captured = client
    c.capture_sql(query="SELECT 1", duration_ms=1)
    c.flush(timeout=1)
    sql_events = [e for e in captured if e["type"] == "sql"]
    assert len(sql_events) == 1
    assert "sequence" not in sql_events[0]["data"]
