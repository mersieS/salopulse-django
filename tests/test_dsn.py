import pytest

from salopulse_django.dsn import DSN
from salopulse_django.errors import InvalidDSN


def test_valid_https_dsn_default_port():
    dsn = DSN("https://abc123@ingest.salopulse.com")
    assert dsn.api_key == "abc123"
    assert dsn.host == "ingest.salopulse.com"
    assert dsn.scheme == "https"
    assert dsn.ingest_url == "https://ingest.salopulse.com/api/v1/ingest"


def test_valid_http_with_custom_port():
    dsn = DSN("http://key@localhost:8080")
    assert dsn.api_key == "key"
    assert dsn.ingest_url == "http://localhost:8080/api/v1/ingest"


def test_default_port_omitted():
    assert DSN("https://k@h:443").ingest_url == "https://h/api/v1/ingest"
    assert DSN("http://k@h:80").ingest_url == "http://h/api/v1/ingest"


@pytest.mark.parametrize(
    "value",
    [None, "", "ftp://k@h", "https://h", "https://k@", "not a url"],
)
def test_invalid_dsn_raises(value):
    with pytest.raises(InvalidDSN):
        DSN(value)
