
"""Generate evidence-aware resume audit reports."""

from resume_intelligence.engines.evidence_matcher import match_requirements
from resume_intelligence.engines.resume_comparator import compare_resumes
from resume_intelligence.models.evidence import AuditReport
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeProfile


def generate_audit_report(
    resume: ResumeProfile,
    job_title: str,
    requirements: list[JobRequirement],
    tailored_resume: ResumeProfile | None = None,
) -> AuditReport:
    """Generate a complete evidence-aware resume audit."""
    matches = match_requirements(requirements, resume)

    comparisons = []
    if tailored_resume is not None:
        comparisons = compare_resumes(
            original=resume,
            tailored=tailored_resume,
            requirements=requirements,
        )

    overlooked_evidence = []
    genuinely_missing = []
    recommendations = []

    for match in matches:
        if match.match_type.value in {"direct", "semantic"}:
            continue

        if match.match_type.value == "partial":
            overlooked_evidence.append(match.requirement)
            recommendations.append(
                f"Review the partial evidence for '{match.requirement}'. "
                "Consider making the relevant experience more explicit."
            )
        else:
            genuinely_missing.append(match.requirement)
            recommendations.append(
                f"No supporting evidence for '{match.requirement}' was found "
                "in the supplied resume. Verify whether relevant experience "
                "exists before treating this as a genuine qualification gap."
            )

    if tailored_resume is not None:
        for comparison in comparisons:
            if comparison.omitted_evidence:
                recommendations.append(
                    f"Review evidence omitted during tailoring for "
                    f"'{comparison.requirement}'. Ensure relevant qualifications "
                    "are not accidentally removed."
                )

    return AuditReport(
        job_title=job_title,
        candidate_name=resume.name,
        matches=matches,
        comparisons=comparisons,
        genuinely_missing=genuinely_missing,
        overlooked_evidence=overlooked_evidence,
        recommendations=recommendations,
    )
