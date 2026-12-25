
"""Tests for job requirement extraction, including HPE-style headings."""

from resume_intelligence.engines.requirement_extractor import (
    classify_heading,
    extract_requirements,
)
from resume_intelligence.models.job import RequirementType


def test_classifies_standard_headings():
    assert classify_heading("Requirements:") == RequirementType.REQUIRED
    assert (
        classify_heading("Preferred Qualifications")
        == RequirementType.PREFERRED
    )
    assert classify_heading("Responsibilities:") == RequirementType.RESPONSIBILITY


def test_classifies_hpe_job_description_headings():
    assert classify_heading("WHAT YOU'LL DO") == RequirementType.RESPONSIBILITY
    assert (
        classify_heading("EDUCATION & EXPERIENCE")
        == RequirementType.REQUIRED
    )
    assert classify_heading("KNOWLEDGE & SKILLS") == RequirementType.REQUIRED
    assert classify_heading("ROLE OVERVIEW") == RequirementType.RESPONSIBILITY


def test_extracts_hpe_requirements_and_responsibilities():
    description = """
ROLE OVERVIEW

Join the AI Enablement team to turn AI research into reusable capabilities.

WHAT YOU'LL DO
- Research, experiment, and build using LLMs and agentic systems.
- Evaluate solutions for security, reliability, and operational requirements.

EDUCATION & EXPERIENCE
- Pursuing a Master's or PhD in Computer Science.
- Experience building AI/ML applications.

KNOWLEDGE & SKILLS
- Python proficiency.
- Familiarity with LLMs and generative AI.
- Ability to design experiments and analyze results.
"""

    job = extract_requirements(
        description=description,
        title="AI Enablement Intern",
        company="HPE Labs",
    )

    assert job.title == "AI Enablement Intern"
    assert job.company == "HPE Labs"

    assert len(job.responsibilities) == 3
    assert len(job.requirements) == 5

    extracted_text = [
        item.description
        for item in job.requirements + job.responsibilities
    ]

    assert any("Python proficiency" in item for item in extracted_text)
    assert any("agentic systems" in item for item in extracted_text)


def test_ignores_text_before_recognized_heading():
    description = """
This is introductory text.

Requirements:
- Experience with Python.
"""

    job = extract_requirements(
        description=description,
        title="AI Intern",
    )

    assert len(job.requirements) == 1
    assert job.requirements[0].description == "Experience with Python."


def test_extracts_numbered_requirements():
    description = """
Requirements:
1. Experience with Python.
2. Experience with machine learning.
"""

    job = extract_requirements(
        description=description,
        title="AI Intern",
    )

    assert len(job.requirements) == 2


def test_handles_empty_job_description():
    job = extract_requirements(
        description="",
        title="AI Intern",
    )

    assert job.requirements == []
    assert job.preferred_qualifications == []
    assert job.responsibilities == []


def test_classifies_markdown_headings():
    assert (
        classify_heading("## Required Qualifications")
        == RequirementType.REQUIRED
    )
    assert (
        classify_heading("### Preferred Qualifications:")
        == RequirementType.PREFERRED
    )
    assert (
        classify_heading("## Responsibilities")
        == RequirementType.RESPONSIBILITY
    )


def test_classifies_additional_heading_variants():
    assert (
        classify_heading("WHAT WE'RE LOOKING FOR")
        == RequirementType.REQUIRED
    )
    assert (
        classify_heading("Qualifications and Skills")
        == RequirementType.REQUIRED
    )
    assert (
        classify_heading("Nice to Have")
        == RequirementType.PREFERRED
    )


def test_stops_collecting_at_unrecognized_section_heading():
    description = """
Requirements:
    Experience with Python.

Benefits:
    Health insurance.
    Flexible working hours.
"""

    job = extract_requirements(
        description=description,
        title="AI Intern",
    )

    assert len(job.requirements) == 1
    assert job.requirements[0].description == "Experience with Python."
    assert job.preferred_qualifications == []
    assert job.responsibilities == []


def test_removes_duplicate_requirements():
    description = """
Requirements:
- Experience with Python.
- Experience with Python.
- Experience with machine learning.
"""

    job = extract_requirements(
        description=description,
        title="AI Intern",
    )

    assert len(job.requirements) == 2



def test_extracts_samsung_greenhouse_job_description_sections():
    description = """
Lab Summary:
The team researches safety and security technologies for AI agents.

Position Summary:
Research how to detect collusion among on-device agents.

Position Responsibilities:
  * Define the threat model for agents and apps.
  * Build a benchmark of benign and collusive multi-agent scenarios.
  * Design and train a detection model using fine-tuning and reinforcement learning.
  * Evaluate the model against existing agent guardrails.

Required Skills:
  * Currently pursuing a PhD in Computer Science.
  * Research experience training deep learning models.
  * Strong Python and PyTorch skills, including multi-GPU experiments.
  * Working knowledge of LLM agents or multi-agent systems.
  * Background in AI security or anomaly detection.
  * Experience designing controlled experiments.

Special Attributes:
  * Publications at NeurIPS, ICML, USENIX Security or CCS.
  * Experience with Android internals or mobile agent benchmarks.
"""
    job = extract_requirements(description, title="AI Agent Security Intern")

    assert len(job.responsibilities) == 4
    assert len(job.requirements) == 6
    assert len(job.preferred_qualifications) == 2
    assert any("multi-GPU" in item.description for item in job.requirements)
    assert any("Android" in item.description for item in job.preferred_qualifications)


def test_extracts_individual_technical_keywords_from_compound_requirement():
    description = """
Required Skills:
- Strong Python and PyTorch skills, including writing training code and
  running multi-GPU experiments.
"""
    job = extract_requirements(description, title="ML Research Intern")
    item = job.requirements[0]

    assert item.keywords == ["multi-gpu", "pytorch", "python"]
