from datetime import datetime
from zoneinfo import ZoneInfo


def _to_minutes(hhmm: str) -> int | None:
    for fmt in ("%H:%M", "%I:%M %p"):
        try:
            parsed = datetime.strptime(hhmm.strip(), fmt)
            return parsed.hour * 60 + parsed.minute
        except (ValueError, AttributeError):
            continue
    return None


def is_open_at(
    opening_time: str,
    closing_time: str,
    operating_days: list[str],
    day_name: str,
    time_str: str,
) -> bool:
    if day_name not in operating_days:
        return False

    open_m = _to_minutes(opening_time)
    close_m = _to_minutes(closing_time)
    check_m = _to_minutes(time_str)
    if open_m is None or close_m is None or check_m is None:
        return False

    if open_m <= close_m:
        return open_m <= check_m <= close_m
    return check_m >= open_m or check_m <= close_m


def resolve_check_datetime(
    config_timezone: str, day_name: str | None, time_str: str | None
) -> tuple[str, str]:
    now = datetime.now(ZoneInfo(config_timezone))
    return day_name or now.strftime("%A"), time_str or now.strftime("%H:%M")