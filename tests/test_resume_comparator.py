
"""Tests for requirement-specific original and tailored resume comparison."""

from resume_intelligence.engines.resume_comparator import compare_resumes
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import (
    Project,
    ResumeProfile,
    Skill,
)


def make_requirement(
    requirement_id: str = "REQ-1",
    description: str = "Experience with Python",
    keywords: list[str] | None = None,
) -> JobRequirement:
    return JobRequirement(
        id=requirement_id,
        description=description,
        requirement_type=RequirementType.REQUIRED,
        keywords=keywords or ["Python"],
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
    assert not result[0].newly_surfaced_evidence
    assert not result[0].omitted_evidence


def test_comparison_detects_relevant_newly_surfaced_evidence():
    original = ResumeProfile(
        skills=[Skill(name="Python")],
    )
    tailored = ResumeProfile(
        skills=[Skill(name="Python")],
        projects=[
            Project(
                title="AI Security Project",
                description=(
                    "Built a Python-based AI security evaluation pipeline."
                ),
                technologies=["PyTorch"],
            )
        ],
    )

    result = compare_resumes(original, tailored, [make_requirement()])

    assert any(
        "Python-based AI security evaluation pipeline" in item
        for item in result[0].newly_surfaced_evidence
    )


def test_comparison_detects_relevant_omitted_evidence():
    original = ResumeProfile(
        skills=[Skill(name="Python"), Skill(name="TensorFlow")],
    )
    tailored = ResumeProfile(
        skills=[Skill(name="Python")],
    )

    requirement = make_requirement(
        description="Experience with Python and TensorFlow",
        keywords=["Python", "TensorFlow"],
    )

    result = compare_resumes(original, tailored, [requirement])

    assert "TensorFlow" in result[0].omitted_evidence


def test_comparison_does_not_report_unrelated_evidence():
    original = ResumeProfile(
        skills=[Skill(name="Python")],
    )
    tailored = ResumeProfile(
        skills=[
            Skill(name="Python"),
            Skill(name="PyTorch"),
        ],
        projects=[
            Project(
                title="Unrelated Project",
                description="Designed a user interface for a website.",
            )
        ],
    )

    result = compare_resumes(
        original,
        tailored,
        [make_requirement()],
    )

    assert len(result) == 1
    assert not result[0].newly_surfaced_evidence
    assert not result[0].omitted_evidence


def test_comparison_scopes_evidence_to_each_requirement():
    original = ResumeProfile(
        skills=[Skill(name="Python")],
    )
    tailored = ResumeProfile(
        skills=[
            Skill(name="Python"),
            Skill(name="PyTorch"),
        ],
        projects=[
            Project(
                title="Python Project",
                description="Developed a Python data processing pipeline.",
            ),
            Project(
                title="PyTorch Project",
                description="Built a PyTorch neural network.",
            ),
        ],
    )

    requirements = [
        make_requirement(
            requirement_id="REQ-PYTHON",
            description="Experience with Python",
            keywords=["Python"],
        ),
        make_requirement(
            requirement_id="REQ-PYTORCH",
            description="Experience with PyTorch",
            keywords=["PyTorch"],
        ),
    ]

    result = compare_resumes(original, tailored, requirements)

    python_result = result[0]
    pytorch_result = result[1]

    assert python_result.requirement_id == "REQ-PYTHON"
    assert pytorch_result.requirement_id == "REQ-PYTORCH"

    assert any(
        "Python data processing pipeline" in item
        for item in python_result.newly_surfaced_evidence
    )

    assert any(
        "PyTorch neural network" in item
        for item in pytorch_result.newly_surfaced_evidence
    )

    assert not any(
        "PyTorch neural network" in item
        for item in python_result.newly_surfaced_evidence
    )

    assert not any(
        "Python data processing pipeline" in item
        for item in pytorch_result.newly_surfaced_evidence
    )


def test_comparison_handles_no_evidence():
    original = ResumeProfile()
    tailored = ResumeProfile()

    result = compare_resumes(original, tailored, [make_requirement()])

    assert len(result) == 1
    assert not result[0].original_match.evidence
    assert not result[0].tailored_match.evidence
    assert not result[0].newly_surfaced_evidence
    assert not result[0].omitted_evidence
