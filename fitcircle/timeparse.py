import re
from datetime import date, datetime, timedelta

AR_NUMBERS = {"صفر": 0, "واحد": 1, "وحدة": 1, "اتنين": 2, "اثنين": 2, "تلاتة": 3, "ثلاثة": 3,
              "أربعة": 4, "اربعة": 4, "أربع": 4, "خمسة": 5, "ستة": 6, "سبعة": 7,
              "تمانية": 8, "ثمانية": 8, "تسعة": 9, "عشرة": 10, "حدعش": 11, "طنعش": 12}
WEEKDAYS = {"الاثنين": 0, "الإثنين": 0, "monday": 0, "الثلاثاء": 1, "tuesday": 1,
            "الأربعاء": 2, "الاربعاء": 2, "wednesday": 2, "الخميس": 3, "thursday": 3,
            "الجمعة": 4, "friday": 4, "السبت": 5, "saturday": 5, "الأحد": 6, "الاحد": 6, "sunday": 6}


def normalize_digits(value: str) -> str:
    return value.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))


def resolve_date(expression: str | None, today: date) -> date | None:
    if not expression:
        return None
    value = expression.strip().lower()
    if any(x in value for x in ("بعد بكرا", "بعد بكرة", "day after tomorrow")):
        return today + timedelta(days=2)
    if any(x in value for x in ("بكرا", "بكرة", "tomorrow")):
        return today + timedelta(days=1)
    if value in ("اليوم", "today") or " today" in f" {value}":
        return today
    for name, weekday in WEEKDAYS.items():
        if name in value:
            delta = (weekday - today.weekday()) % 7
            return today + timedelta(days=delta)
    return None


def parse_time(expression: str | None) -> tuple[str | None, dict]:
    if not expression:
        return None, {}
    raw = normalize_digits(expression.strip().lower())
    period = None
    meridiem = None
    if "evening" in raw or "المسا" in raw or "مساء" in raw or "بالليل" in raw:
        period = (17 * 60, 22 * 60 + 30)
        meridiem = "pm"
    elif "afternoon" in raw or "العصر" in raw:
        period = (13 * 60, 18 * 60)
        meridiem = "pm"
    elif "morning" in raw or "الصبح" in raw or "صباح" in raw:
        period = (8 * 60, 12 * 60)
        meridiem = "am"
    english_meridiem = re.search(r"(?<=\d)\s*(am|pm)\b", raw)
    if english_meridiem:
        meridiem = english_meridiem.group(1)
    constraint = "after" if ("بعد" in raw or "after" in raw) else None
    if period and not re.search(r"\d", raw) and not any(k in raw for k in AR_NUMBERS):
        return None, {"window_start": minutes_to_hhmm(period[0]), "window_end": minutes_to_hhmm(period[1])}
    hour = minute = None
    match = re.search(r"(?<!\d)([0-2]?\d)(?::([0-5]\d))?", raw)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2) or 0)
    else:
        for word, number in sorted(AR_NUMBERS.items(), key=lambda item: -len(item[0])):
            if word in raw:
                hour, minute = number, 0
                break
    if hour is None:
        return None, ({"window_start": minutes_to_hhmm(period[0]), "window_end": minutes_to_hhmm(period[1])} if period else {})
    if "ونص" in raw or "نص" in raw or "half" in raw:
        minute = 30
    if meridiem == "am" and hour == 12:
        hour = 0
    elif meridiem == "pm" and hour < 12:
        hour += 12
    if hour == 24:
        hour = 0
    exact = f"{hour:02d}:{minute:02d}"
    if constraint:
        return None, {"window_start": minutes_to_hhmm(hour * 60 + minute + 1), "window_end": minutes_to_hhmm(period[1] if period else 23 * 60 + 59)}
    return exact, {}


def hhmm_to_minutes(value: str) -> int:
    h, m = map(int, value.split(":"))
    return h * 60 + m


def minutes_to_hhmm(value: int) -> str:
    return f"{value // 60:02d}:{value % 60:02d}"


def is_past(day: str, start: str, now: datetime) -> bool:
    return datetime.fromisoformat(f"{day}T{start}").replace(tzinfo=now.tzinfo) < now
