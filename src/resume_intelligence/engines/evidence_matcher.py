"""Deterministic, explainable matching between job requirements and resume evidence.

A requirement is broken into criteria: the skills it names (with "or" lists treated as
alternatives), a degree, and a number of years. Each criterion is checked separately and
the overall result is never stronger than its weakest criterion.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum

from resume_intelligence.engines.qualifications import (
    check_degree,
    parse_degree,
    parse_years,
    years_in,
)
from resume_intelligence.engines.taxonomy import (
    CONCEPT_ALIASES,
    Term,
    aliases_for,
    canonical_name,
    find_terms,
    mentions,
    related_for,
)
from resume_intelligence.models.evidence import (
    EvidenceMatch,
    EvidenceStrength,
    EvidenceTrace,
    MatchType,
)
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeEvidence, ResumeProfile, WorkExperience

__all__ = [
    "CONCEPT_ALIASES",
    "collect_resume_evidence",
    "contains_phrase",
    "content_words",
    "demonstrates",
    "evidence_items",
    "is_aspiration",
    "is_keyword_list",
    "is_rarely_on_resumes",
    "match_requirement",
    "match_requirements",
    "mention_in",
    "needs_fixed_rules",
    "normalize",
    "shown_in_use",
    "squash",
]

# Words that describe how a requirement is phrased rather than what it asks for.
STOPWORDS = set(
    """
    a ability able about across all also an and any applied apply applying are as at background
    basic be been being both build building built by can candidate comfort comfortable concepts
    current currently deep degree demonstrated develop developed developing did do effectively
    environment environments equivalent etc excellent experience experienced expert expertise
    exposure familiar familiarity fast fast-paced field fluency fluent following for from
    fundamentals good great hands hands-on has have help high highly how in include including
    industry interest into is it its key knowledge least level like minimum more must need
    needed new of on one or other our over own paced passion plus practical preferred prior
    professional proficiency proficient proven qualifications quality record related relevant
    required requirements role should similar skill skills solid some strong such systems team
    teams technologies technology that the their them these they this those through to tools
    track understanding up use used using various we well were what when where which who will
    with within work worked working world year years you your
    """.split()
)
_CLAIM_SECTIONS = {"skills", "summary", "languages"}
_TRAINING_SECTIONS = {"education", "certifications"}
_NOT_EVIDENCE = re.compile(r"\S@\S|\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b")
_ASPIRATION = re.compile(
    r"\b(?:attended (?:a |an |the )?(?:talks?|lectures?|webinars?|conferences?|meetups?)|"
    r"interest(?:ed)? in|eager to|seeking|looking (?:for|to)|hop(?:e|ing) to|"
    r"want(?:s|ing)? to|"
    r"currently learning|to learn|in learning|learning about|no (?:prior |direct |hands-on )?"
    r"(?:experience|exposure|knowledge)|not (?:yet )?(?:familiar|experienced|worked)|"
    r"(?:have|has) not|never)\b[^.;]*$",
    re.IGNORECASE,
)
# "Explainable AI is planned" describes the future, not the work.
_PLANNED = re.compile(r"^[^.;,]*\b(?:is|are) (?:planned|future work|under consideration)\b", re.I)
_CUE = re.compile(
    r"(?:\bsuch as|\be\.?g\.?,?|\blike|\bone (?:or more )?of|\bat least one(?: of)?|\bany of|"
    r"\bfor example,?|\bi\.?e\.?,?)(?: the following:?)?\s*\(?\s*$",
    re.IGNORECASE,
)
_OPEN_LIST = re.compile(
    r"^\s*\)?,?\s*(?:or (?:a |an )?(?:similar|equivalent|other|comparable|another)|etc)",
    re.IGNORECASE,
)
_RELEVANT = re.compile(r"\b(?:relevant|related|similar)\b", re.IGNORECASE)
# "through research, projects, or internships" lists settings, any of which will do.
_SETTING = (
    r"(?:(?:academic|applied|industry|personal|open[- ]source|professional|prior|course|class|"
    r"volunteer|hands-on|other|your|relevant|side) )*"
    r"(?:research|projects?|contributions?|internships?|coursework|work|employment|jobs?|"
    r"experience|hackathons?|competitions?|studies|roles?)"
)
_SETTINGS = re.compile(
    rf"\b(?:through|via|from|gained in|whether in) {_SETTING}(?:, {_SETTING})*,? or {_SETTING}\b",
    re.IGNORECASE,
)
# "applications, systems, or prototypes" lists things to build, any of which will do.
_PRODUCT = (
    r"(?:applications?|apps?|systems?|prototypes?|solutions?|products?|tools?|models?|services?|"
    r"platforms?|features?)"
)
_PRODUCTS = re.compile(rf"\b{_PRODUCT}(?:, {_PRODUCT})*,? or {_PRODUCT}\b", re.IGNORECASE)
# In a list of topics, "security" on its own means security of software and data.
_SECURITY_TOPIC = re.compile(r"(?<=, )(?:and )?(?P<topic>security)(?=,|\.?$)", re.IGNORECASE)
_ENROLLED = re.compile(r"\b(?:currently )?(?:pursuing|enrolled(?: in)?)\b", re.IGNORECASE)
_CERTIFICATION = re.compile(r"\bcertifi(?:ed|cations?)\b", re.IGNORECASE)
_SEPARATOR = re.compile(r"^[\s,/()&]*(?:and/or|or|and)?[\s,(]*(?:a |an |the )?$", re.IGNORECASE)
_PROPER = re.compile(
    r"(?<=[a-z0-9,;(/)] )[A-Z][\w+#.-]*(?: [A-Z][\w+#.-]*)*|(?<=[a-z]/)[A-Z][\w+#-]*"
)
_COMMON_PROPER = {
    "english", "us", "usa", "u.s", "united states", "i", "ai", "computer science", "stem", "gpa",
    "monday", "friday", "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "spring", "summer", "fall", "winter",
}
_LOGISTICS = re.compile(
    r"\bauthori[sz](?:ed|ation) to work|\bwork authori[sz]ation|\bsponsorship\b|\bvisa\b|"
    r"\bcitizen(?:ship)?\b|\bsecurity clearance\b|\brelocat\w+|\btravel\b|\bon-?site\b|"
    r"\bbackground check\b|\bdriver'?s licen[sc]e\b|\bhours (?:per|a) week\b|\byears of age\b|"
    r"\bstart date\b|\bfull-time availability\b",
    re.IGNORECASE,
)
_SOFT_SKILL = re.compile(
    r"\b(?:communicat\w+|interpersonal|team player|teamwork|self-starter|self-motivated|"
    r"problem[- ]solv\w+|attention to detail|detail-oriented|time management|curious|curiosity|"
    r"adaptab\w+|work ethic|collaborat\w+|organi[sz]ational skills)\b",
    re.IGNORECASE,
)


class _Level(IntEnum):
    NONE = 0
    CLAIMED = 1
    RELATED = 2
    DEMONSTRATED = 3


@dataclass
class _Hit:
    item: ResumeEvidence
    level: _Level
    term: str
    phrase: str
    exact: bool = True  # False when the text only suggests the skill.


@dataclass
class _Criterion:
    label: str
    level: _Level = _Level.NONE
    note: str = ""
    hits: list[_Hit] = field(default_factory=list)


def normalize(text: str) -> str:
    """Normalize text for case-insensitive matching."""
    return re.sub(r"[^\w+#.\s-]", " ", text.lower()).strip()


def contains_phrase(text: str, phrase: str) -> bool:
    """Check whether a phrase appears as a complete normalized phrase."""
    normalized_phrase = normalize(phrase)
    if not normalized_phrase:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(normalized_phrase)}(?![a-z0-9])"
    return re.search(pattern, normalize(text)) is not None


def squash(text: str) -> str:
    """Reduce text to its words, so that punctuation and spacing do not matter."""
    return " ".join(re.findall(r"[\w+#]+", text.lower()))


def _evidence_items(resume: ResumeProfile) -> list[ResumeEvidence]:
    """Collect evidence once, preferring the verbatim statements of a parsed resume."""
    verbatim: dict[str, str] = {}
    for item in resume.additional_evidence:
        section = item.source_section
        verbatim[section] = f"{verbatim.get(section, ' ')}{squash(item.text)} "

    items: list[ResumeEvidence] = []
    seen: set[tuple[str, str, str | None]] = set()

    def add(text: str | None, section: str, title: str | None = None) -> None:
        if not text or not text.strip():
            return
        squashed = squash(text)
        # Structured fields repeat what a parsed resume already holds verbatim.
        if not squashed or f" {squashed} " in verbatim.get(section, ""):
            return
        if (squashed, section, title) not in seen:
            seen.add((squashed, section, title))
            items.append(ResumeEvidence(text=text.strip(), source_section=section, title=title))

    add(resume.summary, "summary")
    for skill in resume.skills:
        add(skill.name, "skills")
        for item in skill.evidence:
            add(item, "skills")
    for project in resume.projects:
        add(project.title, "projects", project.title)
        for text in project.highlights or [project.description]:
            add(text, "projects", project.title)
        for text in [*project.technologies, *project.outcomes]:
            add(text, "projects", project.title)
    for publication in resume.publications:
        for value in (
            publication.title, publication.venue, publication.description, publication.authorship
        ):
            add(value, "publications", publication.title)
    for section, positions in (
        ("work_experience", resume.work_experience), ("leadership", resume.leadership)
    ):
        for position in positions:
            title = position.label
            for text in (
                position.role, position.organization, position.description, *position.achievements
            ):
                add(text, section, title)
    for education in resume.education:
        for value in (
            education.degree, education.institution, education.field_of_study, *education.details
        ):
            add(value, "education", education.degree)
    for certification in resume.certifications:
        add(certification.name, "certifications")
    items.extend(resume.additional_evidence)
    return items


def evidence_items(resume: ResumeProfile) -> list[ResumeEvidence]:
    """Collect searchable evidence with its section and the entry it belongs to."""
    return _evidence_items(resume)


def shown_in_use(resume: ResumeProfile) -> list[str]:
    """Return the statements that describe something done, leaving out lists and summaries."""
    return [item.text for item in _evidence_items(resume) if demonstrates(item)]


def is_aspiration(text: str) -> bool:
    """Whether text states an interest or a lack of experience instead of something done."""
    return _ASPIRATION.search(text) is not None


def needs_fixed_rules(requirement: str) -> bool:
    """Whether a requirement is about dates, degrees, soft skills, or logistics."""
    return is_rarely_on_resumes(requirement) or bool(
        parse_degree(requirement) or parse_years(requirement)
    )


def is_rarely_on_resumes(requirement: str) -> bool:
    """Whether a requirement concerns soft skills or logistics that need a conversation."""
    return bool(_LOGISTICS.search(requirement) or _SOFT_SKILL.search(requirement))


def collect_resume_evidence(resume: ResumeProfile) -> list[tuple[str, str]]:
    """Collect searchable evidence and its source section."""
    return [(item.text, item.source_section) for item in _evidence_items(resume)]


def is_keyword_list(text: str) -> bool:
    """Whether text only lists skills, such as "Kafka, Docker, Spark", and describes no work."""
    label, colon, listed = text.partition(":")
    if colon and len(label.split()) <= 3:
        text = listed
    parts = [part for part in re.split(r"[,;|/•·]|\band\b|&", text) if part.strip(" .()")]
    if len(parts) < (1 if colon else 3) or any(len(part.split()) > 4 for part in parts):
        return False
    known = sum(1 for part in parts if canonical_name(part.strip(" .()")))
    return known > len(parts) / 2


def demonstrates(item: ResumeEvidence) -> bool:
    """Whether text describes something done, rather than something listed."""
    if item.source_section in _CLAIM_SECTIONS | _TRAINING_SECTIONS:
        return False
    if is_keyword_list(item.text):
        return False
    if item.source_section == "additional":
        return len(item.text.split()) >= 6
    return True


def mention_in(item: ResumeEvidence, phrase: str) -> str | None:
    """Return the phrase as the statement writes it, unless it is an interest or a plan."""
    if item.source_section == "contact" or _NOT_EVIDENCE.search(item.text):
        return None
    found = mentions(item.text, phrase)
    if found is None or _ASPIRATION.search(item.text[: found.start()]):
        return None
    return None if _PLANNED.search(item.text[found.end() :]) else found.group(0)


def _find_hit(term: str, item: ResumeEvidence) -> _Hit | None:
    """Look for a skill in one piece of evidence."""
    demonstrated = demonstrates(item)
    options = [(phrase, _Level.DEMONSTRATED) for phrase in aliases_for(term)]
    options += [(phrase, _Level.RELATED) for phrase in related_for(term)]
    for phrase, level in options:
        if found := mention_in(item, phrase):
            exact = level == _Level.DEMONSTRATED
            level = level if demonstrated else _Level.CLAIMED
            return _Hit(item, level, term, found, exact)
    return None


def _requirement_terms(requirement: JobRequirement, text: str) -> list[Term]:
    """Find the skills a requirement names, including names outside the vocabulary."""
    terms = find_terms(text)

    def is_free(start: int, end: int) -> bool:
        return all(end <= term.start or start >= term.end for term in terms)

    topic = _SECURITY_TOPIC.search(text)
    if topic and terms and is_free(*topic.span("topic")):
        terms.append(Term("cybersecurity", *topic.span("topic")))
    words = re.findall(r"[A-Za-z][\w'-]*", text)
    title_case = sum(word[0].isupper() for word in words) > 0.6 * len(words)
    if not title_case:
        for match in _PROPER.finditer(text):
            name = match.group(0).strip(" .-")
            if name.lower() not in _COMMON_PROPER and len(name) > 1:
                if is_free(match.start(), match.end()):
                    terms.append(Term(name, match.start(), match.start() + len(name)))
    known = {canonical_name(term.name) or term.name.lower() for term in terms}
    for keyword in requirement.keywords:
        canonical = canonical_name(keyword)
        if canonical and any(mentions(requirement.description, a) for a in aliases_for(keyword)):
            continue  # Already considered, possibly as a field of study.
        if (canonical or keyword.lower()) not in known:
            found = mentions(text, keyword)
            position = (found.start(), found.end()) if found else (len(text), len(text))
            terms.append(Term(keyword, *position))
    return sorted(terms, key=lambda term: (term.start, term.end))


def _group_alternatives(text: str, terms: list[Term]) -> list[list[Term]]:
    """Group terms so that every group is needed but any member satisfies it."""
    if not terms:
        return []
    links: list[str] = []  # How each term connects to the next one.
    for first, second in zip(terms, terms[1:], strict=False):
        between = text[first.end : second.start]
        if first.start == len(text) or second.start == len(text):
            links.append("break")
        elif _CUE.search(between) and len(between) < 40:
            links.append("example")
        elif not _SEPARATOR.match(between):
            links.append("break")
        elif re.search(r"\bor\b|/", between, re.IGNORECASE):
            links.append("any")
        elif re.search(r"\band\b|&", between, re.IGNORECASE):
            links.append("all")
        else:
            links.append("comma")

    # A comma means whatever the next "and" or "or" of the same list says.
    for index in range(len(links) - 1, -1, -1):
        if links[index] == "comma":
            following = links[index + 1] if index + 1 < len(links) else "all"
            links[index] = "any" if following == "any" else "all"

    # "such as A, B and C" and "A, B or similar" list examples, whatever joins them.
    start = 0
    while start < len(terms):
        stop = start
        while stop < len(links) and links[stop] in {"any", "all"}:
            stop += 1
        introduced = (start > 0 and links[start - 1] == "example") or bool(
            _CUE.search(text[: terms[start].start])
        )
        if introduced or _OPEN_LIST.match(text[terms[stop].end :]):
            links[start:stop] = ["any"] * (stop - start)
        start = stop + 1

    groups = [[terms[0]]]
    for link, term in zip(links, terms[1:], strict=True):
        if link in {"any", "example"}:
            groups[-1].append(term)
        else:
            groups.append([term])
    return groups


def _where(hits: list[_Hit]) -> str:
    def place(item: ResumeEvidence) -> str:
        if item.title:
            return item.title
        if item.source_section == "additional":
            return "resume text outside any recognized section"
        return f"the {item.source_section.replace('_', ' ')} section"

    places = list(dict.fromkeys(place(hit.item) for hit in hits))
    shown = "; ".join(places[:3])
    return f"{shown}; and {len(places) - 3} more" if len(places) > 3 else shown


def _skill_criterion(
    text: str, group: list[Term], items: list[ResumeEvidence]
) -> _Criterion:
    labels = list(dict.fromkeys(text[term.start : term.end] or term.name for term in group))
    label = " or ".join(labels)
    if len(labels) > 1 and _CUE.search(text[group[0].end : group[1].start]):
        label = f"{labels[0]} ({' or '.join(labels[1:])})"  # "cloud such as AWS or GCP"
    criterion = _Criterion(label=label)
    for term in group:
        criterion.hits.extend(hit for item in items if (hit := _find_hit(term.name, item)))
    criterion.level = max((hit.level for hit in criterion.hits), default=_Level.NONE)
    best = [hit for hit in criterion.hits if hit.level == criterion.level]
    if criterion.level == _Level.DEMONSTRATED:
        criterion.hits = [hit for hit in criterion.hits if hit.exact]
        criterion.note = f"{criterion.label}: shown in {_where(best)}"
    elif criterion.level == _Level.RELATED:
        phrases = ", ".join(list(dict.fromkeys(hit.phrase for hit in best))[:3])
        criterion.note = (
            f"{criterion.label}: not named directly, but related evidence ({phrases}) "
            f"appears in {_where(best)}"
        )
    elif criterion.level == _Level.CLAIMED:
        sections = sorted({hit.item.source_section for hit in best})
        verb = "studied or certified" if set(sections) <= _TRAINING_SECTIONS else "listed"
        criterion.note = (
            f"{criterion.label}: {verb} in the "
            f"{' and '.join(sections).replace('_', ' ')} section, but no "
            "project, work, or publication evidence demonstrates its use"
        )
    else:
        criterion.note = f"{criterion.label}: no evidence found"
    return criterion


def _certification_criterion(
    text: str, group: list[Term], skill: _Criterion
) -> _Criterion | None:
    """Require a listed certification where the requirement asks for one."""
    nearby = text[max(0, group[0].start - 15) : group[-1].end + 30]
    if not _CERTIFICATION.search(nearby):
        return None
    criterion = _Criterion(f"{skill.label} certification")
    criterion.hits = [
        _Hit(hit.item, _Level.DEMONSTRATED, criterion.label, hit.phrase)
        for hit in skill.hits
        if hit.exact and hit.item.source_section == "certifications"
    ]
    if criterion.hits:
        criterion.level = _Level.DEMONSTRATED
        criterion.note = f"{criterion.label}: listed in the certifications section"
    elif skill.level > _Level.NONE:
        criterion.level = _Level.CLAIMED
        criterion.hits = [
            _Hit(hit.item, _Level.CLAIMED, hit.term, hit.phrase, hit.exact) for hit in skill.hits
        ]
        criterion.note = (
            f"{criterion.label}: the resume mentions {skill.label}, but lists no certification"
        )
    else:
        criterion.note = f"{criterion.label}: no evidence found"
    return criterion


def _degree_criterion(text: str, resume: ResumeProfile, today: date) -> _Criterion | None:
    requirement = parse_degree(text)
    if requirement is None:
        return None
    result = check_degree(requirement, resume.education, today)
    levels = {
        "met": _Level.DEMONSTRATED, "related": _Level.RELATED,
        "partial": _Level.CLAIMED, "none": _Level.NONE,
    }
    criterion = _Criterion(requirement.label, levels[result.status], f"Education: {result.note}")
    if result.education is not None:
        item = next(
            (item for item in _evidence_items(resume)
             if item.source_section == "education"
             and squash(result.education.degree) in squash(item.text)),
            ResumeEvidence(text=result.education.degree, source_section="education"),
        )
        criterion.hits.append(_Hit(item, criterion.level, requirement.label, item.text))
    return criterion


def _years_criterion(
    text: str, groups: list[list[Term]], resume: ResumeProfile, today: date
) -> _Criterion | None:
    requirement = parse_years(text)
    if requirement is None:
        return None
    subject = " and ".join(
        text[term.start : term.end] or term.name for group in groups for term in group[:1]
    )
    # "5+ years as a nurse" names an occupation outside the skill vocabulary.
    occupation = _tokens(text[: requirement.start] + text[requirement.end :]) if not groups else {}
    subject = subject or " ".join(occupation.values())
    label = f"{requirement.years}+ years" + (f" of {subject}" if subject else "")
    items = _evidence_items(resume)
    counted: list[WorkExperience] = []
    hits: list[_Hit] = []
    level = _Level.DEMONSTRATED
    for position in resume.work_experience:
        title = position.label
        entry = [
            item for item in items
            if item.source_section == "work_experience" and item.title == title
        ]
        if groups:
            found = [
                hit for group in groups for term in group for item in entry
                if (hit := _find_hit(term.name, item))
            ]
            if not found:
                continue
            if all(hit.level == _Level.RELATED for hit in found):
                level = _Level.RELATED
        elif occupation:
            words = _tokens(" ".join([title, *(item.text for item in entry)]))
            if not occupation.keys() <= words.keys():
                continue
        counted.append(position)
        if entry:
            hits.append(_Hit(entry[0], _Level.DEMONSTRATED, label, title))

    total = years_in(counted, today)
    criterion = _Criterion(label, hits=hits)
    unspecific = not groups and not occupation and _RELEVANT.search(text)
    if total >= requirement.years and unspecific:
        criterion.level = _Level.RELATED
        criterion.note = (
            f"{label}: all dated positions together cover about {total} years; "
            "judge how much of that is relevant to this role"
        )
    elif total >= requirement.years:
        criterion.level = level
        related = ", counting closely related roles" if level == _Level.RELATED else ""
        criterion.note = (
            f"{label}: dated positions with this evidence cover about {total} years{related}"
        )
    elif total > 0:
        criterion.level = _Level.CLAIMED
        criterion.note = (
            f"{label}: dated positions with this evidence cover about {total} years"
        )
    else:
        criterion.hits = []
        criterion.note = f"{label}: no dated work experience supports this"
    for hit in criterion.hits:
        hit.level = criterion.level
    return criterion


def _stem(token: str) -> str:
    for suffix in ("ations", "ation", "ments", "ment", "ings", "ing", "ies", "ers", "er", "ed",
                   "es", "s", "e", "y"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def _tokens(text: str) -> dict[str, str]:
    """Map the stem of each meaningful word to the word itself."""
    words = re.findall(r"[^\W_][\w+#]*", text.lower())
    return {
        _stem(word): word
        for word in words
        if len(word) > 2 and word not in STOPWORDS and not word.isdigit()
    }


def content_words(text: str) -> set[str]:
    """Return the stems of the words that carry a statement's meaning."""
    return set(_tokens(text))


