import logging

LOGGER_NAME = "vox"


def configure_logging(level: str) -> logging.Logger:
    """Configura el logger de la aplicación para emitir una línea JSON por evento."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.propagate = False
    return logger
