
"""Tests for the Resume Intelligence MCP server tools."""

from resume_intelligence.server import (
    analyze_resume,
    analyze_structured_resume,
    compare_resume_versions,
)


JOB_DESCRIPTION = """
Requirements:
- Experience with Python
- Experience with Kubernetes
"""


RESUME_TEXT = """
Jane Doe

Summary:
Computer Science researcher focused on AI security.

Skills:
Python, PyTorch, Machine Learning

Projects:
Multi-Agent Security System
Developed a multi-agent system for security alert analysis.
"""


def test_analyze_resume_returns_audit_report():
    result = analyze_resume.fn(
        resume_text=RESUME_TEXT,
        job_description=JOB_DESCRIPTION,
        job_title="AI Engineer Intern",
        company="Example Company",
    )

    assert result["job_title"] == "AI Engineer Intern"
    assert len(result["matches"]) == 2
    assert result["candidate_name"] == "Jane Doe"


def test_compare_resume_versions_returns_comparisons():
    tailored_text = RESUME_TEXT + """
Publications:
Research on AI security evaluation.
"""

    result = compare_resume_versions.fn(
        original_resume_text=RESUME_TEXT,
        tailored_resume_text=tailored_text,
        job_description=JOB_DESCRIPTION,
        job_title="AI Engineer Intern",
    )

    assert result["job_title"] == "AI Engineer Intern"
    assert len(result["comparisons"]) == 2
    assert result["comparisons"]


def test_analyze_structured_resume_accepts_resume_data():
    resume_data = {
        "name": "Jane Doe",
        "skills": [
            {"name": "Python"},
            {"name": "PyTorch"},
        ],
    }

    result = analyze_structured_resume.fn(
        resume_data=resume_data,
        job_description=JOB_DESCRIPTION,
        job_title="AI Engineer Intern",
    )

    assert result["candidate_name"] == "Jane Doe"
    assert len(result["matches"]) == 2


def test_analyze_resume_rejects_description_without_extractable_sections():
    import pytest

    with pytest.raises(ValueError, match="No job requirements or responsibilities"):
        analyze_resume.fn(
            resume_text=RESUME_TEXT,
            job_description="We are a fast-growing team building useful products.",
            job_title="AI Engineer Intern",
        )


def test_compare_resume_versions_rejects_description_without_extractable_sections():
    import pytest

    with pytest.raises(ValueError, match="No job requirements or responsibilities"):
        compare_resume_versions.fn(
            original_resume_text=RESUME_TEXT,
            tailored_resume_text=RESUME_TEXT,
            job_description="We are a fast-growing team building useful products.",
            job_title="AI Engineer Intern",
        )


def test_analyze_structured_resume_rejects_description_without_extractable_sections():
    import pytest

    with pytest.raises(ValueError, match="No job requirements or responsibilities"):
        analyze_structured_resume.fn(
            resume_data={"name": "Jane Doe"},
            job_description="We are a fast-growing team building useful products.",
            job_title="AI Engineer Intern",
        )
