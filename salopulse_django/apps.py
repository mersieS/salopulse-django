"""Optional Django AppConfig — mirrors Ruby Salopulse::Railtie.

Add ``"salopulse_django"`` to INSTALLED_APPS to auto-init from SALOPULSE_DSN
(env or settings) on app ready. Explicit ``salopulse_django.init(...)`` is also
supported and takes precedence (init is idempotent).
"""

import os

from django.apps import AppConfig


class SalopulseConfig(AppConfig):
    name = "salopulse_django"
    label = "salopulse_django"
    verbose_name = "SaloPulse"

    def ready(self):
        from .client import Client

        client = Client.instance()
        if not client.uninitialized():
            return

        dsn = os.environ.get("SALOPULSE_DSN")
        environment = None
        release = os.environ.get("GIT_SHA")
        try:
            from django.conf import settings

            if settings.configured:
                dsn = dsn or getattr(settings, "SALOPULSE_DSN", None)
                release = release or getattr(settings, "SALOPULSE_RELEASE", None)
                environment = getattr(settings, "SALOPULSE_ENVIRONMENT", None)
        except Exception:
            pass

        if dsn:
            import salopulse_django

            salopulse_django.init(dsn=dsn, release=release, environment=environment)
