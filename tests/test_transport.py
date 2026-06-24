import json

from salopulse_django.dsn import DSN
from salopulse_django.transport import Transport


class FakeResp:
    def __init__(self, code):
        self._code = code

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def getcode(self):
        return self._code

    def read(self):
        return b""


def make_transport(monkeypatch, codes, capture=None):
    """Return a Transport whose _post yields the given sequence of status codes."""
    dsn = DSN("https://key@host")
    t = Transport(dsn)
    seq = list(codes)
    sleeps = []
    monkeypatch.setattr("salopulse_django.transport.time.sleep", lambda s: sleeps.append(s))

    def fake_post(body):
        if capture is not None:
            capture.append(body)
        from salopulse_django.transport import _Response

        return _Response(seq.pop(0))

    monkeypatch.setattr(t, "_post", fake_post)
    return t, sleeps


def test_202_is_success(monkeypatch):
    t, sleeps = make_transport(monkeypatch, [202])
    assert t.send_batch([{"a": 1}]) is True
    assert sleeps == []


def test_4xx_not_retried(monkeypatch):
    t, sleeps = make_transport(monkeypatch, [400])
    assert t.send_batch([{"a": 1}]) is False
    assert sleeps == []


def test_5xx_retried_then_gives_up(monkeypatch):
    t, sleeps = make_transport(monkeypatch, [500, 503, 500])
    assert t.send_batch([{"a": 1}]) is False
    # 2 backoff sleeps before giving up at attempt 3.
    assert sleeps == [0.5, 1.0]


def test_429_retried_then_succeeds(monkeypatch):
    t, sleeps = make_transport(monkeypatch, [429, 202])
    assert t.send_batch([{"a": 1}]) is True
    assert sleeps == [0.5]


def test_empty_batch_short_circuits(monkeypatch):
    t, sleeps = make_transport(monkeypatch, [])
    assert t.send_batch([]) is True


def test_payload_shape(monkeypatch):
    captured = []
    t, _ = make_transport(monkeypatch, [202], capture=captured)
    t.send_batch([{"type": "sql"}])
    body = json.loads(captured[0].decode("utf-8"))
    assert body == {"events": [{"type": "sql"}]}
