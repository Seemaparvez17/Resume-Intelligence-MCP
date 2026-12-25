"""Suggest truthful ways to present evidence that a resume already contains.

Suggestions only point at existing text or ask the candidate to confirm something. They never
supply a skill, result, or figure for the candidate to paste in.
"""

import re
from dataclasses import dataclass, field

from resume_intelligence.engines.evidence_matcher import evidence_items, is_rarely_on_resumes
from resume_intelligence.engines.qualifications import parse_degree, parse_years
from resume_intelligence.engines.taxonomy import aliases_for, canonical_name, mentions, written_as
from resume_intelligence.models.evidence import (
    EvidenceMatch,
    EvidenceStrength,
    EvidenceTrace,
    Improvement,
    ImprovementKind,
    MatchType,
)
from resume_intelligence.models.job import RequirementType
from resume_intelligence.models.resume import ResumeProfile

_WEAK_OPENING = re.compile(
    r"^(?:was |were )?(responsible for|helped(?: to| with)?|assisted(?: with| in)?|"
    r"worked (?:on|with)|"
    r"involved in|participated in|tasked with|duties included|in charge of)\b",
    re.IGNORECASE,
)
_WORK_SECTIONS = {"work_experience", "projects", "leadership"}
_ORDER = list(ImprovementKind)


@dataclass
class _TermUse:
    """Everything the resume shows about one skill the job asks for."""

    name: str
    shown: list[EvidenceTrace] = field(default_factory=list)
    related: list[EvidenceTrace] = field(default_factory=list)
    listed: list[EvidenceTrace] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)

    def add(self, term: str, trace: EvidenceTrace) -> None:
        """File a statement by what it says about this skill, not about others it mentions."""
        if trace.strength == EvidenceStrength.CLAIMED:
            self.listed.append(trace)
        elif any(mentions(trace.text, phrase) for phrase in aliases_for(term)):
            self.shown.append(trace)
        else:
            self.related.append(trace)


def _names_skill(term: str) -> bool:
    return parse_years(term) is None and parse_degree(term) is None and (
        canonical_name(term) is not None or "," not in term
    )


def _collect_terms(matches: list[EvidenceMatch]) -> dict[str, _TermUse]:
    uses: dict[str, _TermUse] = {}
    for match in matches:
        for trace in match.evidence_traces:
            for term in filter(_names_skill, trace.matched_terms):
                key = canonical_name(term) or term.lower()
                use = uses.setdefault(key, _TermUse(written_as(term, match.requirement)))
                use.add(term, trace)
                if match.requirement not in use.requirements:
                    use.requirements.append(match.requirement)
    return uses


def _skill_suggestions(uses: dict[str, _TermUse], resume: ResumeProfile) -> list[Improvement]:
    skills_text = "\n".join(
        item.text for item in evidence_items(resume) if item.source_section == "skills"
    )
    suggestions = []
    for key, use in uses.items():
        if use.shown:
            listed = any(mentions(skills_text, phrase) for phrase in aliases_for(key))
            if not skills_text or listed or canonical_name(key) is None:
                continue
            kind, trace = ImprovementKind.ADD_TO_SKILLS, use.shown[0]
            place = f" in {trace.source_title}" if trace.source_title else ""
            text = (
                f"The resume already shows {use.name}{place}, but the skills section leaves "
                "it out. Add it there so that a quick reader sees it."
            )
        elif use.related:
            kind, trace = ImprovementKind.NAME_EXPLICITLY, use.related[0]
            text = (
                f"This work relates to {use.name}, but the resume never says so. "
                "If that is an accurate description, use the job's term in this statement."
            )
        else:
            kind, trace = ImprovementKind.SHOW_IN_USE, use.listed[0]
            if trace.source_section in {"education", "certifications"}:
                where = "appears only as something studied or certified"
            else:
                where = "is listed, but no statement shows it in use"
            text = (
                f"{use.name} {where}. If the candidate has used it, say where and for what in "
                "that job or project. If not, leave it as it is."
            )
        suggestions.append(
            Improvement(
                kind=kind, subject=use.name, suggestion=text, current_text=trace.text,
                source_title=trace.source_title, requirements=use.requirements,
            )
        )
    return suggestions


