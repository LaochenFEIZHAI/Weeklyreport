from datetime import date, timedelta


def week_key_from_date(value: date) -> str:
    iso = value.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def monday_from_week_key(week_key: str) -> date:
    year_part, week_part = week_key.split("-W", maxsplit=1)
    return date.fromisocalendar(int(year_part), int(week_part), 1)


def date_label(value: date) -> str:
    return f"{value.month}.{value.day}"


def week_range_label(week_key: str) -> str:
    monday = monday_from_week_key(week_key)
    sunday = monday + timedelta(days=6)
    return f"{date_label(monday)} - {date_label(sunday)}"


def week_dates(week_key: str) -> list[dict[str, str]]:
    monday = monday_from_week_key(week_key)
    return [
        {"iso": (monday + timedelta(days=offset)).isoformat(), "label": date_label(monday + timedelta(days=offset))}
        for offset in range(7)
    ]


def build_week_window(data_week_keys: list[str], pad_before: int = 3, pad_after: int = 6) -> list[str]:
    if not data_week_keys:
        return []
    sorted_keys = sorted(set(data_week_keys))
    start = monday_from_week_key(sorted_keys[0]) - timedelta(days=pad_before * 7)
    end = monday_from_week_key(sorted_keys[-1]) + timedelta(days=pad_after * 7)
    keys: list[str] = []
    cursor = start
    while cursor <= end:
        keys.append(week_key_from_date(cursor))
        cursor += timedelta(days=7)
    return keys

