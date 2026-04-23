import logging
import time

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.shared.config.settings import settings

logger = logging.getLogger("app.sql")

engine = create_async_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)


if settings.SQL_SLOW_QUERY_THRESHOLD_MS > 0:
    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        conn.info.setdefault("query_start_time", []).append(time.perf_counter())


    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        start_times = conn.info.get("query_start_time")
        if not start_times:
            return

        elapsed_ms = (time.perf_counter() - start_times.pop()) * 1000
        if elapsed_ms < settings.SQL_SLOW_QUERY_THRESHOLD_MS:
            return

        normalized_statement = " ".join(statement.split())
        if len(normalized_statement) > 600:
            normalized_statement = f"{normalized_statement[:597]}..."

        logger.warning(
            "slow_query duration_ms=%.2f threshold_ms=%s rowcount=%s executemany=%s statement=%s",
            elapsed_ms,
            settings.SQL_SLOW_QUERY_THRESHOLD_MS,
            cursor.rowcount,
            executemany,
            normalized_statement,
        )

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
