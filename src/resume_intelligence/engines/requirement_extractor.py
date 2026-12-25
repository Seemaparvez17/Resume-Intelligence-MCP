
"""Extract structured requirements from job descriptions."""

import re

from resume_intelligence.engines.taxonomy import TERMS, find_terms
from resume_intelligence.models.job import (
    JobPosting,
    JobRequirement,
    RequirementType,
)

REQUIRED_HEADINGS = {
    "requirements",
    "required qualifications",
    "minimum qualifications",
    "basic qualifications",
    "what you will need",
    "what you'll need",
    "what we are looking for",
    "what we're looking for",
    "qualifications",
    "qualifications and skills",
    "education and experience",
    "education & experience",
    "knowledge and skills",
    "knowledge & skills",
    "who we're looking for",
    "who we are looking for",
    "your qualifications",
    "you will need",
    "you'll bring",
    "what you bring",
    "about you",
    "about the candidate",
    "your background",
    "who you are",
    "the ideal candidate",
    "what we expect",
    "required skills",
    "required experience",
    "minimum requirements",
    "basic requirements",
}

PREFERRED_HEADINGS = {
    "preferred qualifications",
    "desired qualifications",
    "nice to have",
    "nice-to-have",
    "additional qualifications",
    "preferred skills",
    "bonus qualifications",
    "special attributes",
    "additional skills",
    "preferred experience",
}

RESPONSIBILITY_HEADINGS = {
    "responsibilities",
    "what you will do",
    "what you'll do",
    "key responsibilities",
    "job responsibilities",
    "role overview",
    "duties",
    "your responsibilities",
    "in this role",
    "how you will contribute",
    "your impact",
    "what you will work on",
    "what you will be doing",
    "day to day",
    "position responsibilities",
    "key duties",
    "what you will be responsible for",
}


