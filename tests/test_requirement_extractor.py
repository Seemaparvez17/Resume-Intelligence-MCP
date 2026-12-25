
from resume_intelligence.engines.requirement_extractor import (
    classify_heading,
    extract_requirements,
)
from resume_intelligence.models.job import RequirementType


def test_classifies_headings():
    assert classify_heading("Required Qualifications") == RequirementType.REQUIRED
    assert classify_heading("Preferred Qualifications") == RequirementType.PREFERRED
    assert classify_heading("Responsibilities") == RequirementType.RESPONSIBILITY


def test_extracts_required_qualifications():
    description = """
    Requirements
    - Strong Python programming skills.
    - Experience with machine learning.
    """

    job = extract_requirements(description, "AI Research Intern")

    assert len(job.requirements) == 2
    assert job.requirements[0].description == "Strong Python programming skills."
    assert job.requirements[0].requirement_type == RequirementType.REQUIRED


def test_extracts_preferred_qualifications():
    description = """
    Preferred Qualifications
    - Experience with PyTorch.
    - Familiarity with cloud computing.
    """

    job = extract_requirements(description, "ML Intern")

    assert len(job.preferred_qualifications) == 2
    assert job.preferred_qualifications[0].requirement_type == RequirementType.PREFERRED


def test_extracts_responsibilities():
    description = """
    Responsibilities
    - Build machine learning prototypes.
    - Evaluate model performance.
    """

    job = extract_requirements(description, "Research Intern")

    assert len(job.responsibilities) == 2
    assert job.responsibilities[0].requirement_type == RequirementType.RESPONSIBILITY


def test_extracts_multiple_sections():
    description = """
    Requirements
    - Python experience.

    Preferred Qualifications
    - Experience with LLMs.

    Responsibilities
    - Conduct AI research.
    """

    job = extract_requirements(
        description,
        "AI Intern",
        company="Example Company",
    )

    assert len(job.requirements) == 1
    assert len(job.preferred_qualifications) == 1
    assert len(job.responsibilities) == 1
    assert job.company == "Example Company"


def test_ignores_unrecognized_sections():
    description = """
    About the Company
    We build innovative technology.

    Requirements
    - Python experience.
    """

    job = extract_requirements(description, "Developer")

    assert len(job.requirements) == 1
