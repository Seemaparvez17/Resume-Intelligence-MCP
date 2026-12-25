"""Checks for degree and years-of-experience requirements."""

import re
from dataclasses import dataclass
from datetime import date

from resume_intelligence.engines.dates import to_month_index
from resume_intelligence.models.resume import Education, WorkExperience

_LEVELS = (
    (5, "doctorate", re.compile(r"\bPh\.?\s?D\b\.?|\b[Dd]octor(?:ate|al)\b|\bDoctor of\b")),
    (4, "master's degree", re.compile(
        r"\b[Mm]aster(?:['’]?s)?\b(?=\s+(?:degree|of|in|or|and|student|program|\()|['’,/.)]|$)"
        r"|\bM\.\s?(?:S|A|Sc|Eng)\b\.?|\b(?:MS|MSc|MEng|MBA|MCA|MSE)\b(?!\s*(?:Office|Excel|Word))"
        r"|\bM\.?\s?Tech\b")),
    (3, "bachelor's degree", re.compile(
        r"\b[Bb]achelor(?:['’]?s)?\b|\bB\.\s?(?:S|A|E|Sc|Eng)\b\.?|\b(?:BS|BA|BSc|BEng|BCA|BSE)\b"
        r"|\bB\.?\s?Tech\b|\b[Uu]ndergraduate degree\b|\b(?:four|4)-year degree\b")),
    (2, "associate degree", re.compile(r"\b[Aa]ssociate(?:['’]?s)?(?= degree| of)\b")),
    (1, "high school diploma", re.compile(r"\b[Hh]igh [Ss]chool\b|\bGED\b")),
)
_FIELDS = {
    "computer science": "technical", "computer engineering": "technical",
    "software engineering": "technical", "electrical engineering": "technical",
    "information technology": "technical", "information systems": "technical",
    "data science": "technical", "artificial intelligence": "technical",
    "machine learning": "technical", "cybersecurity": "technical", "statistics": "technical",
    "mathematics": "technical", "physics": "technical", "engineering": "technical",
    "ai": "technical", "business administration": "business", "business": "business",
    "finance": "business", "accounting": "business", "economics": "business",
    "marketing": "business", "biology": "life", "chemistry": "life", "nursing": "health",
    "public health": "health", "psychology": "social", "design": "design",
    "communications": "social",
}
_CLAUSE_END = re.compile(
    r"[;]|\.(?=\s|$)|\s(?:and|plus|with)\s+(?=\d|strong|hands|proven|experience|at least)"
    r"|,?\s+or\s+equivalent", re.IGNORECASE,
)
_IN_PROGRESS = re.compile(
    r"\b(?:expected|anticipated|candidate|pursuing|present|current|in progress|ongoing)\b",
    re.IGNORECASE,
)
_NUMBER_WORDS = {
    word: number for number, word in enumerate(
        ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), start=1
    )
}
_YEARS = re.compile(
    rf"\b(?P<low>\d{{1,2}}|{'|'.join(_NUMBER_WORDS)})(?:\s*\(\d+\))?\s*(?:\+|plus|or more)?"
    r"(?:\s*(?:-|–|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b['’]?(?!\s*(?:old|of age))",
    re.IGNORECASE,
)


@dataclass
class DegreeRequirement:
    level: int
    label: str
    fields: list[str]
    related_allowed: bool
    pursuing: bool
    start: int
    end: int


@dataclass
class YearsRequirement:
    years: int
    start: int
    end: int


@dataclass
class DegreeResult:
    status: str  # "met", "related", "partial", or "none"
    note: str
    education: Education | None = None


def parse_degree(text: str) -> DegreeRequirement | None:
    """Find the minimum degree a requirement asks for."""
    found = [
        (level, label, match)
        for level, label, pattern in _LEVELS
        if (match := pattern.search(text))
    ]
    if not found:
        return None
    level, label, _ = min(found, key=lambda item: item[0])
    start = min(match.start() for _, _, match in found)
    last = max(match.end() for _, _, match in found)
    clause = _CLAUSE_END.search(text, last)
    end = clause.start() if clause else len(text)
    subject = text[last:end].lower()
    fields: list[str] = []
    for name in _FIELDS:
        if re.search(rf"\b{re.escape(name)}\b", subject) and not any(name in f for f in fields):
            fields.append(name)
    return DegreeRequirement(
        level=level,
        label=label,
        fields=fields,
        related_allowed=bool(re.search(r"\b(?:related|similar|relevant|stem)\b", subject)),
        pursuing=bool(re.search(r"\b(?:pursuing|enrolled|student)\b", text, re.IGNORECASE)),
        start=start,
        end=end,
    )


def _level_of(text: str) -> int:
    return max((level for level, _, pattern in _LEVELS if pattern.search(text)), default=0)


def _in_progress(education: Education, today: date) -> bool:
    text = " ".join([education.degree, education.graduation_date or "", *education.details])
    if _IN_PROGRESS.search(text):
        return True
    finished = to_month_index(education.graduation_date, today, end=True)
    return finished is not None and finished > today.year * 12 + today.month


def check_degree(
    requirement: DegreeRequirement, education: list[Education], today: date
) -> DegreeResult:
    """Compare the required degree with the education section."""
    order = {"met": 3, "related": 2, "partial": 1, "none": 0}
    best = DegreeResult("none", f"no {requirement.label} was found in the education section")
    for item in education:
        level = _level_of(item.degree)
        if not level:
            continue
        subject = f"{item.degree} {item.field_of_study or ''}".lower()
        kinds = {
            kind for name, kind in _FIELDS.items() if re.search(rf"\b{re.escape(name)}\b", subject)
        }
        wanted = {_FIELDS[name] for name in requirement.fields}
        named = any(re.search(rf"\b{re.escape(name)}\b", subject) for name in requirement.fields)
        progress = _in_progress(item, today)

        if level < requirement.level:
            result = DegreeResult(
                "partial",
                f"the resume lists {item.degree}, below the {requirement.label} requested",
            )
        elif progress and not requirement.pursuing:
            result = DegreeResult("partial", f"{item.degree} appears to be in progress")
        elif requirement.pursuing and not progress:
            result = DegreeResult(
                "partial",
                f"{item.degree} meets the level, but the resume does not show current enrollment",
            )
        elif named or not requirement.fields:
            result = DegreeResult("met", f"the resume lists {item.degree}")
        elif requirement.related_allowed and kinds & wanted:
            result = DegreeResult(
                "related", f"{item.degree} is in a field related to the ones requested"
            )
        else:
            result = DegreeResult(
                "partial", f"{item.degree} meets the level, but in a different field"
            )
        result.education = item
        if order[result.status] > order[best.status]:
            best = result
    return best


def parse_years(text: str) -> YearsRequirement | None:
    """Find a minimum number of years of experience."""
    match = _YEARS.search(text)
    if not match:
        return None
    low = match["low"].lower()
    years = _NUMBER_WORDS.get(low) or int(low)
    return YearsRequirement(years, match.start(), match.end()) if years else None


def years_in(positions: list[WorkExperience], today: date) -> float:
    """Total time covered by positions, counting overlapping periods once."""
    months: set[int] = set()
    now = today.year * 12 + today.month
    for position in positions:
        start = to_month_index(position.start_date, today)
        end = to_month_index(position.end_date, today, end=True)
        if start is not None and end is not None:
            months.update(range(start, min(end, now) + 1))
    return round(len(months) / 12, 1)
