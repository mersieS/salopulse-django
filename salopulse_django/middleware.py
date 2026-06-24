"""Django middleware — mirrors Ruby Salopulse::Instrumentation::RackMiddleware.

Opens/closes a per-request context, installs DB instrumentation for the request,
emits one performance event per request, and captures unhandled exceptions.
"""

from . import context as request_context
from . import sanitizer
from .client import Client


class SalopulseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.client = Client.instance()

    def __call__(self, request):
        if self.client.disabled():
            return self.get_response(request)

        endpoint = self._derive_endpoint(request)
        http_method = request.method
        request_context.start(endpoint=endpoint, http_method=http_method)

        status_code = 500
        wrapper_cm = self._db_wrapper()
        try:
            wrapper_cm.__enter__()
            response = self.get_response(request)
            status_code = getattr(response, "status_code", 200)
            return response
        finally:
            try:
                wrapper_cm.__exit__(None, None, None)
            except Exception:
                pass
            try:
                snapshot = self._request_snapshot(request)
                self.client.capture_performance(
                    endpoint=endpoint,
                    http_method=http_method,
                    duration_ms=request_context.elapsed_ms(),
                    status_code=status_code,
                    ip=snapshot["ip"],
                    request_headers=snapshot["headers"],
                    request_params=snapshot["params"],
                )
                self.client.flush_request_scope_events()
            except Exception:
                # Never let SDK errors propagate.
                pass
            request_context.clear()

    def process_exception(self, request, exception):
        """Capture unhandled exceptions raised by the view."""
        try:
            if not self.client.disabled():
                self.client.capture_exception(
                    exception, environment_data=self._environment_data(request)
                )
        except Exception:
            pass
        # Return None so Django continues its normal exception handling.
        return None

    # --- Helpers -------------------------------------------------------------

    def _db_wrapper(self):
        try:
            from django.db import connection

            from .instrumentation.db import make_wrapper

            return connection.execute_wrapper(make_wrapper(self.client))
        except Exception:
            return _NullContext()

    def _derive_endpoint(self, request):
        try:
            match = getattr(request, "resolver_match", None)
            if match and getattr(match, "view_name", None):
                return match.view_name
        except Exception:
            pass
        return getattr(request, "path", None)

    def _environment_data(self, request):
        snapshot = self._request_snapshot(request)
        return {
            "ip": snapshot["ip"],
            "headers": snapshot["headers"],
            "params": snapshot["params"],
        }

    def _request_snapshot(self, request):
        ip = None
        headers = {}
        params = {}
        try:
            meta = getattr(request, "META", {}) or {}
            ip = meta.get("REMOTE_ADDR")
            for key, value in meta.items():
                if isinstance(key, str) and key.startswith("HTTP_"):
                    name = "-".join(
                        part.capitalize() for part in key[5:].split("_")
                    )
                    headers[name] = value
        except Exception:
            pass

        try:
            get = getattr(request, "GET", None)
            post = getattr(request, "POST", None)
            if get:
                params.update(get.dict() if hasattr(get, "dict") else dict(get))
            if post:
                params.update(post.dict() if hasattr(post, "dict") else dict(post))
        except Exception:
            pass

        return {
            "ip": ip,
            "headers": sanitizer.scrub_headers(headers),
            "params": sanitizer.scrub_hash(params),
        }


class _NullContext:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False