# Headings that vary in wording. Preferred is checked first because "Preferred
# Qualifications" also contains a word that marks required sections.
_PREFERRED_PATTERN = re.compile(
    r"^(?:nice[- ]to[- ]haves?|good to have|bonus(?: points| skills)?(?: if.*)?|pluses|plus points|"
    r"extra credit|(?:strongly |highly )?(?:preferred|desired|desirable|optional|additional)"
    r"(?: (?:qualifications?|skills?|experience|requirements?|attributes?|education|"
    r"knowledge|and|&))*|"
    r"(?:it'?s a plus if|what would make you stand out|what will set you apart|"
    r"you might also have|even better if).*)$"
)
_REQUIRED_PATTERN = re.compile(
    r"^(?:must[- ]haves?|required|minimum|requirements?|prerequisites|"
    r"(?:(?:job|key|core|basic|minimum|essential|technical|professional|required|general|position|"
    r"role|your|education|educational|skills?|experience|knowledge|qualifications?|requirements?|"
    r"abilities|competencies|and|&|,|/) ?)*"
    r"(?:qualifications?|skills?|requirements?|experience|competencies|abilities)|"
    r"(?:what|who|skills|experience|things) (?:you(?:'ll| will)? (?:need|bring|have|are|offer)|"
    r"we(?:'re| are)? (?:look(?:ing)? for|need|require|expect))\b.*|"
    r"(?:you have|you are|you should have|to succeed|to be successful|your profile|your skills|"
    r"education|languages|licenses|certifications|"
    r"we'?d love to (?:hear|see|meet).*|the skills|ideal candidate)(?: .{0,30})?)$"
)
_RESPONSIBILITY_PATTERN = re.compile(
    r"^(?:(?:(?:key|core|main|primary|essential|job|role|position|your|the|and|&|roles?) ?)*"
    r"(?:responsibilities|duties|functions|accountabilities|role|job|position)"
    r"(?: (?:description|overview|and|&|duties|responsibilities))*|"
    r"what you(?:'ll| will|'ll be| will be)? (?:do|doing|own|build|work|deliver|be)\b.*|"
    r"(?:a |your )?(?:typical )?day[- ](?:to[- ]day|in the life).*|"
    r"(?:in this role|as an? .+),? you(?:'ll| will)|the opportunity|"
    r"(?:how you(?:'ll| will)|your) (?:make an )?(?:contribute|impact|mission).*)$"
)
_OTHER_PATTERN = re.compile(
    r"^(?:(?:about|why|life at|meet|join) (?:us|the (?:company|team|organization)|our|you'?ll|"
    r"[a-z0-9 &.]{1,30})|benefits?\b.*|perks\b.*|compensation\b.*|salary\b.*|pay\b.*|"
    r"(?:our )?(?:benefits|culture|values|mission|team|story|company|commitment)|"
    r"what we (?:offer|do|provide|believe)\b.*|we offer|total rewards|"
    r"equal (?:opportunity|employment)"
    r"\b.*|eeo\b.*|diversity\b.*|how to apply|application (?:process|instructions)|"
    r"(?:interview|hiring) process|location|job (?:type|details|summary|location)|"
    r"(?:lab|position|company|team|job|role) summary|disclaimer|privacy\b.*|additional information|"
    r"work (?:environment|location|schedule|authorization)|physical (?:demands|requirements)|"
    r"legal\b.*|accommodations?\b.*|company (?:overview|description)|overview|schedule|start date)$"
)
_BOILERPLATE = re.compile(
    r"equal (?:opportunity|employment)|without regard to|reasonable accommodation|"
    r"protected veteran|e-verify|click (?:here|apply)|apply (?:now|today)|"
    r"cookie|all rights reserved", re.IGNORECASE,
)
_OPTIONAL_ITEM = re.compile(
    r"\b(?:is|are|would be|considered|as) an? (?:big |huge |strong |definite )?(?:plus|bonus|asset|"
    r"advantage)\b|\bnice[- ]to[- ]have\b|\b(?:is |are |strongly |highly )?(?:preferred|desirable)"
    r"[.)]*$|[(,]\s*(?:a )?plus[).]*$|^(?:preferred|bonus|ideally)\b",
    re.IGNORECASE,
)
_REQUIREMENT_CUE = re.compile(
    r"\b\d{1,2}\s*\+?\s*(?:years?|yrs?)\b|\bexperience (?:with|in|using|building|working)\b|"
    r"\b(?:proficien\w+|fluen\w+|expertise|familiar\w*|knowledge|understanding|background) "
    r"(?:with|in|of)\b|\bmust (?:have|be)\b|\b(?:is|are) required\b|\bability to\b|"
    r"\b(?:bachelor|master|ph\.?d|degree in)\b|\bskills? in\b|\bstrong \w+ skills\b|"
    r"\bskills? are\b",
    re.IGNORECASE,
)
_DUTY_CUE = re.compile(
    r"^(?:you will|you'll|you’ll|the (?:candidate|successful candidate|role) will|"
    r"responsible for)\b",
    re.IGNORECASE,
)
_BULLET = re.compile(
    r"^\s*(?:(?:-(?!-)|\*(?!\*)|[•▪◦‣●○■·–➢✓\uf0b7])\s*|\d{1,2}[.)]\s+|[oO]\s{2,})(?=\S)"
)
_INLINE_HEADING = re.compile(
    r"(?:(?<=^)|(?<=[.;!?]\s)|(?<=\s{2}))"
    r"((?:[A-Z][\w'’&/-]*)(?:\s+(?:[\w'’&/-]+)){0,4})\s*:\s+(?=\S)"
)


def normalize_heading(line: str) -> str:
    """Normalize a possible job-description heading."""
    heading = line.strip().lower().replace("’", "'").replace("‘", "'")
    heading = re.sub(r"^#{1,6}\s*", "", heading)
    heading = re.sub(r"[*_`]", "", heading)
    heading = re.sub(r"\s*\([^)]*\)\s*:?$", "", heading)
    heading = re.sub(r"[:?!.…\s-]+$", "", heading)
    return re.sub(r"\s+", " ", heading).strip()


def classify_heading(line: str) -> RequirementType | None:
    """Classify a job-description section heading."""
    heading = normalize_heading(line)
    if not heading or len(heading) > 70:
        return None

    if heading in REQUIRED_HEADINGS:
        return RequirementType.REQUIRED
    if heading in PREFERRED_HEADINGS:
        return RequirementType.PREFERRED
    if heading in RESPONSIBILITY_HEADINGS:
        return RequirementType.RESPONSIBILITY

    # Longer variants need the look of a heading; a sentence can start the same way.
    if len(heading.split()) > 9 or line.strip().endswith((".", ",", ";")):
        return None
    if _PREFERRED_PATTERN.match(heading):
        return RequirementType.PREFERRED
    if _REQUIRED_PATTERN.match(heading):
        return RequirementType.REQUIRED
    if _RESPONSIBILITY_PATTERN.match(heading):
        return RequirementType.RESPONSIBILITY
    return None


