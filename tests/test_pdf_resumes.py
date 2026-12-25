"""Tests that real PDF layouts keep their structure through extraction and parsing."""

import pytest

from resume_intelligence.engines.resume_parser import (
    extract_pdf_text_from_bytes,
    parse_resume_text,
)


def words(text: str) -> set[str]:
    return set(text.replace("|", " ").replace(",", " ").split())


def test_classic_resume_keeps_each_position_separate(classic_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(classic_pdf))

    assert resume.name == "Priya Raman"
    assert [
        (job.role, job.organization, job.location, job.start_date, job.end_date)
        for job in resume.work_experience
    ] == [
        ("Machine Learning Engineer", "Northwind Analytics", "Austin, TX", "June 2022", "Present"),
        ("Software Engineer", "Contoso Health", "Dallas, TX", "Aug 2019", "May 2022"),
        (
            "Research Assistant", "University of Texas at Dallas", "Richardson, TX",
            "Jan 2018", "May 2019",
        ),
    ]
    assert [len(job.achievements) for job in resume.work_experience] == [4, 3, 1]


def test_wrapped_bullets_are_one_statement(classic_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(classic_pdf))

    first = resume.work_experience[0].achievements[0]
    assert first.startswith("Built and deployed a PyTorch")
    assert first.endswith("three regional operations teams.")


def test_classic_resume_keeps_each_project_and_publication_separate(classic_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(classic_pdf))

    assert [(project.title, project.date) for project in resume.projects] == [
        ("Clinical Notes Assistant", "2024"),
        ("Sentinel: Multi-Agent Alert Triage", "2023"),
        ("Transit Delay Forecasting", "2021"),
    ]
    assert "LangChain" in resume.projects[0].description
    assert "LangChain" not in resume.projects[1].description
    assert [publication.title for publication in resume.publications] == [
        "Robust Text Classification under Distribution Shift",
        "Auditing Alert Triage with Cooperating Agents",
    ]
    assert resume.publications[0].authorship == "P. Raman and L. Ortiz"


def test_classic_resume_structures_remaining_sections(classic_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(classic_pdf))

    assert [(item.degree, item.institution) for item in resume.education] == [
        ("M.S. in Computer Science", "University of Texas at Dallas"),
        ("B.E. in Information Technology", "Anna University"),
    ]
    assert resume.certifications[0].name == "AWS Certified Machine Learning – Specialty"
    assert resume.leadership[0].role == "Vice President"
    skills = {skill.name: skill.category for skill in resume.skills}
    assert skills["Python"] == "Languages"
    assert "AWS (S3, EC2, SageMaker)" in skills


def test_unrecognized_section_is_kept_and_labelled(classic_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(classic_pdf))

    kept = [item for item in resume.additional_evidence if item.title == "COMMUNITY RADIO"]
    assert [item.source_section for item in kept] == ["additional"]
    assert "monthly program" in kept[0].text


def test_two_column_resume_is_not_interleaved(two_column_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(two_column_pdf))

    assert resume.name == "José García-López"
    assert [skill.name for skill in resume.skills] == [
        "Go", "Python", "PostgreSQL", "Redis", "Docker", "gRPC",
    ]
    assert [(job.role, job.organization) for job in resume.work_experience] == [
        ("Senior Backend Developer", "Fabrikam Pay"),
        ("Backend Developer", "Tailspin Travel"),
    ]
    assert [project.title for project in resume.projects] == ["Ledgerlite", "Trailmap"]
    assert resume.education[0].degree == "Bachelor of Science in Computer Engineering"
    assert resume.certifications[0].name == "Certified Kubernetes Administrator"


@pytest.mark.parametrize("fixture", ["classic_pdf", "two_column_pdf", "office_pdf"])
def test_no_extracted_text_is_dropped_by_the_parser(fixture, request):
    text = extract_pdf_text_from_bytes(request.getfixturevalue(fixture))
    resume = parse_resume_text(text)

    kept = " ".join(
        [resume.summary or ""]
        + [f"{skill.category or ''}: {skill.name}" for skill in resume.skills]
        + [f"{item.title or ''} {item.text}" for item in resume.additional_evidence]
    )
    headings = {
        word for line in text.splitlines() if line.startswith("## ") for word in words(line)
    }
    # Bullets and the numbers of a numbered list are markers, not content.
    missing = words(text) - words(kept) - headings - {"•", "1.", "2."}
    assert missing == set()


def test_scanned_pdf_is_explained(image_only_pdf):
    with pytest.raises(ValueError, match="scanned and require OCR"):
        extract_pdf_text_from_bytes(image_only_pdf)


def test_encrypted_pdf_is_explained(encrypted_pdf):
    with pytest.raises(ValueError, match="password protected"):
        extract_pdf_text_from_bytes(encrypted_pdf)


@pytest.mark.parametrize("cut", [200, 9_000, 15_000])
def test_truncated_pdf_never_returns_garbage(classic_pdf, cut):
    with pytest.raises(ValueError, match="Could not read PDF|No selectable text"):
        extract_pdf_text_from_bytes(classic_pdf[:cut])


def test_non_pdf_bytes_are_rejected():
    with pytest.raises(ValueError, match="PDF header"):
        extract_pdf_text_from_bytes(b"PK\x03\x04 this is a Word document")


def test_damaged_pdf_prints_nothing(capfd):
    """Anything on standard output would corrupt the stdio transport."""
    with pytest.raises(ValueError):
        extract_pdf_text_from_bytes(b"%PDF-1.7\n1 0 obj << /Type /Catalog >>\nxref\ntrailer")
    assert capfd.readouterr().out == ""


def test_single_size_resume_with_bullet_characters(latex_style_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(latex_style_pdf))

    assert resume.name == "Maya Chen"
    assert [(job.role, job.organization, job.location) for job in resume.work_experience] == [
        ("Data Engineer", "Litware", "Boston, MA"), ("Systems Analyst", "Proseware", "Troy, NY"),
    ]
    assert resume.work_experience[0].achievements == [
        "Built Kafka pipelines that load clinical trial records into Snowflake every fifteen "
        "minutes",
        "Reduced warehouse cost by 30%",
    ]
    assert [project.title for project in resume.projects] == ["Orchard Map", "Tide Clock"]
    assert len(resume.skills) == 6


def test_office_export_outside_software(office_pdf):
    resume = parse_resume_text(extract_pdf_text_from_bytes(office_pdf))

    assert resume.name == "Amara Okafor"
    assert resume.summary.startswith("Epidemiologist with nine years")
    assert [(job.role, job.organization) for job in resume.work_experience] == [
        ("Senior Epidemiologist", "Adatum Public Health, Leeds"),
        ("Epidemiologist", "Woodgrove Institute, York"),
    ]
    assert [(item.title, item.authorship) for item in resume.publications] == [
        ("Early signals in outbreak data", "Okafor A, Smith B"),
        ("Linking hospital records at scale", "Okafor A"),
    ]
    assert [(item.field_of_study, item.institution) for item in resume.education] == [
        ("Epidemiology", "University of York"), ("Mathematics", "University of Lagos"),
    ]