def _gap_suggestions(matches: list[EvidenceMatch], uses: dict[str, _TermUse]) -> list[Improvement]:
    suggestions = []
    for match in matches:
        # Responsibilities describe the future job, so a resume need not mirror them.
        if match.requirement_type == RequirementType.RESPONSIBILITY:
            continue
        if match.match_type == MatchType.NO_EVIDENCE and is_rarely_on_resumes(match.requirement):
            text = "A resume rarely settles this. Cover it in conversation, not with a new claim."
        elif match.match_type == MatchType.NO_EVIDENCE:
            text = (
                "The resume shows nothing for this. Ask the candidate. Add it only if they have "
                "done it, and otherwise leave it out."
            )
        elif match.match_type == MatchType.PARTIAL:
            absent = [
                label for label in match.missing_terms
                if not _names_skill(label) or not any(
                    mentions(label, phrase) for key in uses for phrase in aliases_for(key)
                )
            ]
            if not absent:
                continue
            text = f"Not shown: {', '.join(absent)}. Ask the candidate before adding anything."
            if any(parse_years(label) or parse_degree(label) for label in absent):
                text += " Dates and degrees must stay exactly as they are."
        else:
            continue
        suggestions.append(
            Improvement(
                kind=ImprovementKind.CONFIRM_GAP, subject=match.requirement, suggestion=text,
                requirements=[match.requirement],
            )
        )
    return suggestions


def _order_suggestions(matches: list[EvidenceMatch], resume: ResumeProfile) -> list[Improvement]:
    """Suggest leading an entry with the statement that supports this job."""
    cited: dict[tuple[str | None, str], list[str]] = {}
    for match in matches:
        for trace in match.evidence_traces:
            if trace.strength == EvidenceStrength.DEMONSTRATED:
                cited.setdefault((trace.source_title, trace.text), []).append(match.requirement)
    entries = [(position.label, position.achievements) for position in resume.work_experience]
    entries += [(project.title, project.highlights) for project in resume.projects]
    suggestions = []
    for title, statements in entries:
        ranked = [cited.get((title, statement), []) for statement in statements]
        best = max(ranked, key=len, default=[])
        if best and not ranked[0]:
            suggestions.append(
                Improvement(
                    kind=ImprovementKind.MOVE_UP, subject=title, source_title=title,
                    suggestion=(
                        "This is the most relevant statement in this entry for the job, but it is "
                        "not first. Move it to the top."
                    ),
                    current_text=statements[ranked.index(best)], requirements=best,
                )
            )
    return suggestions


def _wording_suggestions(resume: ResumeProfile) -> list[Improvement]:
    suggestions = []
    for item in evidence_items(resume):
        found = _WEAK_OPENING.match(item.text)
        if found and item.source_section in _WORK_SECTIONS:
            suggestions.append(
                Improvement(
                    kind=ImprovementKind.STRENGTHEN_WORDING, subject=item.title or "Statement",
                    suggestion=(
                        f'"{found.group(1)}" hides what the candidate did. Start with their own '
                        "action. Include a result only if they can back it up."
                    ),
                    current_text=item.text, source_title=item.title,
                )
            )
    return suggestions


def _section_suggestions(resume: ResumeProfile) -> list[Improvement]:
    titles = dict.fromkeys(
        item.title for item in resume.additional_evidence
        if item.source_section == "additional" and item.title
    )
    return [
        Improvement(
            kind=ImprovementKind.RENAME_SECTION, subject=title,
            suggestion=(
                "This heading was not recognized. A standard heading such as Experience, "
                "Projects, or Skills helps software and people find the content."
            ),
        )
        for title in titles
    ]


def suggest_improvements(
    resume: ResumeProfile, matches: list[EvidenceMatch]
) -> list[Improvement]:
    """List truthful improvements, starting with evidence the resume already has."""
    uses = _collect_terms(matches)
    suggestions = [
        *_skill_suggestions(uses, resume),
        *_order_suggestions(matches, resume),
        *_wording_suggestions(resume),
        *_section_suggestions(resume),
        *_gap_suggestions(matches, uses),
    ]
    return sorted(suggestions, key=lambda item: _ORDER.index(item.kind))
