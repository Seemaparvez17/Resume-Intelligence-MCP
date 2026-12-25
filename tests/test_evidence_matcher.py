
from resume_intelligence.engines.evidence_matcher import (
    match_requirement,
    match_requirements,
)
from resume_intelligence.models.evidence import MatchType
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import Project, ResumeProfile, Skill


def sample_resume() -> ResumeProfile:
    return ResumeProfile(
        name="Test Candidate",
        summary="Computer science researcher working on AI security.",
        skills=[
            Skill(name="Python"),
            Skill(name="PyTorch"),
        ],
        projects=[
            Project(
                title="SAPPHION",
                description=(
                    "Developed a multi-agent AI security system with "
                    "policy verification and prompt injection defenses."
                ),
                technologies=["Python", "PyTorch"],
                outcomes=["Evaluated agents using a pre-registered protocol."],
            )
        ],
    )


def make_requirement(description: str, keywords: list[str] | None = None):
    return JobRequirement(
        id="REQ-1",
        description=description,
        requirement_type=RequirementType.REQUIRED,
        keywords=keywords or [],
    )


def test_direct_match():
    result = match_requirement(
        make_requirement("PyTorch experience", ["PyTorch"]),
        sample_resume(),
    )

    assert result.match_type == MatchType.DIRECT
    assert result.evidence
    assert "skills" in result.source_sections


def test_semantic_agentic_ai_match():
    result = match_requirement(
        make_requirement("Experience with Agentic AI"),
        sample_resume(),
    )

    assert result.match_type == MatchType.SEMANTIC
    assert any("multi-agent" in item.lower() for item in result.evidence)


def test_semantic_ai_guardrails_match():
    result = match_requirement(
        make_requirement("Experience implementing AI guardrails"),
        sample_resume(),
    )

    assert result.match_type == MatchType.SEMANTIC
    assert result.evidence


def test_semantic_experiment_design_match():
    result = match_requirement(
        make_requirement("Experience with experiment design"),
        sample_resume(),
    )

    assert result.match_type == MatchType.SEMANTIC
    assert result.evidence


def test_missing_requirement():
    result = match_requirement(
        make_requirement("Kubernetes deployment experience"),
        sample_resume(),
    )

    assert result.match_type == MatchType.NO_EVIDENCE
    assert result.evidence == []


def test_match_multiple_requirements():
    requirements = [
        make_requirement("Python", ["Python"]),
        make_requirement("Agentic AI"),
        make_requirement("Kubernetes deployment"),
    ]

    results = match_requirements(requirements, sample_resume())

    assert len(results) == 3
    assert results[0].match_type == MatchType.DIRECT
    assert results[1].match_type == MatchType.SEMANTIC
    assert results[2].match_type == MatchType.NO_EVIDENCE


def test_match_preserves_source_section():
    result = match_requirement(
        make_requirement("PyTorch", ["PyTorch"]),
        sample_resume(),
    )

    assert "skills" in result.source_sections
