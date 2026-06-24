"""SDK error types."""


class SalopulseError(Exception):
    """Base class for all SaloPulse SDK errors."""


class InvalidDSN(SalopulseError):
    """Raised when a DSN string cannot be parsed into a valid configuration."""
