"""Deterministic backend validators for dates, times, phones, services, and business hours."""

import re
from datetime import date, timedelta
from typing import Any

WEEKDAYS: dict[str, int] = {
    "monday": 0,
    "mon": 0,
    "somvar": 0,
    "tuesday": 1,
    "tue": 1,
    "mangalvar": 1,
    "wednesday": 2,
    "wed": 2,
    "budhvar": 2,
    "thursday": 3,
    "thu": 3,
    "guruvar": 3,
    "friday": 4,
    "fri": 4,
    "shukravar": 4,
    "saturday": 5,
    "sat": 5,
    "shanivar": 5,
    "sunday": 6,
    "sun": 6,
    "ravivar": 6,
}

OPEN_WEEKDAYS = {0, 1, 2, 3, 4, 5}
OPEN_HOUR = 9
CLOSE_HOUR = 18


def normalize_phone(phone: str) -> str | None:
    """Validate and normalize a 10-digit Indian phone number; return None if invalid."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10:
        return None
    return digits


def parse_date(date_text: str, *, reference_date: date | None = None) -> str | None:
    """Resolve English/Hinglish relative or explicit dates to ISO YYYY-MM-DD."""
    if not date_text:
        return None
    base = reference_date or date.today()
    lowered = date_text.strip().lower()

    if any(tok in lowered for tok in ("day after tomorrow", "parson", "parso")):
        return (base + timedelta(days=2)).isoformat()
    if any(tok in lowered for tok in ("tomorrow", "kal")):
        return (base + timedelta(days=1)).isoformat()
    if any(tok in lowered for tok in ("today", "aaj")):
        return base.isoformat()

    iso_match = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", lowered)
    if iso_match:
        try:
            year, month, day = map(int, iso_match.groups())
            return date(year, month, day).isoformat()
        except ValueError:
            return None

    dmy_match = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", lowered)
    if dmy_match:
        try:
            day, month, year = map(int, dmy_match.groups())
            return date(year, month, day).isoformat()
        except ValueError:
            return None

    for name, target_wd in WEEKDAYS.items():
        if re.search(rf"\b{name}\b", lowered):
            days_ahead = (target_wd - base.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 7
            return (base + timedelta(days=days_ahead)).isoformat()

    return None


def parse_time(time_text: str) -> str | None:
    """Resolve English/Hinglish time phrases ('11 AM', 'subah 11 baje', '16:00') to HH:MM."""
    if not time_text:
        return None
    lowered = time_text.strip().lower()

    hhmm_ampm = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lowered)
    if hhmm_ampm:
        hour = int(hhmm_ampm.group(1))
        minute = int(hhmm_ampm.group(2) or 0)
        ampm = hhmm_ampm.group(3)
        if not (1 <= hour <= 12 and 0 <= minute <= 59):
            return None
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"

    hinglish_baje = re.search(
        r"(?:(subah|dopahar|shaam|sham)\s+)?(\d{1,2})(?::(\d{2}))?\s*baje\b",
        lowered,
    )
    if hinglish_baje:
        period = hinglish_baje.group(1) or ""
        hour = int(hinglish_baje.group(2))
        minute = int(hinglish_baje.group(3) or 0)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        if period in {"shaam", "sham", "dopahar"} and 1 <= hour < 8:
            hour += 12
        elif not period and 1 <= hour <= 7:
            hour += 12
        return f"{hour:02d}:{minute:02d}"

    hhmm_24 = re.search(r"\b(\d{1,2}):(\d{2})\b", lowered)
    if hhmm_24:
        hour, minute = int(hhmm_24.group(1)), int(hhmm_24.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return f"{hour:02d}:{minute:02d}"

    return None


def resolve_service(service_text: str, services: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Map free-form English/Hinglish service phrase to the best-matching service."""
    if not service_text:
        return None
    lowered = service_text.strip().lower()
    best_svc: dict[str, Any] | None = None
    best_score = 0
    for svc in services:
        if lowered == svc["service_id"].lower() or lowered == svc["name"].lower():
            return svc
        for alias in svc.get("aliases", []):
            alias_low = alias.lower()
            if alias_low in lowered or lowered in alias_low:
                score = len(alias_low)
                if score > best_score:
                    best_score = score
                    best_svc = svc
    return best_svc


def validate_business_hours(
    date_iso: str,
    time_hhmm: str | None = None,
    *,
    reference_date: date | None = None,
) -> tuple[bool, str | None]:
    """Validate that date is not in the past, clinic is open, and time falls within 09:00-18:00."""
    try:
        parsed_date = date.fromisoformat(date_iso)
    except ValueError:
        return False, "Invalid date format. Please provide a valid date."

    today = reference_date or date.today()
    if parsed_date < today:
        return False, "Cannot book or check appointments in the past."

    if parsed_date.weekday() not in OPEN_WEEKDAYS:
        return (
            False,
            "The clinic is closed on Sundays, so we cannot book an appointment then. "
            "We are open Monday through Saturday.",
        )

    if time_hhmm is not None:
        try:
            hour, minute = map(int, time_hhmm.split(":"))
        except ValueError:
            return False, "Invalid time format. Please provide an hour like 11 AM or 4 PM."
        if hour < OPEN_HOUR or hour >= CLOSE_HOUR or (hour == CLOSE_HOUR and minute > 0):
            return False, "That time is outside clinic hours (9 AM to 6 PM)."

    return True, None
