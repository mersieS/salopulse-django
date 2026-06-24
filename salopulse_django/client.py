"""Singleton client — mirrors Ruby Salopulse::Client.

Builds events with the shared envelope, applies sampling and the before_send
hook, and owns the buffer / transport / flusher runtime.
"""

import atexit
import datetime
import os
import platform
import random
import socket
import sys
import threading

from . import context as request_context
from . import local_fingerprint, sanitizer, stack_frame_builder
from .buffer import Buffer
from .configuration import Configuration
from .dsn import DSN
from .flusher import Flusher
from .transport import Transport
from .version import VERSION

PLATFORM = "django"
_KNOWN_RELEASE_META = ("sha", "deployed_by", "previous_release")


def _iso8601_ms():
    now = datetime.datetime.now(datetime.timezone.utc)
    # ISO8601 with millisecond precision, UTC. e.g. 2026-06-25T10:20:30.123Z
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + "{0:03d}Z".format(now.microsecond // 1000)


class Client:
    _instance = None
    _instance_lock = threading.Lock()

    @classmethod
    def instance(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._initialized = False
        self._mutex = threading.RLock()
        self._pid = None
        self._deploy_announced = False
        self._at_exit_installed = False
        self.configuration = None
        self.buffer = None
        self.transport = None
        self.flusher = None
        self.dsn = None

    # --- Lifecycle -----------------------------------------------------------

    def init(self, options=None):
        options = options or {}
        with self._mutex:
            if self._initialized:
                if not self._runtime_ready():
                    self._build_runtime(reset_buffer=self._forked_process())
                return self

            self.configuration = Configuration()
            self._apply_options(options)

            if not self.configuration.enabled:
                return self

            try:
                self.dsn = DSN(self.configuration.dsn)
            except Exception as exc:  # noqa: BLE001 - graceful no-op on bad DSN
                self.configuration.logger.warning(
                    "[Salopulse] disabled: invalid DSN: {0}".format(exc)
                )
                self.configuration.enabled = False
                return self

            self._build_runtime(reset_buffer=True)
            self._install_at_exit_hook()
            self._initialized = True
            self._announce_deploy()
            return self

    def _apply_options(self, options):
        cfg = self.configuration
        # Accept both Ruby-style and Pythonic option names.
        aliases = {
            "service": "service_name",
            "service_name": "service_name",
        }
        for key, value in options.items():
            attr = aliases.get(key, key)
            if hasattr(cfg, attr):
                setattr(cfg, attr, value)

    def initialized(self):
        return self._initialized

    def uninitialized(self):
        return not self._initialized

    def disabled(self):
        return not self._initialized or not (
            self.configuration and self.configuration.enabled
        )

    # --- Capture API ---------------------------------------------------------

    def capture_sql(self, query, duration_ms, rows_returned=None):
        if self.disabled():
            return
        if request_context.suppressed():
            return
        if not self._sample():
            return

        ctx = request_context.current()
        fingerprint = local_fingerprint.fingerprint(query)

        data = {
            "query": query,
            "duration_ms": int(duration_ms),
            "endpoint": ctx.get("endpoint") if ctx else None,
            "http_method": ctx.get("http_method") if ctx else None,
            "n1_detected": False,
        }
        if rows_returned is not None:
            data["rows_returned"] = rows_returned

        event = self.build_event(
            "sql",
            _compact(data),
            ctx,
            extra_envelope={"database_dialect": self._detect_dialect()},
        )

        if ctx:
            request_context.record_sql_event(event, fingerprint)
        else:
            self._enqueue(event)

    def capture_exception(self, error, user_context=None, environment_data=None):
        if self.disabled():
            return
        if not self._sample():
            return

        ctx = request_context.current()
        app_root = self.configuration.app_root if self.configuration else None
        data = {
            "error_class": type(error).__name__,
            "message": str(error),
            "stack_trace": stack_frame_builder.format_traceback(error),
            "stack_frames": stack_frame_builder.build(error, app_root=app_root),
            "endpoint": ctx.get("endpoint") if ctx else None,
            "http_method": ctx.get("http_method") if ctx else None,
            "level": "error",
        }
        user = user_context if user_context is not None else (ctx.get("user") if ctx else None)
        if user:
            data["user_context"] = sanitizer.scrub_hash(user)
        if environment_data:
            data["environment_data"] = sanitizer.scrub_hash(environment_data)

        self._enqueue(self.build_event("error", _compact(data), ctx))

    def capture_message(self, message, level="info"):
        if self.disabled():
            return
        if not self._sample():
            return

        ctx = request_context.current()
        data = {
            "error_class": "Salopulse::Message",
            "message": str(message),
            "stack_trace": "",
            "endpoint": ctx.get("endpoint") if ctx else None,
            "http_method": ctx.get("http_method") if ctx else None,
            "level": str(level),
        }
        self._enqueue(self.build_event("error", _compact(data), ctx))

    def capture_performance(
        self,
        endpoint,
        http_method,
        duration_ms,
        status_code,
        cpu_usage=None,
        memory_usage=None,
        ip=None,
        request_headers=None,
        request_params=None,
    ):
        if self.disabled():
            return
        if not self._sample():
            return

        ctx = request_context.current()
        data = {
            "endpoint": endpoint,
            "http_method": http_method,
            "duration_ms": int(duration_ms),
            "status_code": int(status_code),
        }
        if cpu_usage is not None:
            data["cpu_usage"] = cpu_usage
        if memory_usage is not None:
            data["memory_usage"] = memory_usage
        if ip is not None:
            data["ip"] = ip
        if request_headers is not None:
            data["request_headers"] = request_headers
        if request_params is not None:
            data["request_params"] = request_params
        if ctx:
            # SQL spans recorded for this request plus the request span itself.
            data["span_count"] = len(ctx["sql_events"]) + 1

        self._enqueue(self.build_event("performance", data, ctx))

    # --- Request scope -------------------------------------------------------

    def flush_request_scope_events(self):
        ctx = request_context.current()
        if not ctx:
            return
        threshold = self.configuration.n1_threshold
        counts = ctx["sql_fingerprint_counts"]
        for event, fingerprint in ctx["sql_events"]:
            if counts[fingerprint] >= threshold:
                event["data"]["n1_detected"] = True
            self._enqueue(event)

    # --- Context helpers -----------------------------------------------------

    def set_user(self, attrs):
        request_context.set_user(attrs)

    def set_tag(self, key, value):
        request_context.set_tag(key, value)

    # --- Lifecycle -----------------------------------------------------------

    def flush(self, timeout=5):
        if self.disabled():
            return 0
        if not self._ensure_runtime_ready():
            return 0
        return self.flusher.flush_all(timeout=timeout)

    def close(self):
        if not self._initialized:
            return
        if self._ensure_runtime_ready() and self.flusher:
            self.flusher.stop(timeout=5)
        self._pid = None
        self._initialized = False

    def reset(self):
        """Wipe singleton state (used by tests)."""
        if self._initialized:
            self.close()
        self.configuration = None
        self.buffer = None
        self.transport = None
        self.flusher = None
        self.dsn = None
        self._pid = None
        self._initialized = False
        self._deploy_announced = False

    # --- Event construction --------------------------------------------------

    def build_event(self, type, data, ctx, extra_envelope=None):
        envelope = {
            "request_id": ctx.get("request_id") if ctx else None,
            "release": self.configuration.release,
            "service": self.configuration.service_name,
            "sdk": {"version": VERSION, "platform": PLATFORM},
            "timestamp": _iso8601_ms(),
        }
        if extra_envelope:
            envelope.update(extra_envelope)
        envelope = _compact(envelope)
        return {"type": type, "data": data, "envelope": envelope}

    # --- Internals -----------------------------------------------------------

    def _announce_deploy(self):
        try:
            if self._deploy_announced:
                return
            if not (self.configuration and self.configuration.deploys):
                return
            if not self.configuration.release:
                return

            meta = {
                str(k): v for k, v in (self.configuration.release_metadata or {}).items()
            }
            extras = {k: v for k, v in meta.items() if k not in _KNOWN_RELEASE_META}

            data = {
                "release": self.configuration.release,
                "deployed_at": _iso8601_ms(),
                "runtime": "python {0}".format(platform.python_version()),
                "framework": self._detect_framework(),
                "host": self._detect_host(),
                "sha": meta.get("sha"),
                "deployed_by": meta.get("deployed_by"),
                "previous_release": meta.get("previous_release"),
                "metadata": extras or None,
            }
            self._enqueue(self.build_event("deploy", _compact(data), None))
            self._deploy_announced = True
        except Exception as exc:  # noqa: BLE001
            if self.configuration and self.configuration.logger:
                self.configuration.logger.warning(
                    "[Salopulse] deploy announce failed: {0}: {1}".format(
                        type(exc).__name__, exc
                    )
                )

    @staticmethod
    def _detect_framework():
        try:
            import django  # type: ignore

            return "django {0}".format(django.get_version())
        except Exception:
            return None

    @staticmethod
    def _detect_host():
        try:
            return socket.gethostname()
        except Exception:
            return None

    def _enqueue(self, event):
        if not self._ensure_runtime_ready():
            return False
        if not self.buffer:
            return False
        if self.configuration.before_send:
            event = self.configuration.before_send(event)
            if event is None:
                return False
        return self.buffer.push(event)

    def _sample(self):
        rate = float(self.configuration.sample_rate)
        if rate >= 1.0:
            return True
        if rate <= 0.0:
            return False
        return random.random() < rate

    def _ensure_runtime_ready(self):
        if not self._initialized or not (
            self.configuration and self.configuration.enabled
        ):
            return False
        if self._runtime_ready():
            return True
        with self._mutex:
            if not self._initialized or not (
                self.configuration and self.configuration.enabled
            ):
                return False
            if self._runtime_ready():
                return True
            self._build_runtime(reset_buffer=self._forked_process())
        return True

    def _build_runtime(self, reset_buffer):
        if reset_buffer or self.buffer is None:
            self.buffer = Buffer(max_size=self.configuration.max_buffer_size)
        self.transport = Transport(
            dsn=self.dsn,
            sdk_version=VERSION,
            logger=self.configuration.logger,
        )
        self.flusher = Flusher(
            buffer=self.buffer,
            transport=self.transport,
            interval=self.configuration.flush_interval,
            batch_size=self.configuration.flush_batch_size,
            logger=self.configuration.logger,
        )
        self.flusher.start()
        self._pid = os.getpid()

    def _runtime_ready(self):
        return self._pid == os.getpid() and self.flusher and self.flusher.alive()

    def _forked_process(self):
        return self._pid is not None and self._pid != os.getpid()

    def _detect_dialect(self):
        try:
            from django.db import connection  # type: ignore

            vendor = (connection.vendor or "").lower()
        except Exception:
            return "unknown"
        return _map_dialect(vendor)

    def _install_at_exit_hook(self):
        if self._at_exit_installed:
            return
        self._at_exit_installed = True

        def _on_exit():
            try:
                self.close()
            except Exception:
                pass

        atexit.register(_on_exit)


def _map_dialect(vendor):
    vendor = (vendor or "").lower()
    if "postgres" in vendor:
        return "postgres"
    if "mysql" in vendor:
        return "mysql"
    if "sqlite" in vendor:
        return "sqlite"
    if "microsoft" in vendor or "mssql" in vendor or "sqlserver" in vendor:
        return "mssql"
    return "unknown"


def _compact(d):
    """Drop keys whose value is None (mirrors Ruby Hash#compact)."""
    return {k: v for k, v in d.items() if v is not None}
