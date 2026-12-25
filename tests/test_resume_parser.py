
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
    ADDITIONAL DETAILS
    AWS Cloud Practitioner
    """

    resume = parse_resume_text(text)

    assert any(
        item.source_section == "additional"
        and "AWS Cloud Practitioner" in item.text
        for item in resume.additional_evidence
    )


def test_recognizes_hpe_resume_section_headings():
    assert normalize_heading("PUBLICATIONS AND SCHOLARLY WORK") == "publications"
    assert normalize_heading("CERTIFICATIONS & ACHIEVEMENTS") == "certifications"
    assert (
        normalize_heading("LEADERSHIP, ACADEMIC SERVICE AND OUTREACH")
        == "leadership"
    )


def test_preserves_hpe_resume_sections_with_correct_evidence_sources():
    text = """
    PUBLICATIONS AND SCHOLARLY WORK
    G-code Based Defect Detection in 3D Printing, ICSC 2026

    CERTIFICATIONS & ACHIEVEMENTS
    Fine-Tuning Large Language Models - DeepLearning.AI

    LEADERSHIP, ACADEMIC SERVICE AND OUTREACH
    Student Senator, Graduate Student Council
    """

    resume = parse_resume_text(text)
    sources = {
        (item.text, item.source_section)
        for item in resume.additional_evidence
    }

    assert (
        "G-code Based Defect Detection in 3D Printing, ICSC 2026",
        "publications",
    ) in sources
    assert (
        "Fine-Tuning Large Language Models - DeepLearning.AI",
        "certifications",
    ) in sources
    assert (
        "Student Senator, Graduate Student Council",
        "leadership",
    ) in sources