def _core_phrase(text: str) -> str:
    """Drop the framing of a requirement: "Experience with X." becomes "X"."""
    words = text.strip(" .;:").split()
    while words and words[0].lower().strip(",") in STOPWORDS:
        words.pop(0)
    while words and words[-1].lower().strip(",") in STOPWORDS:
        words.pop()
    return " ".join(words)


def _match_wording(requirement: JobRequirement, items: list[ResumeEvidence]) -> EvidenceMatch:
    """Compare wording when a requirement names no recognizable skill."""
    text = requirement.description
    wanted = _tokens(text)
    core = _core_phrase(text)
    hits: list[_Hit] = []
    if len(core) >= 4 and len(core.split()) <= 8:
        for item in items:
            if found := mention_in(item, core):
                level = _Level.DEMONSTRATED if demonstrates(item) else _Level.CLAIMED
                hits.append(_Hit(item, level, core, found))
    if hits:
        criterion = _Criterion(core, max(hit.level for hit in hits), hits=hits)
        if criterion.level == _Level.DEMONSTRATED:
            criterion.note = f"{core}: shown in {_where(hits)}"
        else:
            section = hits[0].item.source_section
            criterion.note = (
                f"{core}: listed in the {section} section, but no project, work, or "
                "publication evidence demonstrates its use"
            )
        return _build_match(requirement, [criterion], [])

    overlaps: list[tuple[ResumeEvidence, list[str]]] = []
    for item in items:
        if not demonstrates(item) or _NOT_EVIDENCE.search(item.text):
            continue
        shared = [word for stem, word in wanted.items() if stem in _tokens(item.text)]
        if len(shared) >= 2 and len(shared) >= 0.4 * len(wanted):
            overlaps.append((item, shared))
    if overlaps:
        matched = list(dict.fromkeys(word for _, shared in overlaps for word in shared))
        missing = [word for word in wanted.values() if word not in matched]
        criterion = _Criterion(", ".join(matched), _Level.CLAIMED)
        criterion.hits = [
            _Hit(item, _Level.RELATED, ", ".join(shared), ", ".join(shared))
            for item, shared in overlaps
        ]
        criterion.note = (
            f"The resume uses some of the same wording ({', '.join(matched)}), which is not "
            "enough to establish the full requirement"
        )
        return _build_match(requirement, [criterion], missing)

    if _LOGISTICS.search(text):
        note = (
            "The resume does not address this. Resumes often leave out logistics such as work "
            "authorization, travel, or location, so confirm it with the candidate directly."
        )
    elif _SOFT_SKILL.search(text):
        note = (
            "No specific resume statement supports this. A resume rarely proves interpersonal "
            "skills, so assess it in conversation. This does not prove the candidate lacks it."
        )
    else:
        note = (
            "No supporting evidence was found in the resume. "
            "This does not prove the candidate lacks the qualification."
        )
    return EvidenceMatch(
        requirement_id=requirement.id,
        requirement=text,
        requirement_type=requirement.requirement_type,
        match_type=MatchType.NO_EVIDENCE,
        explanation=note,
        missing_terms=list(wanted.values()),
    )


