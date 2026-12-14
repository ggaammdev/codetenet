"""Logging filters of the orders service.

The load balancer calls the health endpoints every few seconds. Their access
log lines drown out the useful ones, so they are dropped before they are
written.
"""

import logging

HEALTH_CHECK_PATHS = frozenset({"/healthz", "/readyz"})
ACCESS_LOGGER = "uvicorn.access"


class HealthCheckFilter(logging.Filter):
    """Drops the access log records of the health endpoints."""

    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn logs (client, method, path, HTTP version, status) as the arguments.
        args = record.args if isinstance(record.args, tuple) else ()
        path = args[2] if len(args) > 2 else None
        return path not in HEALTH_CHECK_PATHS


def install_health_check_filter() -> None:
    """Add the filter to the access logger, once."""
    access_logger = logging.getLogger(ACCESS_LOGGER)
    for existing in access_logger.filters:
        if isinstance(existing, HealthCheckFilter):
            return
    access_logger.addFilter(HealthCheckFilter())
