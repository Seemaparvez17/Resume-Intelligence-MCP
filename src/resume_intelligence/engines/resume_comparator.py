"""Compare requirement-specific evidence across original and tailored resumes."""

import re
from collections import Counter
from datetime import date

from resume_intelligence.engines.evidence_matcher import (
    collect_resume_evidence,
    content_words,
    evidence_items,
    is_keyword_list,
    match_requirement,
    normalize,
    shown_in_use,
)
from resume_intelligence.engines.taxonomy import (
    aliases_for,
    find_terms,
    mentions,
    related_for,
    written_as,
)
from resume_intelligence.models.evidence import (
    ComparisonSummary,
    ComparisonVerdict,
    EvidenceChange,
    EvidenceMatch,
    EvidenceStrength,
    MatchType,
    NewClaim,
    ResumeComparison,
    RewordedEvidence,
)
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeEvidence, ResumeProfile

_RANK = {
    MatchType.NO_EVIDENCE: 0, MatchType.PARTIAL: 1, MatchType.SEMANTIC: 2, MatchType.DIRECT: 3,
}
_LABEL = {
    MatchType.NO_EVIDENCE: "no evidence", MatchType.PARTIAL: "partial evidence",
    MatchType.SEMANTIC: "related evidence", MatchType.DIRECT: "direct evidence",
}
_FIGURE = re.compile(r"(?<![\w.])[$€£]?\d[\d,]*(?:\.\d+)?(?:\s?%|[kKmMbBxX]\b|\+)?")
_YEAR = re.compile(r"(?:19|20)\d\d")


def _absent_from(match: EvidenceMatch, texts: set[str]) -> list[str]:
    """Return the evidence behind a match that the other resume does not contain."""
    unique = {normalize(text): text for text in match.evidence}
    return [text for key, text in unique.items() if key not in texts]


def _pair_rewordings(
    original: list[ResumeEvidence], tailored: list[ResumeEvidence]
) -> list[RewordedEvidence]:
    """Pair statements that share most of their wording, closest pairs first."""
    def words(items: list[ResumeEvidence], other: list[ResumeEvidence]) -> dict[str, set[str]]:
        kept = {normalize(item.text) for item in other}
        return {
            item.text: content_words(item.text) for item in items
            if normalize(item.text) not in kept and len(item.text.split()) >= 4
            and not is_keyword_list(item.text)
        }

    before, after = words(original, tailored), words(tailored, original)
    candidates = []
    for old, old_words in before.items():
        for new, new_words in after.items():
            shared = len(old_words & new_words)
            if shared >= 2 and shared >= 0.5 * min(len(old_words), len(new_words)):
                candidates.append((shared / len(old_words | new_words), old, new))
    pairs, used = [], set()
    for _, old, new in sorted(candidates, key=lambda candidate: -candidate[0]):
        if ("old", old) not in used and ("new", new) not in used:
            used |= {("old", old), ("new", new)}
            pairs.append(RewordedEvidence(original=old, revised=new))
    return pairs


def _supports(text: str, term: str) -> bool:
    """Whether text names a skill or something closely related to it."""
    return any(mentions(text, phrase) for phrase in (*aliases_for(term), *related_for(term)))


def _classify(
    original: EvidenceMatch, tailored: EvidenceMatch, surfaced: list[str], shown: str
) -> tuple[EvidenceChange, str]:
    """Judge a change by the evidence behind it, so that adding keywords earns nothing."""
    before, after = _RANK[original.match_type], _RANK[tailored.match_type]
    moved = f"{_LABEL[original.match_type]} to {_LABEL[tailored.match_type]}"
    difference = after - before
    if not difference and tailored.match_type == MatchType.PARTIAL:
        difference = round(tailored.confidence - original.confidence, 2)
        moved = "one level of partial evidence to another"
    if difference < 0:
        return EvidenceChange.REGRESSED, (
            f"Went from {moved}. Text that supported this requirement was removed or weakened."
        )
    if difference == 0:
        return EvidenceChange.UNCHANGED, (
            f"Both versions show {_LABEL[tailored.match_type]} for this requirement."
        )

    new = [trace for trace in tailored.evidence_traces if trace.text in surfaced]
    if new and all(trace.strength == EvidenceStrength.CLAIMED for trace in new):
        return EvidenceChange.LISTED_ONLY, (
            "The skill was added to a list or summary, but nothing shows it in use. "
            "This is not counted as an improvement."
        )
    introduced = list(dict.fromkeys(
        written_as(term, tailored.requirement)
        for trace in new if trace.strength != EvidenceStrength.CLAIMED
        for term in trace.matched_terms if not _supports(shown, term)
    ))
    if introduced:
        return EvidenceChange.UNCONFIRMED, (
            f"Went from {moved}, but only because of new claims. The original never "
            f"shows {', '.join(introduced)} in use, so confirm this before relying on it."
        )
    return EvidenceChange.IMPROVED, (
        f"Went from {moved}, based on experience the original already shows."
    )


