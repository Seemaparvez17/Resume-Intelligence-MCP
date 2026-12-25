"""Check skills that another tool says are missing against what the resume really shows.

Keyword scanners report a skill as missing when its exact words are absent. This looks for the
skill under its other names, for work that is a case of it by definition, and for closely related
work, and keeps those three apart. Anything beyond that needs a quote from the caller, which is
checked against the resume and never counted as proof.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import IntEnum

from resume_intelligence.engines.evidence_matcher import (
    content_words,
    demonstrates,
    evidence_items,
    is_aspiration,
    match_requirement,
    mention_in,
    needs_fixed_rules,
    squash,
)
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.engines.taxonomy import (
    aliases_for,
    canonical_name,
    find_terms,
    find_tools,
    kinds_of,
    mentions,
    related_for,
)
from resume_intelligence.models.evidence import MatchType
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import ResumeEvidence, ResumeProfile
from resume_intelligence.models.skill_gap import (
    ProposedEvidence,
    RejectedQuote,
    SkillEvidence,
    SkillGapReport,
    SkillGapResult,
    SkillGapStatus,
)

MAX_QUOTES = 3
MIN_QUOTE_WORDS = 4

# Too broad to be terms of their own when reading a whole job posting.
_BROAD = {"ai": "artificial intelligence", "security": "cybersecurity"}
_BROAD_ALIASES = {"artificial intelligence": ("artificial intelligence", "ai")}
# "AI/ML applications" asks for AI/ML work; the last word only says what kind of thing it is.
_FRAMING = {
    "applications", "application", "systems", "solutions", "tools", "development", "engineering",
    "experience", "skills", "expertise", "technologies", "technology", "knowledge", "principles",
    "concepts", "practices", "methods", "techniques", "models", "programming", "fundamentals",
}
_RESEARCH_SKILL = re.compile(r"^(?P<field>.+?) research(?: experience)?$", re.IGNORECASE)
_RESEARCH_WORK = re.compile(
    r"\b(?:first-authored|co-authored|authored|published|dissertation|"
    r"research (?:assistant|associate|scientist|engineer|intern|fellow))\b", re.IGNORECASE,
)
_CONTRIBUTIONS = re.compile(r"^open[- ]source(?: \w+)?$", re.IGNORECASE)
_TEACHING = re.compile(r"\b(?:teaching|tutor|instructor|lecturer)\b", re.IGNORECASE)
_SOFTENED = re.compile(r"\b(?:interest in|familiarity with|exposure to|curious about)\b", re.I)
_MODEL = r"\b(?:models?|classifiers?|llms?|networks?)\b"

# Work described with a verb and an object, which no fixed phrase captures.
_KIND_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    name: tuple(re.compile(pattern, re.IGNORECASE) for pattern in patterns)
    for name, patterns in {
        "ai guardrails": (
            r"\b(?:block|filter|prevent|reject|mitigat|defend)\w*\b[^.;]{0,30}"
            r"\b(?:jailbreak|unsafe|harmful|toxic|prompt[- ]injection)\w*(?: \w+)?",
        ),
        "responsible ai": (
            r"\b(?:audit|evaluat|test|measur|assess)\w*\b[^.;]{0,50}\b(?:bias|fairness)\b",
        ),
        "model deployment": (
            r"\b(?:put|deploy|ship|releas|serv|launch)\w*\b[^.;]{0,40}"
            rf"{_MODEL}[^.;]{{0,30}}\b(?:production|sagemaker|vertex|endpoints?|kubernetes)\b",
        ),
        "mlops": (r"\bmodel (?:drift|monitoring|registry)\b",),
        "open source": (
            r"\bcontribut\w+ (?:to|patches|code)\b[^.;]{0,60}\b(?:open[- ]source|upstream)\b",
        ),
    }.items()
}
_RELATED_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    name: tuple(re.compile(pattern, re.IGNORECASE) for pattern in patterns)
    for name, patterns in {
        "open source": (r"\b(?:github|gitlab)\.com/[\w.-]+/[\w.-]+",),
        "responsible ai": (
            r"\blimitations\b[^.;]{0,20}\breported\b|\breported\b[^.;]{0,20}\blimitations\b",
            r"\bfair (?:to|for|across)\b", r"\bhuman (?:analysts?|review(?:ers?)?|oversight)\b",
        ),
        "data privacy": (
            r"\b(?:remov|redact|mask|strip)\w*\b[^.;]{0,40}\b(?:names|personal|card numbers)\b",
        ),
        "computer vision": (
            r"\b(?:classif|detect|segment)\w*\b[^.;]{0,60}\b(?:photo|image)s?\b",
        ),
    }.items()
}


class _Support(IntEnum):
    NONE = 0
    RELATED = 1
    LISTED = 2
    KIND = 3
    NAMED = 4


@dataclass
class _Finding:
    """The best support found for one part of a skill."""

    part: str
    support: _Support
    evidence: list[SkillEvidence]


def _known(name: str) -> str | None:
    name = name.strip().lower()
    canonical = canonical_name(name) or _BROAD.get(name)
    return canonical or (name if name in _BROAD_ALIASES else None)


def _parts(skill: str) -> list[list[str]]:
    """Split a skill into parts that are all needed, each with interchangeable names."""
    text = " ".join(skill.strip(" .;:").split())
    if name := _known(text):
        return [[name]]
    words = text.split()
    if len(words) > 1 and words[-1].lower() in _FRAMING:
        shorter = _parts(" ".join(words[:-1]))
        if all(_known(name) for part in shorter for name in part):
            return shorter
    if "/" in text and " " not in text:
        names = [_known(piece) for piece in text.split("/")]
        if all(names):
            # The narrower name makes the more useful quote.
            return [sorted(names, key=lambda name: name in _BROAD_ALIASES)]
    pieces = [piece for piece in re.split(r",? and |, | & ", text) if piece]
    if len(pieces) > 1:
        first = pieces[0].split()
        parts = []
        for piece in pieces:
            # "Experiment design and evaluation" means experiment evaluation too.
            shared = _known(f"{first[0]} {piece}") if len(first) > 1 else None
            parts.append(_known(piece) or shared)
        if all(parts):
            return [[name] for name in parts]
    if terms := find_terms(text):
        remainder = text
        for term in reversed(terms):
            remainder = remainder[: term.start] + remainder[term.end :]
        if not content_words(remainder):
            return [[term.name] for term in terms]
    return [[text]]


def _evidence(item: ResumeEvidence, because: str) -> SkillEvidence:
    return SkillEvidence(
        quote=item.text, source_section=item.source_section, source_title=item.title,
        because=because,
    )


def _phrase_in(item: ResumeEvidence, phrases: Iterable[str]) -> str | None:
    return next((found for phrase in phrases if (found := mention_in(item, phrase))), None)


def _pattern_in(item: ResumeEvidence, patterns: Iterable[re.Pattern[str]]) -> str | None:
    if item.source_section == "contact":
        return None
    for pattern in patterns:
        found = pattern.search(item.text)
        if found and not is_aspiration(item.text[: found.end()]):
            return found.group(0)
    return None


def _support_in(name: str, item: ResumeEvidence) -> tuple[_Support, str]:
    """Judge what one statement shows for one known or unknown skill name."""
    in_use = demonstrates(item)
    aliases = _BROAD_ALIASES.get(name) or aliases_for(name)
    if found := _phrase_in(item, aliases):
        return (_Support.NAMED if in_use else _Support.LISTED), found
    kind = _phrase_in(item, kinds_of(name)) or _pattern_in(item, _KIND_PATTERNS.get(name, ()))
    if kind:
        return (_Support.KIND if in_use else _Support.RELATED), kind
    related = _phrase_in(item, related_for(name)) or _pattern_in(
        item, _RELATED_PATTERNS.get(name, ())
    )
    return (_Support.RELATED, related) if related else (_Support.NONE, "")


def _rank(item: ResumeEvidence) -> int:
    """Prefer full statements about work over titles and memberships."""
    order = {"work_experience": 0, "projects": 0, "publications": 1}
    return order.get(item.source_section, 2) * 2 + (len(item.text.split()) < 8)


def _find(names: list[str], label: str, items: list[ResumeEvidence]) -> _Finding:
    found = []
    for item in items:
        support, because = max(_support_in(name, item) for name in names)
        if support:
            found.append((support, item, because))
    if found:
        best = max(support for support, _, _ in found)
        chosen = sorted(
            (because.lower() in _BROAD, _rank(item), n)
            for n, (level, item, because) in enumerate(found) if level == best
        )
        return _Finding(label, best, [_evidence(*found[n][1:]) for _, _, n in chosen])

    # An unknown skill can still share all of its words with one statement.
    wanted = content_words(label)
    if len(wanted) > 1 and not _known(label):
        for item in items:
            if demonstrates(item) and wanted <= content_words(item.text):
                if not is_aspiration(item.text):
                    return _Finding(
                        label, _Support.RELATED, [_evidence(item, "uses the same words")]
                    )
    return _Finding(label, _Support.NONE, [])


def _find_research(field: str, label: str, items: list[ResumeEvidence]) -> _Finding:
    """Look for research in a field: a publication or research work that involves the field."""
    names = [name for part in _parts(field) for name in part]
    strong, weak = [], []
    for item in items:
        support, because = max(_support_in(name, item) for name in names)
        if not support:
            continue
        is_work = item.source_section == "publications" or _RESEARCH_WORK.search(
            f"{item.title or ''} {item.text}"
        )
        if is_work and support >= _Support.KIND:
            strong.append(_evidence(item, because))
        elif re.search(r"\bresearch\b", item.text, re.IGNORECASE):
            weak.append(_evidence(item, because))
    if strong:
        return _Finding(label, _Support.KIND, strong)
    return _Finding(label, _Support.RELATED if weak else _Support.NONE, weak)


def _by_fixed_rules(skill: str, resume: ResumeProfile) -> SkillGapResult:
    """Leave degrees, years, soft skills, and logistics to the requirement matcher."""
    match = match_requirement(
        JobRequirement(id="GAP", description=skill, requirement_type=RequirementType.REQUIRED),
        resume,
    )
    status = {
        MatchType.DIRECT: SkillGapStatus.ALREADY_NAMED,
        MatchType.NO_EVIDENCE: SkillGapStatus.NOT_FOUND,
    }.get(match.match_type, SkillGapStatus.PARTLY_SUPPORTED)
    return SkillGapResult(
        skill=skill, status=status, explanation=match.explanation,
        evidence=[
            SkillEvidence(
                quote=trace.text, source_section=trace.source_section,
                source_title=trace.source_title, because=", ".join(trace.matched_terms),
            )
            for trace in match.evidence_traces[:MAX_QUOTES]
        ],
        suggestion=(
            "Keep dates, degrees, and years exactly as they are. Do not add this as a keyword."
        ),
    )


def _is_listed(skill: str, items: list[ResumeEvidence]) -> bool:
    """Whether the skills section uses this exact term, which is what keyword scanners look for."""
    return any(item.source_section == "skills" and mentions(item.text, skill) for item in items)


def _place(evidence: SkillEvidence) -> str:
    return evidence.source_title or f"the {evidence.source_section.replace('_', ' ')} section"


def _judge(skill: str, items: list[ResumeEvidence]) -> SkillGapResult:
    research = _RESEARCH_SKILL.match(skill.strip())
    if research and not _known(skill):
        findings = [_find_research(research["field"], skill, items)]
    else:
        parts = [["open source"]] if _CONTRIBUTIONS.match(skill.strip()) else _parts(skill)
        findings = [
            _find(names, " or ".join(names) if len(parts) > 1 else skill, items)
            for names in parts
        ]
    levels = [finding.support for finding in findings]
    absent = [finding.part for finding in findings if not finding.support]
    # One quote for every part comes before a second quote for any of them.
    evidence: list[SkillEvidence] = []
    for position in range(MAX_QUOTES):
        for finding in findings:
            quote = finding.evidence[position : position + 1]
            if quote and quote[0].quote not in {seen.quote for seen in evidence}:
                evidence.extend(quote)
    evidence = evidence[: max(MAX_QUOTES, len(findings))]

    if max(levels) == _Support.NONE:
        return SkillGapResult(
            skill=skill, status=SkillGapStatus.NOT_FOUND,
            explanation=(
                "No supporting statement was found. This does not prove the candidate lacks it."
            ),
            suggestion=f"Leave {skill} out unless the candidate confirms they have done it.",
        )
    first = evidence[0]
    if min(levels) >= _Support.KIND:
        named = min(levels) == _Support.NAMED
        status = SkillGapStatus.ALREADY_NAMED if named else SkillGapStatus.SHOWN_IN_OTHER_WORDS
        shows = f'research work involving "{first.because}"' if research else (
            f'this, as "{first.because}",'
        )
        explanation = f"The resume shows {shows} in {_place(first)}."
        if all(_TEACHING.search(quote.source_title or "") for quote in evidence):
            explanation += " The evidence comes from teaching, so do not present it as other work."
        return SkillGapResult(
            skill=skill, status=status, explanation=explanation, evidence=evidence,
            suggestion=(
                f'Use the term "{skill}" where the quoted work is described, and change none of '
                "its facts."
            ),
        )
    if absent:
        explanation = f"Part of this is supported, but nothing shows {', '.join(absent)}."
    elif min(levels) == _Support.LISTED:
        explanation = (
            f'"{first.because}" is only listed or studied; no statement shows it in use.'
        )
    else:
        explanation = (
            f'"{first.because}" in {_place(first)} is related, but does not establish {skill}.'
        )
    return SkillGapResult(
        skill=skill, status=SkillGapStatus.PARTLY_SUPPORTED, explanation=explanation,
        evidence=evidence,
        suggestion=(
            f"Ask the candidate what they did with {skill}. Add it only with a true statement of "
            "where it was used."
        ),
    )


def _check_quote(
    proposal: ProposedEvidence, items: list[ResumeEvidence]
) -> ResumeEvidence | str:
    """Return the statement a quote comes from, or the reason it cannot be used."""
    words = squash(proposal.quote)
    if len(words.split()) < MIN_QUOTE_WORDS:
        return f"The quote is too short. Copy at least {MIN_QUOTE_WORDS} words."
    source = [item for item in items if f" {words} " in f" {squash(item.text)} "]
    if not source:
        return "These words do not appear in a single resume statement."
    shown = [item for item in source if item.source_section != "contact" and demonstrates(item)]
    if not shown:
        return "The quote comes from a list, a summary, or studies, not from work done."
    if is_aspiration(shown[0].text):
        return "The statement describes an interest or a lack of experience, not work done."
    tools = find_tools(proposal.skill)
    if any(
        not any(mentions(shown[0].text, alias) for alias in aliases_for(tool)) for tool in tools
    ):
        return f"The statement does not mention {', '.join(tools)}. Similar products do not count."
    return shown[0]


def _apply_quotes(
    results: list[SkillGapResult], proposals: list[ProposedEvidence], items: list[ResumeEvidence]
) -> list[RejectedQuote]:
    rejected = []
    by_skill = {result.skill.lower(): result for result in results}
    for proposal in proposals:
        result = by_skill.get(proposal.skill.strip().lower())
        if result is None:
            outcome: ResumeEvidence | str = "This skill is not in missing_skills."
        elif needs_fixed_rules(result.skill):
            outcome = "Degrees, years, soft skills, and logistics cannot be settled by a quote."
        else:
            outcome = _check_quote(proposal, items)
        if isinstance(outcome, str):
            rejected.append(
                RejectedQuote(skill=proposal.skill, quote=proposal.quote, reason=outcome)
            )
            continue
        if result.status in {SkillGapStatus.ALREADY_NAMED, SkillGapStatus.SHOWN_IN_OTHER_WORDS}:
            continue  # Already supported without help.
        if result.status != SkillGapStatus.NEEDS_CONFIRMATION:
            result.status = SkillGapStatus.NEEDS_CONFIRMATION
            result.evidence = []
            result.explanation = (
                "The quote is in the resume and describes work done. Whether it shows "
                f"{result.skill} is the caller's judgment, which this tool did not check."
            )
            result.suggestion = (
                f"Show the candidate the quote and ask whether {result.skill} describes it "
                "accurately. Add the term only if they agree."
            )
        if outcome.text not in {quote.quote for quote in result.evidence}:
            result.evidence.append(_evidence(outcome, "proposed by the caller"))
    return rejected


def _job_sentences(skill: str, sentences: list[str]) -> list[str]:
    """Find what the job posting itself says about a skill, required sentences first."""
    names = [skill, *(alias for part in _parts(skill) for n in part for alias in aliases_for(n))]
    named = [text for text in sentences if any(mentions(text, name) for name in names)]
    wanted = content_words(skill)
    return named or [text for text in sentences if wanted and wanted <= content_words(text)]


def check_skill_gaps(
    resume: ResumeProfile,
    missing_skills: list[str],
    job_description: str | None = None,
    proposed_evidence: list[ProposedEvidence] | None = None,
) -> SkillGapReport:
    """Report which supposedly missing skills the resume supports, with quotes."""
    items = evidence_items(resume)
    unique: dict[str, str] = {}
    for skill in missing_skills:
        if name := " ".join(skill.split()):
            unique.setdefault(name.lower(), name)
    skills = list(unique.values())
    results = [
        _by_fixed_rules(skill, resume) if needs_fixed_rules(skill) else _judge(skill, items)
        for skill in skills
    ]
    rejected = _apply_quotes(results, proposed_evidence or [], items)

    if job_description:
        job = extract_requirements(job_description, title="")
        sentences = [
            requirement.description for requirement in
            (*job.requirements, *job.preferred_qualifications, *job.responsibilities)
        ]
        for result in results:
            about = _job_sentences(result.skill, sentences)
            result.job_context = about[0] if about else None
            if about and all(_SOFTENED.search(text) for text in about):
                result.explanation += " The job asks only for interest or familiarity."

    supported = {SkillGapStatus.ALREADY_NAMED, SkillGapStatus.SHOWN_IN_OTHER_WORDS}
    unsure = {SkillGapStatus.PARTLY_SUPPORTED, SkillGapStatus.NEEDS_CONFIRMATION}
    backed = [r.skill for r in results if r.status in supported]
    ask = [r.skill for r in results if r.status in unsure]
    absent = [r.skill for r in results if r.status == SkillGapStatus.NOT_FOUND]
    return SkillGapReport(
        summary=(
            f"Of {len(results)} skills reported as missing, the resume supports {len(backed)}, "
            f"may support {len(ask)}, and shows no evidence for {len(absent)}."
        ),
        results=results,
        safe_to_add=[
            skill for skill in backed
            if not needs_fixed_rules(skill) and not _is_listed(skill, items)
        ],
        ask_candidate=ask,
        leave_out=absent,
        rejected_quotes=rejected,
    )
