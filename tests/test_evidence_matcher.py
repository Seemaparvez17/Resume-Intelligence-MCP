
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


def test_direct_match_contains_structured_evidence_traces():
    result = match_requirement(
        make_requirement("PyTorch", ["PyTorch"]),
        sample_resume(),
    )

    assert result.evidence_traces
    assert all(trace.text in result.evidence for trace in result.evidence_traces)
    assert all(
        trace.source_section in result.source_sections
        for trace in result.evidence_traces
    )
    assert all(
        trace.match_type == result.match_type
        for trace in result.evidence_traces
    )


def test_semantic_match_contains_structured_evidence_traces():
    result = match_requirement(
        make_requirement("Experience with Agentic AI"),
        sample_resume(),
    )

    assert result.evidence_traces
    assert all(
        trace.match_type == MatchType.SEMANTIC
        for trace in result.evidence_traces
    )
    assert all(trace.explanation for trace in result.evidence_traces)


def test_partial_match_contains_structured_evidence_traces():
    resume = ResumeProfile(
        projects=[
            Project(
                title="Cloud deployment project",
                description="Worked on cloud infrastructure.",
            )
        ]
    )

    result = match_requirement(
        make_requirement("Experience with cloud infrastructure deployment"),
        resume,
    )

    assert result.match_type == MatchType.PARTIAL
    assert result.evidence_traces
    assert all(
        trace.match_type == MatchType.PARTIAL
        for trace in result.evidence_traces
    )


def test_no_evidence_has_no_traces():
    result = match_requirement(
        make_requirement("Kubernetes deployment experience"),
        sample_resume(),
    )

    assert result.match_type == MatchType.NO_EVIDENCE
    assert result.evidence_traces == []


def test_skill_list_only_is_partial_not_direct_evidence():
    resume = ResumeProfile(skills=[Skill(name="PyTorch")])
    result = match_requirement(
        make_requirement("Strong PyTorch skills", ["PyTorch"]),
        resume,
    )

    assert result.match_type == MatchType.PARTIAL
    assert result.source_sections == ["skills"]
    assert "skills section" in result.explanation


def test_compound_requirement_is_not_direct_when_only_one_keyword_is_demonstrated():
    resume = ResumeProfile(
        skills=[Skill(name="Python"), Skill(name="PyTorch")],
        projects=[
            Project(
                title="Python automation",
                description="Built automation scripts for research workflows.",
                technologies=["Python"],
            )
        ],
    )
    requirement = JobRequirement(
        id="REQ-COMPOUND",
        description="Strong Python and PyTorch skills, including multi-GPU experiments.",
        requirement_type=RequirementType.REQUIRED,
        keywords=["multi-gpu", "pytorch", "python"],
    )

    result = match_requirement(requirement, resume)

    assert result.match_type == MatchType.PARTIAL
    assert "multi-gpu" in result.explanation.lower()


def test_compound_requirement_is_direct_when_all_terms_have_substantive_evidence():
    resume = ResumeProfile(
        projects=[
            Project(
                title="Distributed model training",
                description="Trained PyTorch models with Python across multi-GPU systems.",
            )
        ]
    )
    requirement = JobRequirement(
        id="REQ-COMPOUND",
        description="Strong Python and PyTorch skills, including multi-GPU experiments.",
        requirement_type=RequirementType.REQUIRED,
        keywords=["multi-gpu", "pytorch", "python"],
    )

    result = match_requirement(requirement, resume)

    assert result.match_type == MatchType.DIRECT


def test_partial_matching_ignores_trailing_punctuation():
    resume = ResumeProfile(
        projects=[
            Project(
                title="Cloud project",
                description="Worked on cloud infrastructure.",
            )
        ]
    )
    result = match_requirement(
        make_requirement("Experience with cloud infrastructure deployment"),
        resume,
    )

    assert result.match_type == MatchType.PARTIAL
    assert result.evidence