def compare_resumes(
    original: ResumeProfile,
    tailored: ResumeProfile,
    requirements: list[JobRequirement],
    today: date | None = None,
) -> list[ResumeComparison]:
    """Compare original and tailored resume evidence for each requirement."""
    original_texts = {normalize(text) for text, _ in collect_resume_evidence(original)}
    tailored_texts = {normalize(text) for text, _ in collect_resume_evidence(tailored)}
    shown = "\n".join(shown_in_use(original))
    rewordings = _pair_rewordings(evidence_items(original), evidence_items(tailored))

    comparisons = []
    for requirement in requirements:
        original_match = match_requirement(requirement, original, today)
        tailored_match = match_requirement(requirement, tailored, today)
        surfaced = _absent_from(tailored_match, original_texts)
        omitted = _absent_from(original_match, tailored_texts)
        change, explanation = _classify(original_match, tailored_match, surfaced, shown)
        comparisons.append(
            ResumeComparison(
                requirement_id=requirement.id,
                requirement=requirement.description,
                original_match=original_match,
                tailored_match=tailored_match,
                newly_surfaced_evidence=surfaced,
                omitted_evidence=omitted,
                reworded_evidence=[
                    pair for pair in rewordings
                    if pair.original in omitted or pair.revised in surfaced
                ],
                change=change,
                change_explanation=explanation,
            )
        )
    return comparisons


def _figures(text: str) -> set[str]:
    found = (match.group(0).replace(" ", "").rstrip(",") for match in _FIGURE.finditer(text))
    return {figure for figure in found if not _YEAR.fullmatch(figure)}


def find_new_claims(original: ResumeProfile, tailored: ResumeProfile) -> list[NewClaim]:
    """List skills, figures, positions, dates, and degrees the original does not contain."""
    before = [item for item in evidence_items(original) if item.source_section != "contact"]
    known_texts = {normalize(item.text) for item in before}
    known_text = "\n".join(item.text for item in before)
    shown_text = "\n".join(shown_in_use(original))
    newly_shown = set(shown_in_use(tailored))
    known_figures = _figures(known_text)
    claims = []

    dates = {
        position.label: (position.start_date, position.end_date)
        for position in [*original.work_experience, *original.leadership]
    }
    for position in [*tailored.work_experience, *tailored.leadership]:
        period = (position.start_date, position.end_date)
        if position.label not in dates:
            detail = "position or title"
        elif dates[position.label] != period:
            detail = "dates"
        else:
            continue
        written = " - ".join(part for part in period if part)
        text = f"{position.label} ({written})" if written else position.label
        claims.append(NewClaim(text=text, source_title=position.label, details=[detail]))
    for label, old, new in (
        ("degree", [entry.degree for entry in original.education],
         [entry.degree for entry in tailored.education]),
        ("certification", [entry.name for entry in original.certifications],
         [entry.name for entry in tailored.certifications]),
    ):
        listed = {normalize(name) for name in old}
        claims.extend(
            NewClaim(text=name, details=[label]) for name in new if normalize(name) not in listed
        )

    for item in evidence_items(tailored):
        if item.source_section in {"contact", "education", "certifications"}:
            continue
        if normalize(item.text) in known_texts:
            continue
        # Describing a skill in use is a new claim when the original only lists it. A more
        # specific name for something already shown is wording.
        support = shown_text if item.text in newly_shown else known_text
        details = [
            item.text[term.start : term.end] for term in find_terms(item.text)
            if not _supports(support, term.name)
        ]
        details += sorted(_figures(item.text) - known_figures)
        if details:
            claims.append(
                NewClaim(
                    text=item.text, source_title=item.title, details=list(dict.fromkeys(details))
                )
            )
    return claims


def summarize_comparison(
    original: ResumeProfile, tailored: ResumeProfile, comparisons: list[ResumeComparison]
) -> ComparisonSummary:
    """Say whether tailoring produced stronger evidence, and what needs confirming."""
    counted = Counter(comparison.change for comparison in comparisons)
    counts = {change: counted[change] for change in EvidenceChange}
    improved, regressed = counts[EvidenceChange.IMPROVED], counts[EvidenceChange.REGRESSED]
    unconfirmed = counts[EvidenceChange.UNCONFIRMED]
    listed = counts[EvidenceChange.LISTED_ONLY]

    if improved and regressed:
        verdict = ComparisonVerdict.MIXED
        lead = "The tailored version is stronger in some places and weaker in others."
    elif regressed:
        verdict = ComparisonVerdict.WEAKER
        lead = "The tailored version gives weaker evidence for this job."
    elif improved:
        verdict = ComparisonVerdict.STRONGER
        lead = "The tailored version gives stronger evidence for this job."
    elif unconfirmed:
        verdict = ComparisonVerdict.UNCONFIRMED
        lead = "The tailored version looks stronger only because of claims not in the original."
    else:
        verdict = ComparisonVerdict.NO_MATERIAL_CHANGE
        lead = "The tailored version does not give materially stronger evidence for this job."

    def requirements(count: int) -> str:
        return f"{count} requirement{'' if count == 1 else 's'}"

    notes = []
    if improved:
        notes.append(f"{requirements(improved)} improved using experience already in the original")
    if regressed:
        notes.append(f"{requirements(regressed)} lost evidence")
    if unconfirmed:
        notes.append(f"{requirements(unconfirmed)} rose only on new claims")
    if listed:
        notes.append(f"{requirements(listed)} gained a listed keyword with nothing showing its use")
    explanation = f"{lead} {'; '.join(notes)}." if notes else lead
    return ComparisonSummary(
        verdict=verdict,
        explanation=explanation,
        counts=counts,
        claims_to_confirm=find_new_claims(original, tailored),
    )
