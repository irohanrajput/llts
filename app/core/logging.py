"""Logging setup. Call setup_logging() once at startup, then use get_logger(__name__)."""

import logging

from app.core.config import settings

# they log every TLS handshake and chunk at DEBUG — ours is the signal, theirs is not
NOISY = ("httpx", "httpcore", "google_genai", "asyncio", "urllib3", "sqlalchemy.engine")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.DEBUG if settings.env == "local" else logging.INFO,
        format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
    )
    for name in NOISY:
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
