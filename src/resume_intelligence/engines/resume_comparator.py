
"""Compare evidence across original and tailored resumes."""

from resume_intelligence.engines.evidence_matcher import (
    collect_resume_evidence,
    match_requirement,
    normalize,
)
from resume_intelligence.models.evidence import (
    EvidenceMatch,
    ResumeComparison,
)
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeProfile


def compare_resumes(
    original: ResumeProfile,
    tailored: ResumeProfile,
    requirements: list[JobRequirement],
) -> list[ResumeComparison]:
    """Compare original and tailored resume evidence for each requirement."""
    original_evidence = collect_resume_evidence(original)
    tailored_evidence = collect_resume_evidence(tailored)

    comparisons = []

    for requirement in requirements:
        original_match = match_requirement(requirement, original)
        tailored_match = match_requirement(requirement, tailored)

        original_texts = {
            normalize(item["text"]): item["text"]
            for item in original_evidence
        }
        tailored_texts = {
            normalize(item["text"]): item["text"]
            for item in tailored_evidence
        }

        newly_surfaced = [
            text
            for normalized, text in tailored_texts.items()
            if normalized not in original_texts
        ]

        omitted = [
            text
            for normalized, text in original_texts.items()
            if normalized not in tailored_texts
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
