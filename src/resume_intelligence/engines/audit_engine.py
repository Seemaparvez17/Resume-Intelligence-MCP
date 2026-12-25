"""Generate evidence-aware resume audit reports."""

from datetime import date

from resume_intelligence.engines.evidence_matcher import match_requirements
from resume_intelligence.engines.improvement_engine import suggest_improvements
from resume_intelligence.engines.resume_comparator import compare_resumes, summarize_comparison
from resume_intelligence.models.evidence import (
    AuditReport,
    AuditSummary,
    EvidenceChange,
    EvidenceMatch,
    MatchCounts,
    MatchType,
)
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import ResumeProfile


def _count(matches: list[EvidenceMatch]) -> MatchCounts:
    counts = {kind.value: 0 for kind in MatchType}
    for match in matches:
        counts[match.match_type.value] += 1
    return MatchCounts(total=len(matches), **counts)


def _summarize(matches: list[EvidenceMatch]) -> AuditSummary:
    def of_type(kind: RequirementType) -> MatchCounts:
        return _count([match for match in matches if match.requirement_type == kind])

    required = of_type(RequirementType.REQUIRED)
    scope, label = (required, "required qualifications") if required.total else (
        _count(matches), "requirements"
    )
    return AuditSummary(
        overview=(
            f"Of {scope.total} {label}, the resume demonstrates {scope.direct}, shows related "
            f"experience for {scope.semantic}, partly supports {scope.partial}, and shows no "
            f"evidence for {scope.no_evidence}. Missing evidence does not prove a missing skill."
        ),
        overall=_count(matches),
        required=required,
        preferred=of_type(RequirementType.PREFERRED),
        responsibilities=of_type(RequirementType.RESPONSIBILITY),
    )


def _profile_warnings(resume: ResumeProfile, label: str = "resume") -> list[str]:
    """Report signs that a resume was not read completely."""
    warnings = []
    if resume.name is None:
        warnings.append(f"No candidate name could be identified in the {label}.")
    if not (resume.work_experience or resume.projects or resume.publications):
        warnings.append(
            f"No work experience, projects, or publications were identified in the {label}, so "
            "most skills can only be partial matches. Check that its section headings are clear."
        )
    unrecognized = dict.fromkeys(
        item.title for item in resume.additional_evidence
        if item.source_section == "additional" and item.title
    )
    if unrecognized:
        warnings.append(
            f"These {label} sections were not recognized; their text was kept and searched as "
            f"general evidence: {', '.join(unrecognized)}."
        )
    return warnings


def generate_audit_report(
    resume: ResumeProfile,
    job_title: str,
    requirements: list[JobRequirement],
    tailored_resume: ResumeProfile | None = None,
    company: str | None = None,
    warnings: list[str] | None = None,
    today: date | None = None,
    matches: list[EvidenceMatch] | None = None,
) -> AuditReport:
    """Generate a complete evidence-aware resume audit, from given matches if there are any."""
    if matches is None:
        matches = match_requirements(requirements, resume, today)
    report_warnings = [*(warnings or []), *_profile_warnings(resume)]

    comparisons = []
    comparison_summary = None
    if tailored_resume is not None:
        comparisons = compare_resumes(
            original=resume,
            tailored=tailored_resume,
            requirements=requirements,
            today=today,
        )
        comparison_summary = summarize_comparison(resume, tailored_resume, comparisons)
        report_warnings.extend(_profile_warnings(tailored_resume, "tailored resume"))

    overlooked_evidence = []
    missing_evidence = []
    recommendations = []

    for match in matches:
        if match.match_type in {MatchType.DIRECT, MatchType.SEMANTIC}:
            continue

        if match.match_type == MatchType.PARTIAL:
            overlooked_evidence.append(match.requirement)
            missing = ", ".join(match.missing_terms)
            gap = f" Not yet shown: {missing}." if missing else ""
            recommendations.append(
                f"Review the partial evidence for '{match.requirement}'.{gap} "
                "If the candidate has this experience, describe where it was used."
            )
        else:
            missing_evidence.append(match.requirement)
            recommendations.append(
                f"No supporting evidence for '{match.requirement}' was found "
                "in the supplied resume. Verify whether relevant experience "
                "exists before treating this as a genuine qualification gap."
            )

    for comparison in comparisons:
        if comparison.newly_surfaced_evidence:
            recommendations.append(
                f"The tailored resume adds evidence for '{comparison.requirement}' that is not "
                "in the original. Confirm that it is accurate."
            )
        reworded = {pair.original for pair in comparison.reworded_evidence}
        if comparison.change == EvidenceChange.REGRESSED or (
            set(comparison.omitted_evidence) - reworded
        ):
            recommendations.append(
                f"Review evidence omitted during tailoring for "
                f"'{comparison.requirement}'. Ensure relevant qualifications "
                "are not accidentally removed."
            )

    return AuditReport(
        job_title=job_title,
        company=company,
        candidate_name=resume.name,
        summary=_summarize(matches),
        matches=matches,
        comparisons=comparisons,
        comparison_summary=comparison_summary,
        improvements=suggest_improvements(resume, matches),
        missing_evidence=missing_evidence,
        genuinely_missing=missing_evidence,
        overlooked_evidence=overlooked_evidence,
        recommendations=recommendations,
        warnings=report_warnings,
        candidate_profile=resume,
    )
