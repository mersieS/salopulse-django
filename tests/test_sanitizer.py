from salopulse_django import sanitizer


def test_scrub_hash_filters_sensitive_keys():
    result = sanitizer.scrub_hash(
        {"password": "secret", "name": "alice", "Token": "xyz"}
    )
    assert result["password"] == "[FILTERED]"
    assert result["Token"] == "[FILTERED]"
    assert result["name"] == "alice"


def test_scrub_hash_is_recursive():
    result = sanitizer.scrub_hash(
        {"user": {"ssn": "111", "city": "NYC"}, "items": [{"cvv": "999"}]}
    )
    assert result["user"]["ssn"] == "[FILTERED]"
    assert result["user"]["city"] == "NYC"
    assert result["items"][0]["cvv"] == "[FILTERED]"


def test_scrub_headers():
    result = sanitizer.scrub_headers(
        {"Authorization": "Bearer x", "Cookie": "a=b", "Accept": "json"}
    )
    assert result["Authorization"] == "[FILTERED]"
    assert result["Cookie"] == "[FILTERED]"
    assert result["Accept"] == "json"
