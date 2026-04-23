from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.shared.config.settings import settings

BUSINESS_ZONE = ZoneInfo(settings.BUSINESS_TIMEZONE)


def to_business_day_start(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.min, tzinfo=BUSINESS_ZONE).astimezone(timezone.utc)


def to_business_day_end(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.max, tzinfo=BUSINESS_ZONE).astimezone(timezone.utc)
