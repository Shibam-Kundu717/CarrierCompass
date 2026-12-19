"""System clock context and deterministic answers for common time questions."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "Asia/Kolkata"
TIMEZONE_ALIASES = {
    "india": "Asia/Kolkata", "indian": "Asia/Kolkata", "ist": "Asia/Kolkata",
    "kolkata": "Asia/Kolkata", "london": "Europe/London", "uk": "Europe/London",
    "britain": "Europe/London", "utc": "UTC", "gmt": "UTC",
    "new york": "America/New_York", "eastern": "America/New_York",
    "los angeles": "America/Los_Angeles", "pacific": "America/Los_Angeles",
    "tokyo": "Asia/Tokyo", "sydney": "Australia/Sydney",
    "paris": "Europe/Paris", "berlin": "Europe/Berlin", "dubai": "Asia/Dubai",
}


def get_current_time(timezone_name: str = DEFAULT_TIMEZONE) -> dict[str, str]:
    """Return a fresh, timezone-aware clock snapshot."""
    now = datetime.now(ZoneInfo(timezone_name))
    return {
        "date": now.strftime("%d %B %Y"),
        "time": now.strftime("%I:%M:%S %p"),
        "day": now.strftime("%A"),
        "timezone": timezone_name,
        "iso": now.isoformat(),
    }


def clock_context() -> str:
    snapshot = get_current_time()
    return (
        "Current system clock (fresh for this request): "
        f"date={snapshot['date']}; time={snapshot['time']}; weekday={snapshot['day']}; "
        f"timezone={snapshot['timezone']}; ISO timestamp={snapshot['iso']}. "
        "Use this context for time-sensitive answers; do not infer the current date or time from memory."
    )


def add_clock_context(prompt: str | None) -> str:
    context = clock_context()
    return f"{prompt.strip()}\n\n{context}" if prompt and prompt.strip() else context


def _target_timezone(question: str) -> str | None:
    match = re.search(r"\b(?:in|for)\s+([a-z]+(?:/[a-z_+-]+)?(?:\s+[a-z]+)?)\s*\??$", question, re.I)
    if not match:
        return DEFAULT_TIMEZONE
    requested = match.group(1)
    normalized = requested.lower()
    if normalized in TIMEZONE_ALIASES:
        return TIMEZONE_ALIASES[normalized]
    return requested.replace(" ", "_")


def deterministic_time_answer(question: str) -> str | None:
    """Answer narrowly-scoped clock/date arithmetic questions; return None otherwise."""
    q = question.strip().lower()
    if not q or re.search(r"\b(price|news|weather|stock|market|program|code|function|latest)\b", q):
        return None
    cue = re.search(r"\b(time|date|days?|yesterday|tomorrow|hours?|minutes?)\b", q)
    if not cue or not re.search(r"\b(what|when|how|today|current|right now|after|in|before|ago|yesterday|tomorrow)\b", q):
        return None
    tz_name = _target_timezone(question)
    try:
        zone = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        return f"I can give the time if you specify a recognized timezone for '{tz_name}'."
    now = datetime.now(ZoneInfo(DEFAULT_TIMEZONE)).astimezone(zone)

    date_strings = re.findall(
        r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}\s+[a-z]{3,9}\s+\d{4}|[a-z]{3,9}\s+\d{1,2},?\s+\d{4})\b",
        q,
        re.I,
    )
    if len(date_strings) >= 2 and re.search(r"\b(days?|dates?)\b", q):
        parsed: list[date] = []
        for value in date_strings[:2]:
            parsed_date = None
            for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%B %d, %Y", "%b %d %Y", "%b %d, %Y"):
                try:
                    parsed_date = datetime.strptime(value.replace(",", ""), fmt).date()
                    break
                except ValueError:
                    pass
            if parsed_date is None:
                return None
            parsed.append(parsed_date)
        return f"There are {abs((parsed[1] - parsed[0]).days)} days between {parsed[0].strftime('%d %B %Y')} and {parsed[1].strftime('%d %B %Y')}."

    delta_match = re.search(r"\b(after|in|before|ago)\s+(\d+)\s+(hours?|minutes?)\b", q)
    if delta_match:
        amount = int(delta_match.group(2))
        unit = delta_match.group(3).startswith("hour")
        delta = timedelta(hours=amount) if unit else timedelta(minutes=amount)
        result = now + (delta if delta_match.group(1) in {"after", "in"} else -delta)
        return f"It will be {result.strftime('%I:%M:%S %p')} on {result.strftime('%d %B %Y')} ({result.strftime('%A')}), {tz_name}."

    if "yesterday" in q or "tomorrow" in q:
        result = now + timedelta(days=-1 if "yesterday" in q else 1)
        return f"{'Yesterday' if 'yesterday' in q else 'Tomorrow'} was {result.strftime('%d %B %Y')} ({result.strftime('%A')}) in {tz_name}."
    if re.search(r"\b(day|weekday)\b", q) and not re.search(r"\btime\b", q):
        return f"Today is {now.strftime('%A')}, {now.strftime('%d %B %Y')} ({tz_name})."
    if re.search(r"\b(date|today)\b", q) and not re.search(r"\btime\b", q):
        return f"Today's date is {now.strftime('%d %B %Y')} ({now.strftime('%A')}), {tz_name}."
    if re.search(r"\btime\b", q):
        return f"It is currently {now.strftime('%I:%M:%S %p')} on {now.strftime('%d %B %Y')} ({now.strftime('%A')}), {tz_name}."
    return None
