"""Extract and organize evidence from PDF resumes and resume text."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from resume_intelligence.engines.dates import DATE_RANGE, find_date
from resume_intelligence.engines.pdf_text import BULLET_CHARS, read_pdf
from resume_intelligence.engines.resume_sections import (
    SECTION_ALIASES,
    clean_heading,
    normalize_heading,
)
from resume_intelligence.engines.taxonomy import find_terms, find_tools
from resume_intelligence.models.resume import (
    Certification,
    Education,
    Project,
    Publication,
    ResumeEvidence,
    ResumeProfile,
    Skill,
    WorkExperience,
)

__all__ = [
    "SECTION_ALIASES",
    "extract_candidate_name",
    "extract_pdf_text",
    "extract_pdf_text_from_bytes",
    "normalize_heading",
    "parse_resume_pdf",
    "parse_resume_text",
    "split_sections",
]

_BULLET = re.compile(rf"^\s*(?:[{re.escape(BULLET_CHARS)}]\s*|-\s+)")
_REFERENCE_NUMBER = re.compile(r"^(?:\[\d{1,3}\]|\d{1,2}[.)])\s+")
_ROLE = re.compile(
    r"\b(?:engineer|developer|scientist|intern|internship|manager|analyst|assistant|researcher|"
    r"lead|director|consultant|architect|designer|teacher|instructor|professor|lecturer|fellow|"
    r"tutor|administrator|specialist|coordinator|officer|associate|technician|representative|"
    r"nurse|accountant|programmer|president|chair|senator|secretary|treasurer|organizer|"
    r"volunteer|mentor|member|ambassador|founder|co-founder|supervisor|editor|writer|"
    r"strategist|recruiter|trainee|apprentice|co-op|head|vp|cto|ceo|sde|swe|captain|reviewer|coach|host|cashier|driver|clerk|support|"
    r"\w+(?:ologist|ician|grapher|arian|keeper|therapist|pharmacist|economist|statistician))s?\b",
    re.IGNORECASE,
)
_DEGREE = re.compile(
    r"\b(?:Ph\.?\s?D\b|Doctor(?:ate|al)?\b|Master(?:'s|s)?\b|Bachelor(?:'s|s)?\b|Associate(?:'s)?\b|"
    r"Diploma\b|High School\b|GED\b|MBA\b|M\.?\s?Tech\b|B\.?\s?Tech\b|B\.?C\.?A\b|M\.?C\.?A\b|"
    r"[BM]\.\s?(?:S|A|E|Sc|Eng)\b|[BM](?:S|A|E|Sc|Eng|SE)\b(?!\s*Office))",
)
_INSTITUTION = re.compile(
    r"\b(?:university|universidad|universit\w*|college|institute|school|academy|polytechnic)\b",
    re.IGNORECASE,
)
_COMPANY_SUFFIX = re.compile(r"\b(?:inc|llc|ltd|corp|co|gmbh|plc)\.?$", re.IGNORECASE)
_REGION = (
    r"(?:[A-Z]{2}|USA|United States|United Kingdom|Canada|India|Germany|France|Spain|Italy|"
    r"Ireland|Netherlands|Switzerland|Sweden|Norway|Denmark|Finland|Poland|Portugal|Austria|"
    r"Belgium|Israel|Turkey|Nigeria|Kenya|Egypt|South Africa|Brazil|Mexico|Argentina|Chile|"
    r"Colombia|China|Japan|South Korea|Taiwan|Singapore|Malaysia|Indonesia|Vietnam|Philippines|"
    r"Pakistan|Bangladesh|Sri Lanka|Nepal|Australia|New Zealand|Alabama|Alaska|Arizona|Arkansas|"
    r"California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|"
    r"Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|"
    r"Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|"
    r"North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|"
    r"South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|"
    r"Wyoming|Ontario|Quebec|British Columbia|Karnataka|Telangana|Maharashtra|Tamil Nadu)"
)
_LOCATION = re.compile(
    rf"^(?:[A-ZÀ-Þ][\w.'’-]*(?: [A-ZÀ-Þa-z][\w.'’-]*){{0,3}}(?:,\s*{_REGION}){{1,2}}"
    r"|(?i:remote|hybrid|on-?site))(?:\s*\((?i:remote|hybrid|on-?site)\))?$"
)
_TECH_LABEL = re.compile(
    r"^(?:technologies|technology|tech stack|tech|tools|stack|built with|skills used)"
    r"(?: used)?\s*:\s*",
    re.IGNORECASE,
)
_ACTION = re.compile(
    r"^(?:[A-Z][a-z]+ed|Built|Led|Ran|Wrote|Rewrote|Drove|Made|Won|Taught|Cut|Grew|Oversaw|Split|"
    r"Set|Kept|Held|Gave|Brought|Took|Began|Sold|Spoke|Built)\b"
)
_VENUE = re.compile(
    r"\b(?:proceedings|proc|conference|journal|transactions|workshop|symposium|letters|arxiv|"
    r"ieee|acm|springer|elsevier|neurips|icml|iclr|acl|emnlp|cvpr|usenix|preprint|review|"
    r"submitted|accepted|press|doi|vol)\b",
    re.IGNORECASE,
)
_STATUS = re.compile(
    r"^(?:submitted|accepted|published|presented|under review|in review|in press|in preparation|"
    r"to appear|forthcoming|manuscript)\b",
    re.IGNORECASE,
)
_PRESENTATION = re.compile(
    r"[{(\[]\s*(poster|oral|talk|demo|abstract)(?: presentation)?\s*[})\]]", re.IGNORECASE
)
_URL = re.compile(
    r"^(?:https?://|www\.)\S+$|^(?:[\w-]+\.)+[a-z]{2,}/\S+$|^(?:[\w-]+\.)+(?:com|org|io|dev|net|ai)$",
    re.IGNORECASE,
)
_LABELLED = re.compile(r"^([^:,(]{2,40}):\s+(.+)$")
_CONNECTOR_END = re.compile(
    r"(?:[,&/(]|\b(?:and|or|with|for|of|to|in|on|the|a|an|by|from|using|via|as|at|that|into))$"
)
_CONTACT = re.compile(
    r"@|https?://|www\.|linkedin|github\.com|\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}", re.IGNORECASE
)
_CREDENTIALS = re.compile(
    r",?\s+(?:Ph\.?D\.?|M\.?S\.?c?\.?|B\.?S\.?c?\.?|M\.?B\.?A\.?|M\.?D\.?|P\.?E\.?|PMP|CPA|RN|"
    r"M\.?Eng\.?|M\.?A\.?|J\.?D\.?)$"
)
_NAME_WORD = re.compile(r"[^\W\d_][^\W\d_'’.-]*(?:['’.-][^\W\d_]*)*")


@dataclass
class _Line:
    text: str
    bullet: bool = False
    spaced: bool = False  # Preceded by a blank line.


@dataclass
class _Section:
    name: str
    heading: str | None = None
    lines: list[_Line] = field(default_factory=list)


@dataclass
class _Entry:
    header: list[str] = field(default_factory=list)
    body: list[str] = field(default_factory=list)
    spaced: bool = False

    @property
    def header_text(self) -> str:
        return " | ".join(line.replace("\t", " | ") for line in self.header)


def extract_candidate_name(text: str) -> str | None:
    """Extract a likely candidate name from the first lines of a resume."""
    ignored_headings = {"resume", "résumé", "curriculum vitae", "cv", "professional resume"}

    for raw_line in text.splitlines()[:10]:
        line = re.split(r"\t|\s\|\s|\s•\s|\s{3,}", clean_heading(raw_line))[0].strip()

        if not line or line.lower() in ignored_headings:
            continue
        if normalize_heading(line):
            # A name does not appear below the first section heading.
            break
        line = _CREDENTIALS.sub("", _CREDENTIALS.sub("", line)).rstrip(",")
        if _CONTACT.search(line) or re.search(r"\d", line):
            continue
        # "Machine Learning Engineer" has the shape of a name but is a job title.
        if _ROLE.search(line) or find_terms(line) or _is_location(line):
            continue

        words = line.split()
        if (
            2 <= len(words) <= 5
            and all(_NAME_WORD.fullmatch(word) for word in words)
            and words[0][0].isupper()
            and words[-1][0].isupper()
        ):
            return line

    return None


def extract_pdf_text(file_path: str | Path) -> str:
    """Extract selectable text from a PDF resume."""
    path = Path(file_path)

    if path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")
    if not path.is_file():
        raise FileNotFoundError(f"Resume file not found: {path}")

    return read_pdf(path.read_bytes())


def extract_pdf_text_from_bytes(pdf_bytes: bytes) -> str:
    """Extract selectable text from PDF bytes supplied by an MCP client."""
    return read_pdf(pdf_bytes)


def _is_unknown_heading(line: str, section: str, spaced: bool) -> bool:
    """Detect headings outside the known vocabulary without splitting real entries.

    Capitalized project titles and employers look the same as headings, so plain text
    only counts in sections where capitalized titles are not expected.
    """
    if line.startswith("#"):
        return True
    return (
        spaced
        and section in {"summary", "skills", "education", "certifications", "publications",
                        "awards", "languages"}
        and line.isupper()
        and 2 <= len(line.split()) <= 6
        and re.fullmatch(r"[A-Z&/,'’ -]+:?", line) is not None
    )


def _parse_sections(text: str) -> list[_Section]:
    """Split text into sections, keeping every non-blank line."""
    raw_lines = text.replace("\r\n", "\n").replace("\xa0", " ").split("\n")
    headings = [line.strip() for line in raw_lines if normalize_heading(line)]
    uppercase_headings = sum(1 for line in headings if clean_heading(line).isupper()) >= 2

    sections = [_Section("additional")]
    spaced = False
    pending_bullet = False
    for raw_line in raw_lines:
        line = raw_line.strip()
        if not line:
            spaced = True
            continue
        if re.fullmatch(rf"[{re.escape(BULLET_CHARS)}-]", line):
            pending_bullet = True  # The bullet was copied onto a line of its own.
            continue
        current = sections[-1]
        bullet = bool(_BULLET.match(line)) or pending_bullet
        pending_bullet = False

        name = None if bullet else normalize_heading(line)
        if name and uppercase_headings and not line.startswith("#"):
            # In a resume with capitalized headings, "Leadership" inside a skills
            # list is a skill rather than a new section.
            if not clean_heading(line).isupper() and not line.endswith(":"):
                name = None
        if name:
            sections.append(_Section(name, clean_heading(line)))
        elif not bullet and _is_unknown_heading(line, current.name, spaced):
            sections.append(_Section("additional", clean_heading(line)))
        else:
            content = _BULLET.sub("", line).strip()
            if current.name == "publications" and _REFERENCE_NUMBER.match(content):
                content, bullet = _REFERENCE_NUMBER.sub("", content), True
            if content:
                current.lines.append(_Line(content, bullet, spaced))
        spaced = False
    return sections


def split_sections(text: str) -> dict[str, list[str]]:
    """Split resume text into recognized sections."""
    result: dict[str, list[str]] = {"additional": []}
    for section in _parse_sections(text):
        result.setdefault(section.name, []).extend(line.text for line in section.lines)
    return result


def _join_wrapped(lines: list[_Line]) -> list[_Line]:
    """Rejoin sentences that were wrapped across several lines."""
    width = max((len(line.text) for line in lines), default=0)
    joined: list[_Line] = []
    previous_length = 0
    for line in lines:
        previous = joined[-1] if joined else None
        joins = False
        labelled = bool(_LABELLED.match(line.text))
        if previous and not (line.bullet or line.spaced or labelled):
            if "\t" not in line.text and "\t" not in previous.text:
                lowercase = line.text[0].islower() and previous_length >= 35
                connector = bool(_CONNECTOR_END.search(previous.text)) and previous_length >= 20
                full = (
                    width >= 60
                    and previous_length >= 0.85 * width
                    and not previous.text.endswith((".", "!", "?", ":"))
                    and not find_date(line.text)
                )
                joins = lowercase or connector or full
        if joins and previous:
            hyphenated = previous.text.endswith("-") and line.text[0].islower()
            previous.text += line.text if hyphenated else f" {line.text}"
        else:
            joined.append(_Line(line.text, line.bullet, line.spaced))
        previous_length = len(line.text)
    return joined


def _is_prose(line: _Line) -> bool:
    """Tell a descriptive statement apart from a title line."""
    text = line.text
    if line.bullet or _TECH_LABEL.match(text):
        return True
    if "\t" in text or DATE_RANGE.search(text):
        return False
    words = re.findall(r"[^\W\d_][\w'’-]*", text)
    if len(words) > 14 or (len(words) > 4 and text.endswith(".")):
        return True
    rest = [word for word in words[1:] if len(word) > 3]
    capitalized = sum(word[0].isupper() for word in rest) / len(rest) if rest else 1.0
    if _ACTION.match(text) and len(words) > 2:
        return capitalized < 0.6
    return len(words) >= 5 and capitalized < 0.5


def _entries(lines: list[_Line], *, projects: bool = False) -> list[_Entry]:
    """Group the lines of a section into one entry per project or position."""
    entries: list[_Entry] = []
    current: _Entry | None = None
    for line in lines:
        if _is_prose(line):
            if current is None:
                current = _Entry()
                entries.append(current)
            current.body.append(line.text)
            continue
        dated = bool(find_date(line.text))
        has_date = current is not None and bool(find_date(current.header_text))
        if projects:
            date = find_date(line.text)
            detail = bool(date) and not line.text.replace(date[0], "").strip(" |\t")
            starts = not detail or has_date
        else:
            starts = (dated and has_date) or (line.spaced and has_date)
        if current is None or current.body or starts:
            current = _Entry(spaced=line.spaced)
            entries.append(current)
        current.header.append(line.text)
    return entries


def _strip_date(text: str) -> tuple[str, str | None, str | None]:
    # A date in its own column is the entry's date; "Expo 2026" beside it is a name.
    name, tab, cell = text.rpartition("\t")
    in_cell = find_date(cell) if tab else None
    if in_cell and in_cell[0] == cell.strip() and name.strip():
        return re.sub(r"[\s,|(–—-]+$", "", name).strip(), in_cell[1], in_cell[2]
    found = find_date(text)
    if not found:
        return text, None, None
    matched, start, end = found
    return re.sub(r"[\s,|(–—-]+$", "", text.replace(matched, " ")).strip(), start, end


def _pieces(text: str) -> list[str]:
    parts = re.split(r"\t+|\s*[|•·]\s*|\s+[–—-]\s+|\s{3,}|\s+@\s+", text)
    result = []
    for part in parts:
        part = part.strip(" ,;|–—-")
        if not part:
            continue
        at = re.match(r"(.+?)\s+at\s+(.+)$", part)
        comma = re.match(r"([^,]+),\s*(.+)$", part)
        if at and _ROLE.search(at[1]):
            result.extend([at[1], at[2]])
        elif comma and _ROLE.search(comma[1]):
            result.extend([comma[1], comma[2]])
        else:
            result.append(part)
    return result


def _is_location(text: str) -> bool:
    return bool(_LOCATION.match(text)) and not (
        _COMPANY_SUFFIX.search(text) or _ROLE.search(text) or _INSTITUTION.search(text)
    )


def _parse_position(entry: _Entry) -> WorkExperience:
    """Separate the role, employer, location, and dates of one position."""
    start = end = location = None
    role = organization = ""
    extra: list[str] = []
    for line in entry.header:
        text, line_start, line_end = _strip_date(line)
        if line_end and not end:
            start, end = line_start, line_end
        others = []
        has_role = False
        for piece in _pieces(text):
            if _is_location(piece) and not location:
                location = piece
            elif not role and _ROLE.search(piece):
                role, has_role = piece, True
            else:
                others.append(piece)
        if others and not has_role and not organization:
            # A line without a role names the employer.
            organization = others.pop(0)
        extra.extend(others)
    if not organization and extra:
        organization = extra.pop(0)
    if not role:
        role, organization = organization, ""
    place = re.match(r"([^,]+),\s*(.+)$", organization)
    if place and not location and _is_location(place[2]):
        organization, location = place[1], place[2]
    return WorkExperience(
        role=" - ".join([role or "Unspecified role", *extra]),
        organization=organization,
        achievements=entry.body,
        location=location,
        start_date=start,
        end_date=end,
    )


def _parse_positions(entries: list[_Entry]) -> list[tuple[WorkExperience | None, _Entry]]:
    """Parse positions, applying an employer listed once above several roles."""
    results: list[tuple[WorkExperience | None, _Entry]] = []
    group: WorkExperience | None = None
    for entry in entries:
        position = _parse_position(entry)
        has_role = bool(_ROLE.search(position.role))
        if group is not None and has_role and not position.organization:
            position.organization = group.role
            position.location = position.location or group.location
            if results[-1][0] is group:
                results[-1] = (None, results[-1][1])
        else:
            is_group = not (has_role or position.organization or entry.body)
            group = position if is_group else None
            above = results[-1] if results else None
            if (
                above and above[0] and has_role and not position.organization
                and len(entry.header) == 1 and not entry.spaced
                and len(above[1].header) > 1 and not _ROLE.search(above[1].header[0])
            ):
                # "Employer / Role A / ... / Role B" with no gap before the second role.
                position.organization = above[0].organization
        results.append((position, entry))
    return results


def _split_list(text: str) -> list[str]:
    """Split a list on separators that are not inside parentheses."""
    items = re.split(r"[,;|•\t](?![^()]*\))", text)
    cleaned = [re.sub(r"^and\s+", "", item.strip()).strip(" .") for item in items]
    return [item for item in cleaned if item]


def _parse_projects(entries: list[_Entry]) -> list[Project]:
    projects = []
    for entry in entries:
        title, start, end = _strip_date(entry.header[0]) if entry.header else ("", None, None)
        for line in entry.header[1:]:
            _, start, end = _strip_date(line)
        technologies: list[str] = []
        url = None
        parts = [part.strip() for part in re.split(r"\t|\s*\|\s*", title) if part.strip()]
        if len(parts) > 1:
            kept = [parts[0]]
            for part in parts[1:]:
                if _URL.match(part):
                    url = url or part
                    continue
                items = _split_list(part)
                known = sum(bool(find_terms(item)) for item in items)
                if known * 2 >= len(items):
                    technologies.extend(items)
                else:
                    kept.append(part)
            title = " | ".join(kept)
        for statement in entry.body:
            if _TECH_LABEL.match(statement):
                technologies.extend(_split_list(_TECH_LABEL.sub("", statement)))
        description = " ".join(entry.body)
        if not title:
            title = entry.body[0]
        if not technologies:
            technologies = find_tools("\n".join([title, *entry.body]))
        projects.append(
            Project(
                title=title,
                description=description or title,
                technologies=technologies,
                highlights=entry.body,
                date=" – ".join(value for value in (start, end) if value) or None,
                url=url,
            )
        )
    return projects


def _is_publication_note(line: _Line, citation: str, citation_bullet: bool) -> bool:
    """Tell a remark about the paper above apart from another paper."""
    if not citation or not line.bullet or re.search(r"[“\"]", line.text):
        return False
    listed = bool(find_date(citation) or _VENUE.search(citation)) and len(citation.split()) >= 6
    if not listed:
        return False
    if _STATUS.match(line.text) and len(line.text.split()) <= 14:
        return True
    return (
        not citation_bullet and line.text.endswith(".")
        and not find_date(line.text) and not _VENUE.search(line.text)
    )


def _publication_groups(lines: list[_Line]) -> list[tuple[str, list[str]]]:
    """Group lines into citations, each with the remarks listed under it."""
    groups: list[str] = []
    notes: list[list[str]] = []
    bulleted = False
    for line in lines:
        previous = groups[-1] if groups else ""
        if _is_publication_note(line, previous, bulleted):
            notes[-1].append(line.text)
            continue
        completes = bool(previous) and not (line.bullet or line.spaced) and not find_date(previous)
        details = bool(
            find_date(line.text) or _VENUE.search(line.text) or "et al" in line.text
        )
        if completes and details and not find_date(previous) and not _VENUE.search(previous):
            groups[-1] = f"{previous.rstrip('.')}. {line.text}"
        else:
            groups.append(line.text)
            notes.append([])
            bulleted = line.bullet
    return list(zip(groups, notes, strict=True))


def _parse_publication(citation: str, notes: list[str]) -> Publication:
    """Separate the title, venue, date, and status of one publication."""
    found = find_date(citation)
    name, start, end = _strip_date(citation) if "\t" in citation else (citation, None, None)
    kind = _PRESENTATION.search(name)
    if kind:
        name = f"{name[:kind.start()].rstrip()}{name[kind.end():]}"
    publication = _parse_citation(name.replace("\t", " "), dated=bool(end))
    publication.date = end or (found[2] if found else None)
    statuses = [kind[1].capitalize()] if kind else []
    statuses += [note for note in notes if _STATUS.match(note)]
    publication.status = " ".join(statuses) or None
    if notes or citation != name:
        publication.description = " | ".join([re.sub(r"\s*\t\s*", " | ", citation), *notes])
    return publication


def _parse_citation(text: str, *, dated: bool = False) -> Publication:
    quoted = re.search(r"[“\"](.{8,}?)[,.]?[”\"]", text)
    apa = re.match(
        r"(?P<who>.+?)\s*\((?P<year>\d{4})[^)]*\)\.\s*(?P<title>[^.]+)\.\s*(?P<at>.+)", text
    )
    if quoted:
        before = text[: quoted.start()].strip(" ,.:")
        after = text[quoted.end():].strip(" ,.")
        return Publication(
            title=quoted[1], venue=re.sub(r"^in\s+", "", after, flags=re.IGNORECASE) or None,
            authorship=before or None, description=text,
        )
    if apa:
        return Publication(
            title=apa["title"].strip(), venue=apa["at"].strip(" .") or None,
            authorship=apa["who"], description=text,
        )
    # "Okafor A, Smith B. Title. Journal, 2021."
    vancouver = re.match(
        r"(?P<who>[A-Z][\w'’-]+ [A-Z]{1,3}(?:, [A-Z][\w'’-]+ [A-Z]{1,3})*(?:,? et al)?)\.\s+"
        r"(?P<title>[^.]+)\.\s+(?P<at>.+)", text,
    )
    if vancouver:
        return Publication(
            title=vancouver["title"], venue=vancouver["at"].strip(" ."),
            authorship=vancouver["who"], description=text,
        )
    # "Title, Venue 2026" or "Title. Venue, 2026".
    for separator in (". ", ", ", " - ", " – "):
        title, found, venue = text.partition(separator)
        if found and len(title.split()) >= 3 and (
            dated or _VENUE.search(venue) or find_date(venue)
        ):
            return Publication(title=title, venue=venue.strip(" ."), description=text)
    return Publication(title=text)


def _parse_education(lines: list[_Line]) -> tuple[list[Education], list[_Entry]]:
    entries: list[_Entry] = []
    for line in lines:
        degree = bool(_DEGREE.search(line.text)) and not line.bullet
        school = bool(_INSTITUTION.search(line.text)) and not line.bullet
        current = entries[-1] if entries else None
        text = "\n".join(current.header) if current else ""
        has_degree, has_school = bool(_DEGREE.search(text)), bool(_INSTITUTION.search(text))
        if current is None or (degree and has_degree) or (
            school and has_school and (has_degree or line.spaced)
        ):
            current = _Entry()
            entries.append(current)
        if degree or school or (find_date(line.text) and not line.bullet):
            current.header.append(line.text)
        else:
            current.body.append(line.text)

    education = []
    for entry in entries:
        degree_text = institution = ""
        start = graduation = None
        details = []
        for line in entry.header:
            text, line_start, end = _strip_date(line)
            if end and not graduation:
                start, graduation = line_start, end
            for piece in re.split(r"\t+|\s*\|\s*|\s+[–—-]\s+", text):
                piece = piece.strip(" ,;")
                if not piece:
                    continue
                if _DEGREE.search(piece) and not degree_text:
                    # "B.S. in Biology, Example University" holds both on one line.
                    parts = re.split(r",\s*", piece)
                    split_at = next(
                        (i for i, part in enumerate(parts)
                         if _INSTITUTION.search(part) and not _DEGREE.search(part)),
                        len(parts),
                    )
                    first_degree = next(i for i, part in enumerate(parts) if _DEGREE.search(part))
                    if split_at < first_degree:
                        institution = institution or ", ".join(parts[:first_degree])
                        degree_text = ", ".join(parts[first_degree:])
                    else:
                        degree_text = ", ".join(parts[:split_at])
                        institution = institution or ", ".join(parts[split_at:])
                elif _INSTITUTION.search(piece) and not institution:
                    institution, *rest = re.split(r",\s*(?=GPA\b)", piece)
                    details.extend(rest)
                else:
                    details.append(piece)
        details.extend(entry.body)
        if not degree_text and not institution:
            continue
        subject = re.search(
            r"\b(?:in|of)\s+((?!Science\b|Arts\b|Engineering\b)[A-Z][^,(|]+)", degree_text
        )
        if not subject:
            subject = re.search(r"\bin\s+([A-Z][^,(|]+)", degree_text) or re.search(
                r"^(?:Ph\.?D|[BM]\.?(?:S|A|Sc|Eng|Tech|E))\.?,?\s+([A-Z][^,(|]+)",
                degree_text,
            )
        education.append(
            Education(
                degree=degree_text or "Unspecified degree",
                institution=institution,
                field_of_study=subject[1].strip() if subject else None,
                start_date=start,
                graduation_date=graduation,
                details=details,
            )
        )
    return education, entries


def _parse_skills(lines: list[_Line]) -> tuple[list[Skill], list[str]]:
    """Return skills, plus sentences that describe skills in prose."""
    skills: list[Skill] = []
    sentences: list[str] = []
    for line in lines:
        labelled = _LABELLED.match(line.text)
        category, content = (labelled[1].strip(), labelled[2]) if labelled else (None, line.text)
        items = _split_list(content)
        long_items = sum(len(item.split()) > 6 for item in items)
        # One long entry does not turn a labelled list into prose.
        prose = long_items > (len(items) / 4 if labelled else 0) or (
            content.endswith(".") and len(content.split()) > 8
        )
        if prose:
            sentences.append(line.text)
            for term in find_terms(content):
                name = content[term.start : term.end]
                skills.append(Skill(name=name, category=category, evidence=[line.text]))
        else:
            skills.extend(Skill(name=item, category=category) for item in items)
    return skills, sentences


def parse_resume_text(text: str) -> ResumeProfile:
    """Convert extracted resume text into a structured evidence profile."""
    profile = ResumeProfile(name=extract_candidate_name(text))
    summary: list[str] = []

    def record(statement: str, section: str, title: str | None = None) -> None:
        statement = re.sub(r"\s*\t\s*|\s{3,}", " | ", statement).strip()
        if statement:
            profile.additional_evidence.append(
                ResumeEvidence(text=statement, source_section=section, title=title)
            )

    def record_entries(entries: list[_Entry], section: str, titles: list[str]) -> None:
        for entry, title in zip(entries, titles, strict=True):
            record(entry.header_text, section, title)
            for statement in entry.body:
                record(statement, section, title)

    for section in _parse_sections(text):
        name = section.name
        lines = _join_wrapped(section.lines)
        if name == "summary":
            summary.extend(line.text for line in lines)
        elif name == "skills":
            skills, sentences = _parse_skills(lines)
            profile.skills.extend(skills)
            for sentence in sentences:
                record(sentence, name)
        elif name == "projects":
            entries = _entries(lines, projects=True)
            projects = _parse_projects(entries)
            profile.projects.extend(projects)
            record_entries(entries, name, [project.title for project in projects])
        elif name in {"work_experience", "leadership"}:
            target = (
                profile.work_experience if name == "work_experience" else profile.leadership
            )
            for position, entry in _parse_positions(_entries(lines)):
                if position is not None:
                    target.append(position)
                label = position.label if position else entry.header_text
                record_entries([entry], name, [label])
        elif name == "publications":
            for citation, notes in _publication_groups(lines):
                publication = _parse_publication(citation, notes)
                profile.publications.append(publication)
                for statement in (citation, *notes):
                    record(statement, name, publication.title)
        elif name == "education":
            education, entries = _parse_education(lines)
            profile.education.extend(education)
            for entry in entries:
                record_entries([entry], name, [section.heading or name])
        elif name == "certifications":
            for line in lines:
                title, _, end = _strip_date(line.text)
                certification = title.strip(" ,()|\t") or line.text
                profile.certifications.append(Certification(name=certification, date=end))
                record(line.text, name)
        else:
            for line in lines:
                record(line.text, name, section.heading)

    if summary:
        profile.summary = " ".join(summary)
    return profile


def parse_resume_pdf(file_path: str | Path) -> ResumeProfile:
    """Extract and structure a PDF resume."""
    return parse_resume_text(extract_pdf_text(file_path))
