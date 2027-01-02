import logging
import sys


class RequestIDFilter(logging.Filter):
    """Ensure every log record exposes a request_id attribute."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = getattr(record, "request_id", "n/a")
        return True


def setup_logging() -> logging.Logger:
    """Set up structured logging for the application."""
    app_logger = logging.getLogger("supportrag")
    app_logger.setLevel(logging.INFO)

    if app_logger.handlers:
        return app_logger

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.INFO)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(request_id)s | %(levelname)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    handler.addFilter(RequestIDFilter())
    app_logger.addHandler(handler)
    app_logger.propagate = False

    return app_logger


logger = setup_logging()