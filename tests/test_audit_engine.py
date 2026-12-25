
"""Tests for evidence-aware resume audit reports."""

from resume_intelligence.engines.audit_engine import generate_audit_report
from resume_intelligence.models.evidence import MatchType
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import Project, ResumeProfile, Skill


def make_requirement(
    requirement_id: str,
    description: str,
    keywords: list[str] | None = None,
) -> JobRequirement:
    return JobRequirement(
        id=requirement_id,
        description=description,
        requirement_type=RequirementType.REQUIRED,
        keywords=keywords or [],
    )


def test_audit_marks_skills_only_as_partial_evidence():
    resume = ResumeProfile(
        name="Jane Doe",
        skills=[Skill(name="Python")],
    )

    report = generate_audit_report(
        resume=resume,
        job_title="AI Engineer",
        requirements=[
            make_requirement("REQ-1", "Python experience", ["Python"])
        ],
    )

    assert report.job_title == "AI Engineer"
    assert report.candidate_name == "Jane Doe"
    assert len(report.matches) == 1
    assert report.matches[0].match_type == MatchType.PARTIAL
    assert report.matches[0].evidence_traces
    assert report.matches[0].evidence_traces[0].text == "Python"
    assert report.matches[0].evidence_traces[0].source_section == "skills"
    assert "skills section" in report.matches[0].explanation


def test_audit_identifies_partial_evidence():
    resume = ResumeProfile(
        projects=[
            Project(
                title="Cloud project",
                description="Worked on cloud infrastructure.",
            )
        ]
    )

    report = generate_audit_report(
        resume=resume,
        job_title="Cloud Engineer",
        requirements=[
            make_requirement(
                "REQ-2",
                "Experience with cloud infrastructure deployment",
            )
        ],
    )

    assert report.matches[0].match_type == MatchType.PARTIAL
    assert report.overlooked_evidence
    assert report.recommendations


def test_audit_identifies_requirements_without_evidence():
    resume = ResumeProfile(
        skills=[Skill(name="Python")],
    )

    report = generate_audit_report(
        resume=resume,
        job_title="Platform Engineer",
        requirements=[
            make_requirement(
                "REQ-3",
                "Kubernetes deployment experience",
            )
        ],
    )

    assert report.genuinely_missing == [
        "Kubernetes deployment experience"
    ]
    assert report.matches[0].match_type == MatchType.NO_EVIDENCE
    assert report.matches[0].evidence_traces == []
    assert any(
        "Verify whether relevant experience exists" in recommendation
        for recommendation in report.recommendations
    )


def test_audit_compares_original_and_tailored_resumes():
    original = ResumeProfile(
        name="Jane Doe",
        skills=[Skill(name="Python")],
    )

    tailored = ResumeProfile(
        name="Jane Doe",
        skills=[
            Skill(name="Python"),
            Skill(name="PyTorch"),
        ],
        projects=[
            Project(
                title="Machine Learning Project",
                description="Built a Python machine learning pipeline.",
            )
        ],
    )

    report = generate_audit_report(
        resume=original,
        tailored_resume=tailored,
        job_title="Machine Learning Engineer",
        requirements=[
            make_requirement("REQ-4", "Python experience", ["Python"]),
            make_requirement("REQ-5", "PyTorch experience", ["PyTorch"]),
        ],
    )

    assert len(report.comparisons) == 2
    assert report.comparisons[0].requirement_id == "REQ-4"
    assert report.comparisons[1].requirement_id == "REQ-5"
    assert all(
        comparison.original_match
        and comparison.tailored_match
        for comparison in report.comparisons
    )


def test_audit_without_tailored_resume_has_no_comparisons():
    resume = ResumeProfile(
        skills=[Skill(name="Python")],
    )

    report = generate_audit_report(
        resume=resume,
        job_title="Software Engineer",
        requirements=[
            make_requirement("REQ-6", "Python experience", ["Python"])
        ],
    )

    assert report.comparisons == []