def _is_other_heading(line: str) -> bool:
    """Recognize sections such as Benefits that hold no requirements."""
    heading = normalize_heading(line)
    return (
        0 < len(heading.split()) <= 8
        and not line.strip().endswith((".", ",", ";"))
        and _OTHER_PATTERN.match(heading) is not None
    )


def clean_bullet(line: str) -> str:
    """Remove common bullet and numbering prefixes."""
    return _BULLET.sub("", line, count=1).strip()


def extract_bullet_items(text: str) -> list[str]:
    """Extract bullet-style statements from a section."""
    items = []

    for line in text.splitlines():
        cleaned = clean_bullet(line)
        if cleaned and cleaned != line.strip():
            items.append(cleaned)

    return items


def extract_keywords(text: str) -> list[str]:
    """Extract specific technical terms that can be matched independently."""
    found = {term.name for term in find_terms(text)}
    return [name for name in TERMS if name in found]


def _prepare_lines(description: str) -> list[str]:
    """Undo common copy-and-paste damage before looking for sections."""
    lines: list[str] = []
    for raw_line in description.replace("\r\n", "\n").replace("\xa0", " ").split("\n"):
        # Several bullets pasted onto one line.
        parts = re.split(r"(?<=\S)\s+(?=(?:[•▪◦‣●■]|·\s)\s*\S)", raw_line)
        for part in parts:
            position = 0
            for match in _INLINE_HEADING.finditer(part):
                name = match.group(1)
                if classify_heading(name) or _is_other_heading(name):
                    if part[position : match.start()].strip():
                        lines.append(part[position : match.start()].rstrip())
                    lines.append(f"{name}:")
                    position = match.end()
            if part[position:].strip() or not position:
                lines.append(part[position:])
    return lines


def _sentences(text: str) -> list[str]:
    """Split prose into sentences without breaking "e.g." or "B.S."."""
    parts = re.split(r"(?:(?<=[a-z0-9)+#%][.;!?])|(?<=[A-Z][A-Z][.;!?]))\s+(?=[A-Z0-9])", text)
    merged: list[str] = []
    for part in parts:
        if merged and re.search(r"\b(?:e\.g|i\.e|etc|vs|inc|sr|jr)\.$", merged[-1], re.IGNORECASE):
            merged[-1] += f" {part}"
        else:
            merged.append(part)
    return [part.strip() for part in merged if part.strip()]


def _continues(previous: str, previous_raw: str, line: str, indented: bool) -> bool:
    """Decide whether a line without a bullet finishes the previous item."""
    if previous.endswith((".", "!", "?", ";", ":")):
        return line[0].islower()
    return (
        line[0].islower()
        or indented
        or bool(re.search(r"(?:,|\b(?:and|or|with|of|in|for|to|the|a|an|as|on|by))$", previous))
        or (len(previous_raw) >= 70 and not _REQUIREMENT_CUE.search(line))
    )


def _infer_requirements(lines: list[str]) -> dict[RequirementType, list[str]]:
    """Find requirement statements in a description without recognizable headings."""
    found: dict[RequirementType, list[str]] = {kind: [] for kind in RequirementType}
    for line in lines:
        for sentence in _sentences(clean_bullet(line)):
            if _BOILERPLATE.search(sentence):
                continue
            if _DUTY_CUE.match(sentence):
                found[RequirementType.RESPONSIBILITY].append(sentence)
            elif _REQUIREMENT_CUE.search(sentence):
                found[RequirementType.REQUIRED].append(sentence)
    return found


