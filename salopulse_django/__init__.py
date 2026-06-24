"""SaloPulse Django SDK.

Public API::

    import salopulse_django
    salopulse_django.init(dsn=..., release=..., environment=..., service=..., sample_rate=...)

Plus the Django middleware ``salopulse_django.middleware.SalopulseMiddleware`` and
the capture helpers below.
"""

import os

from .client import Client
from .version import VERSION

__version__ = VERSION
__all__ = [
    "init",
    "capture_exception",
    "capture_message",
    "set_user",
    "set_tag",
    "flush",
    "close",
    "disabled",
    "configuration",
    "VERSION",
    "__version__",
]


def _resolve_dsn(dsn):
    if dsn is not None:
        return dsn
    env_dsn = os.environ.get("SALOPULSE_DSN")
    if env_dsn:
        return env_dsn
    try:
        from django.conf import settings  # type: ignore

        if settings.configured:
            return getattr(settings, "SALOPULSE_DSN", None)
    except Exception:
        pass
    return None


def init(
    dsn=None,
    release=None,
    environment=None,
    service=None,
    sample_rate=None,
    **options,
):
    """Initialize the SDK. Safe to call once at startup; later calls are no-ops.

    Reads ``SALOPULSE_DSN`` from the environment or Django settings when ``dsn``
    is not provided.
    """
    resolved = {"dsn": _resolve_dsn(dsn)}
    if release is not None:
        resolved["release"] = release
    if environment is not None:
        resolved["environment"] = environment
    if service is not None:
        resolved["service_name"] = service
    if sample_rate is not None:
        resolved["sample_rate"] = sample_rate
    resolved.update(options)
    return Client.instance().init(resolved)


def capture_exception(error, **opts):
    return Client.instance().capture_exception(error, **opts)


def capture_message(message, level="info"):
    return Client.instance().capture_message(message, level=level)


def set_user(attrs=None, **kwargs):
    if attrs is None:
        attrs = kwargs
    return Client.instance().set_user(attrs)


def set_tag(key, value):
    return Client.instance().set_tag(key, value)


def flush(timeout=5):
    return Client.instance().flush(timeout=timeout)


def close():
    return Client.instance().close()


def disabled():
    return Client.instance().disabled()


def configuration():
    return Client.instance().configuration