def _confidence(match_type: MatchType, criteria: list[_Criterion]) -> float:
    """Score evidence strength on a fixed, deliberately modest scale."""
    if match_type == MatchType.NO_EVIDENCE:
        return 0.0
    hits = [hit for criterion in criteria for hit in criterion.hits]
    if match_type == MatchType.DIRECT:
        worked = any(hit.item.source_section == "work_experience" for hit in hits)
        entries = {hit.item.title for hit in hits if hit.level == _Level.DEMONSTRATED}
        return round(0.70 + 0.10 * worked + 0.05 * (len(entries) > 1), 2)
    if match_type == MatchType.SEMANTIC:
        return 0.50
    weights = {
        _Level.DEMONSTRATED: 1.0, _Level.RELATED: 0.7, _Level.CLAIMED: 0.4, _Level.NONE: 0.0,
    }
    share = sum(weights[criterion.level] for criterion in criteria) / len(criteria)
    return round(0.10 + 0.35 * share, 2)


def _build_match(
    requirement: JobRequirement, criteria: list[_Criterion], uncovered: list[str]
) -> EvidenceMatch:
    levels = [criterion.level for criterion in criteria]
    if max(levels) == _Level.NONE:
        match_type = MatchType.NO_EVIDENCE
    elif min(levels) == _Level.DEMONSTRATED and not uncovered:
        match_type = MatchType.DIRECT
    elif min(levels) >= _Level.RELATED and not uncovered:
        match_type = MatchType.SEMANTIC
    else:
        match_type = MatchType.PARTIAL

    lead = {
        MatchType.DIRECT: "The resume demonstrates this requirement.",
        MatchType.SEMANTIC: (
            "The resume shows related experience. This suggests the qualification but does "
            "not state it."
        ),
        MatchType.PARTIAL: "The resume supports only part of this requirement.",
        MatchType.NO_EVIDENCE: (
            "No supporting evidence was found in the resume. "
            "This does not prove the candidate lacks the qualification."
        ),
    }[match_type]
    if match_type == MatchType.PARTIAL and max(levels) == _Level.CLAIMED:
        lead = "The resume mentions this but does not demonstrate it."
    notes = [criterion.note for criterion in criteria]
    if uncovered:
        notes.append(f"Not shown in the matched text: {', '.join(uncovered)}")
    explanation = f"{lead} {'. '.join(notes)}."

    selected: dict[int, tuple[ResumeEvidence, list[_Hit]]] = {}
    for criterion in criteria:
        for hit in criterion.hits:
            selected.setdefault(id(hit.item), (hit.item, []))[1].append(hit)
    ranked = sorted(selected.values(), key=lambda pair: -max(hit.level for hit in pair[1]))

    strengths = {
        _Level.DEMONSTRATED: EvidenceStrength.DEMONSTRATED,
        _Level.RELATED: EvidenceStrength.RELATED,
        _Level.CLAIMED: EvidenceStrength.CLAIMED,
        _Level.NONE: EvidenceStrength.CLAIMED,
    }
    traces = []
    for item, hits in ranked:
        level = max(hit.level for hit in hits)
        terms = list(dict.fromkeys(hit.term for hit in hits))
        # One statement can demonstrate one skill and only relate to another.
        clauses = []
        for verb, levels_named in (
            ("demonstrates", {_Level.DEMONSTRATED}),
            ("relates to", {_Level.RELATED}),
            ("mentions", {_Level.CLAIMED, _Level.NONE}),
        ):
            named = list(dict.fromkeys(hit.term for hit in hits if hit.level in levels_named))
            if named:
                clauses.append(f"{verb} {', '.join(named)}")
        detail = "; ".join(clauses)
        traces.append(
            EvidenceTrace(
                text=item.text,
                source_section=item.source_section,
                source_title=item.title,
                match_type=match_type,
                strength=strengths[level],
                matched_terms=terms,
                explanation=f"{detail[0].upper()}{detail[1:]}.",
            )
        )
    return EvidenceMatch(
        requirement_id=requirement.id,
        requirement=requirement.description,
        requirement_type=requirement.requirement_type,
        match_type=match_type,
        evidence=[trace.text for trace in traces],
        source_sections=sorted({trace.source_section for trace in traces}),
        explanation=explanation,
        confidence=_confidence(match_type, criteria),
        matched_terms=[c.label for c in criteria if c.level >= _Level.RELATED],
        missing_terms=[c.label for c in criteria if c.level < _Level.RELATED] + uncovered,
        evidence_traces=traces,
    )


