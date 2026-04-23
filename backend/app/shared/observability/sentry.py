import logging

from fastapi import FastAPI

from app.shared.config.settings import settings

logger = logging.getLogger(__name__)


def init_sentry(app: FastAPI) -> None:
    if not settings.SENTRY_DSN:
        return
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    except ModuleNotFoundError:
        logger.warning("sentry_skipped reason=package_missing")
        return

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,
        integrations=[
            FastApiIntegration(transaction_style="endpoint"),
            SqlalchemyIntegration(),
        ],
    )
    logger.info("sentry_enabled environment=%s", settings.ENVIRONMENT)
