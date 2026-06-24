# Changelog

All notable changes to `salopulse-django` are documented here. This project
adheres to [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-06-25

### Added
- Initial release of the SaloPulse Django SDK.
- `salopulse_django.init(...)` plus `capture_exception`, `capture_message`,
  `set_user`, `set_tag`, `flush`, `close`.
- `salopulse_django.middleware.SalopulseMiddleware` — per-request context,
  one performance event per request, and unhandled-exception capture via
  `process_exception`.
- Django DB instrumentation through `connection.execute_wrapper` capturing SQL
  query text, duration and dialect (postgres/mysql/sqlite/mssql/unknown).
- N+1 detection over per-request SQL fingerprints.
- DSN parsing, bounded buffer with background flusher, urllib transport with
  retry/backoff on 5xx and 429, PII sanitizer, and deploy announcement on init.
- Wire protocol byte-compatible with the SaloPulse Ruby SDK.
