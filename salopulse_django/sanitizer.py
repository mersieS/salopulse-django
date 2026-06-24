"""PII scrubbing — mirrors Ruby Salopulse::Sanitizer."""

SENSITIVE_KEYS = frozenset(
    [
        "password",
        "password_confirmation",
        "token",
        "api_key",
        "secret",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "credit_card",
        "card_number",
        "cvv",
        "ssn",
    ]
)

SENSITIVE_HEADERS = frozenset(
    [
        "authorization",
        "cookie",
        "x-api-key",
        "x-auth-token",
    ]
)

FILTERED = "[FILTERED]"


def sensitive_key(key):
    return str(key).lower() in SENSITIVE_KEYS


def scrub_hash(value):
    if isinstance(value, dict):
        return {
            k: (FILTERED if sensitive_key(k) else scrub_hash(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [scrub_hash(v) for v in value]
    return value


def scrub_headers(headers):
    if not isinstance(headers, dict):
        try:
            headers = dict(headers)
        except (TypeError, ValueError):
            return {}
    return {
        k: (FILTERED if str(k).lower() in SENSITIVE_HEADERS else v)
        for k, v in headers.items()
    }
