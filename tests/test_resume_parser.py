
import pytest

from resume_intelligence.engines.resume_parser import (
    extract_pdf_text,
    normalize_heading,
    parse_resume_text,
    split_sections,
)


def test_recognizes_resume_headings():
    assert normalize_heading("Technical Skills") == "skills"
    assert normalize_heading("Professional Experience") == "work_experience"
    assert normalize_heading("Education") == "education"


def test_splits_resume_sections():
    text = """
    SUMMARY
    AI researcher working on cybersecurity.

    SKILLS
    Python
    PyTorch

    EDUCATION
    PhD in Computer Science
    """

    sections = split_sections(text)

    assert sections["summary"] == [
        "AI researcher working on cybersecurity."
    ]
    assert sections["skills"] == ["Python", "PyTorch"]
    assert sections["education"] == ["PhD in Computer Science"]


def test_extracts_skills_and_summary():
    text = """
    SUMMARY
    Researcher working on AI security.

    SKILLS
    Python, PyTorch, TensorFlow
    """

    resume = parse_resume_text(text)

    assert resume.summary == "Researcher working on AI security."
    assert {skill.name for skill in resume.skills} == {
        "Python",
        "PyTorch",
        "TensorFlow",
    }


def test_preserves_project_evidence():
    text = """
    PROJECTS
    SAPPHION
    Developed a multi-agent AI security platform.
    """

    resume = parse_resume_text(text)

    assert resume.projects
    assert any(
        "multi-agent" in item.text
        for item in resume.additional_evidence
    )


def test_rejects_missing_pdf():
    with pytest.raises(FileNotFoundError):
        extract_pdf_text("missing_resume.pdf")


def test_rejects_non_pdf_file():
    with pytest.raises(ValueError, match="Only PDF"):
        extract_pdf_text("resume.docx")


def test_preserves_unclassified_evidence():
    text = """
    CERTIFICATIONS
    AWS Cloud Practitioner
    """

    resume = parse_resume_text(text)

    assert any(
        item.source_section == "additional"
        and "AWS Cloud Practitioner" in item.text
        for item in resume.additional_evidence
    )
