
"""Compare requirement-specific evidence across original and tailored resumes."""

from resume_intelligence.engines.evidence_matcher import (
    collect_resume_evidence,
    match_requirement,
    normalize,
)
from resume_intelligence.models.evidence import ResumeComparison
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeEvidence, ResumeProfile


def _unique_evidence(
    evidence: list[tuple[str, str]],
) -> list[tuple[str, str]]:
    """Remove duplicate evidence while preserving its first occurrence."""
    unique: dict[str, tuple[str, str]] = {}

    for text, section in evidence:
        normalized = normalize(text)
        if normalized and normalized not in unique:
            unique[normalized] = (text, section)

    return list(unique.values())


def _relevant_evidence(
    requirement: JobRequirement,
    evidence: list[tuple[str, str]],
) -> list[str]:
    """Return only evidence that matches a particular requirement."""
    relevant = []

    for text, section in evidence:
        isolated_resume = ResumeProfile(
            additional_evidence=[
                ResumeEvidence(
                    text=text,
                    source_section=section,
                )
            ]
        )

        match = match_requirement(requirement, isolated_resume)

        if match.evidence:
            relevant.append(text)

    return relevant


def compare_resumes(
    original: ResumeProfile,
    tailored: ResumeProfile,
    requirements: list[JobRequirement],
) -> list[ResumeComparison]:
    """Compare original and tailored resume evidence for each requirement."""
    original_evidence = _unique_evidence(
        collect_resume_evidence(original)
    )
    tailored_evidence = _unique_evidence(
        collect_resume_evidence(tailored)
    )

    original_texts = {
        normalize(text): text
        for text, _ in original_evidence
    }
    tailored_texts = {
        normalize(text): text
        for text, _ in tailored_evidence
    }

    comparisons = []

    for requirement in requirements:
        original_match = match_requirement(requirement, original)
        tailored_match = match_requirement(requirement, tailored)

        original_relevant = _relevant_evidence(
            requirement,
            original_evidence,
        )
        tailored_relevant = _relevant_evidence(
            requirement,
            tailored_evidence,
        )

        original_relevant_keys = {
            normalize(text)
            for text in original_relevant
        }
        tailored_relevant_keys = {
            normalize(text)
            for text in tailored_relevant
        }

        newly_surfaced = [
            text
            for text in tailored_relevant
            if normalize(text) not in original_texts
            and normalize(text) not in original_relevant_keys
        ]

        omitted = [
            text
            for text in original_relevant
            if normalize(text) not in tailored_texts
            and normalize(text) not in tailored_relevant_keys
        ]

        comparisons.append(
            ResumeComparison(
                requirement_id=requirement.id,
                requirement=requirement.description,
                original_match=original_match,
                tailored_match=tailored_match,
                newly_surfaced_evidence=newly_surfaced,
                omitted_evidence=omitted,
            )
        )

    return comparisons
