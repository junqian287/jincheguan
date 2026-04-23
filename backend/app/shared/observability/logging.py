import logging
from logging.config import dictConfig

from app.shared.config.settings import settings


def setup_logging() -> None:
    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "standard": {
                    "format": "%(asctime)s %(levelname)s [%(name)s] %(message)s",
                }
            },
            "handlers": {
                "default": {
                    "class": "logging.StreamHandler",
                    "formatter": "standard",
                }
            },
            "root": {
                "level": settings.LOG_LEVEL,
                "handlers": ["default"],
            },
        }
    )
    logging.getLogger(__name__).info(
        "logging_configured environment=%s level=%s",
        settings.ENVIRONMENT,
        settings.LOG_LEVEL,
    )
