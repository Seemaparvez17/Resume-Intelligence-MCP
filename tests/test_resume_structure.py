"""Tests for the structure recovered from pasted resume text."""

import pytest

from resume_intelligence.engines.resume_parser import (
    extract_candidate_name,
    normalize_heading,
    parse_resume_text,
)


@pytest.mark.parametrize(
    ("heading", "section"),
    [
        ("Relevant Industry Experience", "work_experience"),
        ("Where I've Worked", "work_experience"),
        ("Technical Toolkit", "skills"),
        ("## Key Projects", "projects"),
        ("**Volunteer Activities**", "leadership"),
        ("E D U C A T I O N", "education"),
        ("Software Engineer", None),
        ("Built data tools for research", None),
    ],
)
def test_heading_variants(heading, section):
    assert normalize_heading(heading) == section


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("José García\njose@example.com", "José García"),
        ("Jane Doe, PhD\nSKILLS\nPython", "Jane Doe"),
        ("Jane Doe | jane@example.com | Boston, MA", "Jane Doe"),
        ("Machine Learning Engineer\nBoston, MA\nSkills\nPython", None),
        ("Skills\nPython\nExperience\nAcme Rockets", None),
    ],
)
def test_candidate_name_variants(text, name):
    assert extract_candidate_name(text) == name


def test_multiple_projects_without_blank_lines():
    resume = parse_resume_text("""
PROJECTS
Bike Share Explorer | Python, pandas | 2020
Analyzed two million trips and published an interactive map.
AEGIS
Technologies: Go, Redis
Wrote a rate limiter.
""")

    first, second = resume.projects
    assert (first.title, first.technologies, first.date) == (
        "Bike Share Explorer", ["Python", "pandas"], "2020",
    )
    assert second.title == "AEGIS"
    assert second.technologies == ["Go", "Redis"]


def test_employer_listed_once_above_two_roles():
    resume = parse_resume_text("""
EXPERIENCE
Contoso Ltd, Seattle, WA
Senior Data Analyst                    Jan 2021 - Present
- Built dashboards for
  finance leaders
Data Analyst                           Jan 2019 - Dec 2020
- Wrote SQL queries

Freelance Developer, 2015 - 2016
- Created websites
""")

    assert [(job.role, job.organization) for job in resume.work_experience] == [
        ("Senior Data Analyst", "Contoso Ltd"),
        ("Data Analyst", "Contoso Ltd"),
        # No employer is stated, so none may be assumed.
        ("Freelance Developer", ""),
    ]
    assert resume.work_experience[0].achievements == ["Built dashboards for finance leaders"]


def test_skills_written_as_a_paragraph():
    resume = parse_resume_text("""
SKILLS
Proficient in Python and SQL, with working knowledge of R and Power BI for reporting.
""")

    assert [skill.name for skill in resume.skills] == ["Python", "SQL", "R", "Power BI"]
    assert all("Proficient in" in skill.evidence[0] for skill in resume.skills)


def test_skill_that_looks_like_a_heading_stays_a_skill():
    resume = parse_resume_text("SKILLS\nPython\nLeadership\nEDUCATION\nB.S. in Biology, 2018")

    assert [skill.name for skill in resume.skills] == ["Python", "Leadership"]
    assert resume.leadership == []


def test_publication_formats():
    resume = parse_resume_text("""
PUBLICATIONS
Doe, J., & Public, J. (2022). Churn in small clinics. Journal of Example Studies.
Defect Detection in 3D Printing, ICSC 2026
Mapping Bike Demand
arXiv preprint, 2021
""")

    assert [(item.title, item.venue) for item in resume.publications] == [
        ("Churn in small clinics", "Journal of Example Studies"),
        ("Defect Detection in 3D Printing", "ICSC 2026"),
        ("Mapping Bike Demand", "arXiv preprint, 2021"),
    ]


def test_resume_without_any_headings_keeps_its_text():
    resume = parse_resume_text("Sam Lee\nI build web applications with React for retailers.")

    assert any("React" in item.text for item in resume.additional_evidence)
