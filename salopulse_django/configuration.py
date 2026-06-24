"""Runtime configuration — mirrors Ruby Salopulse::Configuration."""

import logging
import os


class Configuration:
    def __init__(self):
        self.dsn = None
        self.release = None
        self.environment = None
        self.service_name = None
        self.sample_rate = 1.0
        self.flush_interval = 5
        self.flush_batch_size = 100
        self.n1_threshold = 10
        self.before_send = None
        self.logger = _default_logger()
        self.enabled = True
        self.max_buffer_size = 10_000
        self.app_root = _detect_app_root()
        self.deploys = True
        self.release_metadata = {}


def _default_logger():
    logger = logging.getLogger("salopulse")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    return logger


def _detect_app_root():
    try:
        from django.conf import settings  # type: ignore

        if settings.configured:
            base = getattr(settings, "BASE_DIR", None)
            if base:
                return str(base)
    except Exception:
        pass
    return os.getcwd()
