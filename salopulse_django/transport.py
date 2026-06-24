"""HTTP transport — mirrors Ruby Salopulse::Transport.

Posts ``{"events": [...]}`` via stdlib urllib (no third-party deps, matching the
Ruby net/http approach). Retries 5xx and 429 with exponential backoff; does not
retry other 4xx.
"""

import json
import time
import urllib.error
import urllib.request

from . import context
from .version import VERSION

MAX_RETRIES = 3
BACKOFF_BASE = 0.5


class _Response:
    def __init__(self, code, body=None):
        self.code = code
        self.body = body


class Transport:
    def __init__(self, dsn, sdk_version=VERSION, logger=None, open_timeout=5, read_timeout=10):
        self._dsn = dsn
        self._sdk_version = sdk_version
        self._logger = logger
        self._url = dsn.ingest_url
        # urllib uses a single timeout; use the larger read timeout.
        self._timeout = max(open_timeout, read_timeout)

    def send_batch(self, events):
        if not events:
            return True

        body = json.dumps({"events": events}).encode("utf-8")

        with context.with_suppression():
            attempt = 0
            while True:
                response = self._post(body)
                code = response.code
                if self._success(code):
                    return True
                if self._non_retryable(code):
                    return False

                attempt += 1
                if attempt >= MAX_RETRIES:
                    self._warn(
                        "[Salopulse] giving up after {0} attempts, last code={1}".format(
                            attempt, code
                        )
                    )
                    return False
                time.sleep(BACKOFF_BASE * (2 ** (attempt - 1)))

    def _post(self, body):
        request = urllib.request.Request(self._url, data=body, method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("X-Api-Key", self._dsn.api_key)
        request.add_header("User-Agent", "salopulse-django/{0}".format(self._sdk_version))
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as resp:
                return _Response(resp.getcode(), resp.read())
        except urllib.error.HTTPError as exc:
            return _Response(exc.code, None)
        except Exception as exc:  # noqa: BLE001 - never raise into host
            self._warn(
                "[Salopulse] transport error: {0}: {1}".format(
                    type(exc).__name__, exc
                )
            )
            return _Response(0, None)

    @staticmethod
    def _success(code):
        return code == 202

    @staticmethod
    def _non_retryable(code):
        return 400 <= code < 500 and code != 429

    def _warn(self, message):
        if self._logger is not None:
            self._logger.warning(message)
