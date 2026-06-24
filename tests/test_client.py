import re

import pytest

import salopulse_django
from salopulse_django import context
from salopulse_django.client import Client, _map_dialect


@pytest.fixture
def client(monkeypatch):
    # Stub the transport so the background flusher / flush() never hit the network.
    monkeypatch.setattr(
        "salopulse_django.transport.Transport.send_batch",
        lambda self, events: True,
    )
    c = Client.instance()
    c.reset()
    captured = []
    salopulse_django.init(
        dsn="https://key@host",
        release="v1.2.3",
        service="checkout",
        before_send=lambda e: captured.append(e) or e,
    )
    yield c, captured
    c.reset()


def test_envelope_shape(client):
    c, _ = client
    event = c.build_event("sql", {"query": "SELECT 1"}, None,
                          extra_envelope={"database_dialect": "postgres"})
    assert event["type"] == "sql"
    assert event["data"] == {"query": "SELECT 1"}
    env = event["envelope"]
    assert env["release"] == "v1.2.3"
    assert env["service"] == "checkout"
    assert env["sdk"] == {"version": salopulse_django.__version__, "platform": "django"}
    assert "request_id" not in env  # None compacted out when no context
    assert env["database_dialect"] == "postgres"
    # ISO8601 with ms, UTC (Z suffix)
    assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$", env["timestamp"])


def test_request_id_present_with_context(client):
    c, _ = client
    context.start(endpoint="/x", http_method="GET")
    try:
        event = c.build_event("error", {}, context.current())
        assert event["envelope"]["request_id"] == context.current()["request_id"]
    finally:
        context.clear()


def test_capture_message_enqueues_error_event(client):
    c, captured = client
    c.capture_message("hello", level="warning")
    c.flush(timeout=1)
    assert captured
    ev = captured[-1]
    assert ev["type"] == "error"
    assert ev["data"]["message"] == "hello"
    assert ev["data"]["level"] == "warning"


def test_disabled_on_invalid_dsn():
    c = Client.instance()
    c.reset()
    salopulse_django.init(dsn="not-a-dsn")
    assert c.disabled() is True
    # capture is a safe no-op
    c.capture_message("x")
    c.reset()


def test_deploy_announced_on_init(client):
    _, captured = client
    deploys = [e for e in captured if e["type"] == "deploy"]
    assert len(deploys) == 1
    d = deploys[0]["data"]
    assert d["release"] == "v1.2.3"
    assert d["runtime"].startswith("python ")


@pytest.mark.parametrize(
    "vendor,expected",
    [
        ("postgresql", "postgres"),
        ("mysql", "mysql"),
        ("sqlite", "sqlite"),
        ("microsoft", "mssql"),
        ("oracle", "unknown"),
    ],
)
def test_dialect_mapping(vendor, expected):
    assert _map_dialect(vendor) == expected