def extract_requirements(
    description: str,
    title: str,
    company: str | None = None,
) -> JobPosting:
    """Extract structured job requirements from section headings."""
    sections: dict[RequirementType, list[str]] = {kind: [] for kind in RequirementType}
    warnings: list[str] = []
    skipped: list[str] = []
    lines = _prepare_lines(description)

    current_section: RequirementType | None = None
    skipping: str | None = None
    previous_raw = ""
    previous_bullet_indent: int | None = None
    prefix = ""

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            previous_raw = ""
            continue

        cleaned = clean_bullet(raw_line)
        is_bullet = cleaned != line
        indent = len(raw_line) - len(raw_line.lstrip())

        heading_type = None if is_bullet else classify_heading(line)
        if heading_type:
            current_section, skipping, prefix = heading_type, None, ""
            previous_raw = ""
            continue

        looks_like_heading = not is_bullet and (
            line.startswith("#")
            or bool(re.fullmatch(r"\*\*[^*]+\*\*:?", line))
            or (len(line) < 80 and line.endswith(":"))
        )
        lead_in = cleaned.endswith(":") and current_section is not None and (
            is_bullet or bool(_REQUIREMENT_CUE.search(cleaned))
        )
        if not is_bullet and not lead_in and (looks_like_heading or _is_other_heading(line)):
            # Stop at any other heading so unrelated sections are not misfiled.
            current_section, skipping, prefix = None, normalize_heading(line), ""
            continue

        if current_section is None:
            if skipping and not _OTHER_PATTERN.match(skipping) and _REQUIREMENT_CUE.search(line):
                skipped.append(skipping)
            continue
        if not cleaned or _BOILERPLATE.search(cleaned):
            previous_raw = ""
            continue
        if lead_in:
            # "Experience with the following:" gives meaning to the items below it.
            stem = re.sub(
                r"\s*(?:(?:one or more|any|some|all) of )?(?:the following|these)?"
                r"(?: (?:areas|technologies|tools|skills))?\s*:$", "", cleaned)
            prefix = f"{stem} " if re.search(r"(?:with|in|of|using)$", stem) else ""
            previous_raw, previous_bullet_indent = "", indent
            continue

        items = sections[current_section]
        if not is_bullet and items and previous_raw:
            deeper = previous_bullet_indent is not None and indent > previous_bullet_indent
            if _continues(items[-1], previous_raw, cleaned, deeper):
                items[-1] = f"{items[-1]} {cleaned}"
                previous_raw = line
                continue
        if prefix and (previous_bullet_indent is None or indent > previous_bullet_indent
                       or not is_bullet):
            items.append(f"{prefix}{cleaned}")
        else:
            prefix = ""
            items.extend([cleaned] if is_bullet else _sentences(cleaned))
            previous_bullet_indent = indent if is_bullet else None
        previous_raw = line

    if not any(sections.values()):
        sections = _infer_requirements(lines)
        if any(sections.values()):
            warnings.append(
                "No requirement headings were recognized in the job description. Requirements "
                "were inferred from individual sentences, so check that none are missing."
            )
    for name in dict.fromkeys(skipped):
        warnings.append(
            f"The job description section '{name}' was not analyzed because its heading was not "
            "recognized. Rename it to 'Requirements' or 'Preferred Qualifications' to include it."
        )

    # "Kubernetes is a plus" is optional even under a Requirements heading.
    required = []
    for item in sections[RequirementType.REQUIRED]:
        if _OPTIONAL_ITEM.search(item):
            sections[RequirementType.PREFERRED].append(item)
        else:
            required.append(item)
    sections[RequirementType.REQUIRED] = required

    def build_items(
        items: list[str],
        requirement_type: RequirementType,
        prefix: str,
    ) -> list[JobRequirement]:
        # Preserve order while removing duplicate statements.
        unique_items = list(dict.fromkeys(items))

        return [
            JobRequirement(
                id=f"{prefix}-{index}",
                description=item,
                requirement_type=requirement_type,
                keywords=extract_keywords(item),
            )
            for index, item in enumerate(unique_items, start=1)
        ]

    return JobPosting(
        title=title,
        company=company,
        description=description,
        requirements=build_items(
            sections[RequirementType.REQUIRED], RequirementType.REQUIRED, "REQ"
        ),
        preferred_qualifications=build_items(
            sections[RequirementType.PREFERRED], RequirementType.PREFERRED, "PREF"
        ),
        responsibilities=build_items(
            sections[RequirementType.RESPONSIBILITY], RequirementType.RESPONSIBILITY, "RESP"
        ),
        warnings=warnings,
    )
