
"""Tests for original and tailored resume comparison."""

from resume_intelligence.engines.resume_comparator import compare_resumes
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import (
    Project,
    ResumeProfile,
    Skill,
)


def make_requirement() -> JobRequirement:
    return JobRequirement(
        id="REQ-1",
        description="Experience with Python",
        requirement_type=RequirementType.REQUIRED,
        keywords=["Python"],
    )


def test_comparison_detects_evidence_in_both_resumes():
    original = ResumeProfile(
        skills=[Skill(name="Python")],
    )
    tailored = ResumeProfile(
        skills=[Skill(name="Python")],
    )

    result = compare_resumes(original, tailored, [make_requirement()])

    assert len(result) == 1
    assert result[0].original_match.evidence
    assert result[0].tailored_match.evidence


def test_comparison_detects_newly_surfaced_evidence():
    original = ResumeProfile(
        skills=[Skill(name="Python")],
    )
    tailored = ResumeProfile(
        skills=[Skill(name="Python")],
        projects=[
            Project(
                title="AI Security Project",
                description="Built an AI security evaluation pipeline.",
                technologies=["PyTorch"],
            )
        ],
    )

    result = compare_resumes(original, tailored, [make_requirement()])

    assert any(
        "AI security evaluation pipeline" in item
        for item in result[0].newly_surfaced_evidence
    )


def test_comparison_detects_omitted_evidence():
    original = ResumeProfile(
        skills=[Skill(name="Python"), Skill(name="TensorFlow")],
    )
    tailored = ResumeProfile(
        skills=[Skill(name="Python")],
    )

    result = compare_resumes(original, tailored, [make_requirement()])

    assert "TensorFlow" in result[0].omitted_evidence


def test_comparison_handles_no_evidence():
    original = ResumeProfile()
    tailored = ResumeProfile()

    result = compare_resumes(original, tailored, [make_requirement()])

    assert len(result) == 1
    assert not result[0].original_match.evidence
    assert not result[0].tailored_match.evidence
