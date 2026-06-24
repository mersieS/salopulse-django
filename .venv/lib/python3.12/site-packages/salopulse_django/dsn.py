"""DSN parsing — mirrors Ruby Salopulse::DSN.

Parses ``https://<api_key>@host[:port]`` into an api_key and an ingest URL of
``<scheme>://<host>[:port]/api/v1/ingest``.
"""

from urllib.parse import urlsplit

from .errors import InvalidDSN


class DSN:
    def __init__(self, dsn_string):
        if dsn_string is None or str(dsn_string) == "":
            raise InvalidDSN("DSN is empty")

        try:
            uri = urlsplit(str(dsn_string))
        except ValueError as exc:  # pragma: no cover - urlsplit rarely raises
            raise InvalidDSN("invalid URL") from exc

        if uri.scheme not in ("http", "https"):
            raise InvalidDSN("scheme must be http or https")

        api_key = uri.username
        if not api_key:
            raise InvalidDSN("api_key is missing")

        if not uri.hostname:
            raise InvalidDSN("host is missing")

        self.scheme = uri.scheme
        self.api_key = api_key
        self.host = uri.hostname

        default_port = 443 if uri.scheme == "https" else 80
        try:
            port = uri.port
        except ValueError as exc:
            raise InvalidDSN("invalid port") from exc

        port_part = ":{0}".format(port) if port and port != default_port else ""
        self.ingest_url = "{0}://{1}{2}/api/v1/ingest".format(
            uri.scheme, uri.hostname, port_part
        )
