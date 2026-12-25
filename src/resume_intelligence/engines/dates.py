"""Recognition of the dates and date ranges used in resumes."""

import re
from datetime import date

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_SEASONS = {"winter": 1, "spring": 3, "summer": 6, "fall": 9, "autumn": 9}
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|winter|spring|summer|fall|autumn)"
)
_POINT = rf"(?:{_MONTH}\.?,?\s*(?:19|20)\d{{2}}|\d{{1,2}}/(?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
_NOW = r"(?:present|current|now|ongoing|today)"
_PREFIX = r"(?:(?:expected|anticipated|graduating|graduated|since)\s*:?\s*)?"

DATE_RANGE = re.compile(
    rf"\(?\b(?P<start>{_POINT}|{_MONTH})\s*(?:-|–|—|\bto\b|\buntil\b)\s*"
    rf"(?P<end>{_POINT}|{_NOW})\b\)?",
    re.IGNORECASE,
)
DATE_POINT = re.compile(rf"\(?\b{_PREFIX}{_POINT}\b\)?", re.IGNORECASE)


def find_date(text: str) -> tuple[str, str | None, str | None] | None:
    """Return the matched text, start, and end of the first date or range."""
    match = DATE_RANGE.search(text)
    if match:
        return match.group(0), match["start"], match["end"]
    match = DATE_POINT.search(text)
    if match:
        return match.group(0), None, match.group(0).strip("() ")
    return None


def to_month_index(value: str | None, today: date, *, end: bool = False) -> int | None:
    """Convert a written date to a month count so that durations can be compared."""
    if not value:
        return None
    lowered = value.lower()
    if re.search(_NOW, lowered):
        return today.year * 12 + today.month
    year = re.search(r"(?:19|20)\d{2}", lowered)
    if not year:
        return None
    month = re.search(r"\b(\d{1,2})/", lowered)
    if month and 1 <= int(month[1]) <= 12:
        number = int(month[1])
    else:
        # A bare year is read conservatively so that experience is never overstated.
        number = 1 if end else 12
        for index, name in enumerate(_MONTHS, start=1):
            if re.search(rf"\b{name}", lowered):
                number = index
        for name, index in _SEASONS.items():
            if name in lowered:
                number = index
    return int(year[0]) * 12 + number
