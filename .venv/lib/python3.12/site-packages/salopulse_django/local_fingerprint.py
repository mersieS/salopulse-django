"""SQL fingerprinting for N+1 grouping — mirrors Ruby Salopulse::LocalFingerprint."""

import re

_STRING_RE = re.compile(r"'[^']*'")
_NUMBER_RE = re.compile(r"\b\d+(\.\d+)?\b")
_IN_RE = re.compile(r"\bin\s*\([^)]+\)")
_WS_RE = re.compile(r"\s+")


def fingerprint(sql):
    text = "" if sql is None else str(sql)
    text = text.lower()
    text = _STRING_RE.sub("?", text)
    text = _NUMBER_RE.sub("?", text)
    text = _IN_RE.sub("in (?)", text)
    text = _WS_RE.sub(" ", text)
    return text.strip()
