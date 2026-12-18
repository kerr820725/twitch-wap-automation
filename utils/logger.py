"""
Purpose: one shared log format for the whole framework.

Under pytest the format comes from pytest.ini (log_cli); this handler is only
added when the code runs outside pytest, so log lines are never printed twice.
"""
import logging

_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logging.getLogger().handlers and not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
