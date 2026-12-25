"""Compare requirement-specific evidence across original and tailored resumes."""

from datetime import date

from resume_intelligence.engines.evidence_matcher import (
    collect_resume_evidence,
    match_requirement,
    normalize,
)
from resume_intelligence.models.evidence import EvidenceMatch, ResumeComparison
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeProfile


def _absent_from(match: EvidenceMatch, texts: set[str]) -> list[str]:
    """Return the evidence behind a match that the other resume does not contain."""
    unique = {normalize(text): text for text in match.evidence}
    return [text for key, text in unique.items() if key not in texts]


def compare_resumes(
    original: ResumeProfile,
    tailored: ResumeProfile,
    requirements: list[JobRequirement],
    today: date | None = None,
) -> list[ResumeComparison]:
    """Compare original and tailored resume evidence for each requirement."""
    original_texts = {normalize(text) for text, _ in collect_resume_evidence(original)}
    tailored_texts = {normalize(text) for text, _ in collect_resume_evidence(tailored)}

    comparisons = []
    for requirement in requirements:
        original_match = match_requirement(requirement, original, today)
        tailored_match = match_requirement(requirement, tailored, today)
        comparisons.append(
            ResumeComparison(
                requirement_id=requirement.id,
                requirement=requirement.description,
                original_match=original_match,
                tailored_match=tailored_match,
                newly_surfaced_evidence=_absent_from(tailored_match, original_texts),
                omitted_evidence=_absent_from(original_match, tailored_texts),
            )
        )
    return comparisons