def match_requirement(
    requirement: JobRequirement, resume: ResumeProfile, today: date | None = None
) -> EvidenceMatch:
    """Match one requirement without treating a single keyword as proof of a compound skill."""
    today = today or date.today()
    items = _evidence_items(resume)
    text = requirement.description

    degree = parse_degree(text)
    # Fields of study must not be mistaken for required skills.
    skills_text = text
    if degree is not None:
        blank = " " * (degree.end - degree.start)
        skills_text = text[: degree.start] + blank + text[degree.end :]
        if degree.pursuing:  # Enrollment is checked together with the degree.
            skills_text = _ENROLLED.sub(lambda match: " " * len(match[0]), skills_text)
    for pattern in (_SETTINGS, _PRODUCTS):
        if (listed := pattern.search(skills_text)) and find_terms(skills_text[: listed.start()]):
            blank = " " * (listed.end() - listed.start())
            skills_text = skills_text[: listed.start()] + blank + skills_text[listed.end() :]
    terms = [] if _LOGISTICS.search(text) else _requirement_terms(requirement, skills_text)
    groups = _group_alternatives(skills_text, terms)

    criteria = []
    for group in groups:
        skill = _skill_criterion(skills_text, group, items)
        criteria.append(_certification_criterion(skills_text, group, skill) or skill)
    for extra in (
        _degree_criterion(text, resume, today),
        _years_criterion(skills_text, groups, resume, today),
    ):
        if extra is not None:
            criteria.append(extra)

    if not criteria or (degree is None and all(c.level == _Level.NONE for c in criteria)):
        wording = _match_wording(requirement, items)
        if wording.match_type != MatchType.NO_EVIDENCE or not criteria:
            if criteria:
                wording = _cap_at_partial(wording, criteria)
            return wording

    # Naming a skill does not cover the rest of a detailed requirement.
    remainder = list(skills_text)
    for term in terms:
        remainder[term.start : term.end] = " " * (term.end - term.start)
    evidence_text = " ".join(hit.item.text for c in criteria for hit in c.hits)
    covered = _tokens(evidence_text)
    uncovered = [
        word for stem, word in _tokens("".join(remainder)).items() if stem not in covered
    ]
    supported = any(criterion.level > _Level.NONE for criterion in criteria)
    minor: list[str] = []
    if not supported or len(uncovered) < max(2, len(criteria)):
        minor, uncovered = uncovered if supported else [], []
    match = _build_match(requirement, criteria, uncovered)
    if minor:
        match.explanation += f" Also asked for, but not confirmed: {', '.join(minor)}."
    return match


def _cap_at_partial(match: EvidenceMatch, criteria: list[_Criterion]) -> EvidenceMatch:
    """Shared wording cannot make up for a named skill that is absent."""
    missing = [criterion.label for criterion in criteria]
    match.match_type = MatchType.PARTIAL
    match.confidence = min(match.confidence, 0.25)
    match.missing_terms = list(dict.fromkeys(missing + match.missing_terms))
    match.explanation += f" No evidence was found for: {', '.join(missing)}."
    for trace in match.evidence_traces:
        trace.match_type = MatchType.PARTIAL
    return match


def match_requirements(
    requirements: list[JobRequirement], resume: ResumeProfile, today: date | None = None
) -> list[EvidenceMatch]:
    """Match multiple job requirements against a resume."""
    return [match_requirement(requirement, resume, today) for requirement in requirements]
