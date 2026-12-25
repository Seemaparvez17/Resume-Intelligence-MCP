"""Tests for truthful improvement suggestions."""

import re

import pytest

from resume_intelligence.engines.evidence_matcher import is_keyword_list
from resume_intelligence.server import analyze_resume

RESUME = """Jane Doe

SKILLS
Python, Kafka

EXPERIENCE
Data Engineer, Northwind Traders | Jan 2020 - Present
- Responsible for nightly reports
- Built Python loaders that fill PostgreSQL tables
- Scheduled the loaders in Airflow

## BEEKEEPING
- Kept two hives on the office roof
"""


def improvements(*requirements: str, resume: str = RESUME) -> list[dict]:
    job = "Requirements:\n" + "\n".join(f"- {item}" for item in requirements)
    return analyze_resume.fn(resume, job, "Engineer")["improvements"]


def of_kind(items: list[dict], kind: str) -> list[dict]:
    return [item for item in items if item["kind"] == kind]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Kafka, Kubernetes, Docker, Terraform", True),
        ("Technologies: Kafka, Docker", True),
        ("Tools: Kafka", True),
        ("Kafka | Docker | Spark", True),
        ("Kafka", False),
        ("Kafka and Docker", False),
        ("Ran Kafka, Docker, and Spark for the sales team", False),
        ("Sales, marketing, support", False),
        ("Result: moved reporting to Kafka", False),
    ],
)
def test_keyword_lists_are_told_apart_from_statements(text, expected):
    assert is_keyword_list(text) is expected


def test_a_keyword_list_under_a_job_is_not_demonstrated_experience():
    stuffed = RESUME.replace("- Scheduled", "- Kubernetes, Terraform, Docker\n- Scheduled")
    report = analyze_resume.fn(stuffed, "Requirements:\n- Experience with Kubernetes", "Engineer")
    match = report["matches"][0]
    assert match["match_type"] == "partial"
    assert match["evidence_traces"][0]["strength"] == "claimed"


def test_a_listed_skill_should_be_shown_in_use():
    (item,) = of_kind(improvements("Experience with Kafka"), "show_in_use")
    assert item["subject"] == "Kafka"
    assert "If the candidate has used it" in item["suggestion"]


def test_related_work_should_use_the_terms_of_the_job():
    items = improvements("Experience with relational databases")
    (item,) = of_kind(items, "name_explicitly")
    assert item["subject"] == "relational databases"
    assert item["current_text"] == "Built Python loaders that fill PostgreSQL tables"
    assert "If that is an accurate description" in item["suggestion"]


def test_a_statement_about_another_skill_does_not_show_a_related_one():
    """SQL work must not be described as already naming relational databases."""
    resume = RESUME.replace("fill PostgreSQL tables", "run SQL queries")
    items = improvements("Strong SQL and experience with relational databases", resume=resume)
    assert [item["subject"] for item in of_kind(items, "add_to_skills")] == ["SQL"]
    assert "relational databases" in [
        item["subject"] for item in of_kind(items, "name_explicitly")
    ]


def test_a_demonstrated_skill_should_be_in_the_skills_section():
    items = improvements("Experience with Airflow", "Experience with Python")
    (item,) = of_kind(items, "add_to_skills")
    assert item["subject"] == "Airflow"
    assert item["source_title"] == "Data Engineer, Northwind Traders"


def test_the_most_relevant_statement_should_come_first():
    (item,) = of_kind(improvements("Experience with Python"), "move_up")
    assert item["current_text"] == "Built Python loaders that fill PostgreSQL tables"


def test_weak_openings_and_unclear_headings_are_reported():
    items = improvements("Experience with Python")
    (wording,) = of_kind(items, "strengthen_wording")
    assert wording["current_text"] == "Responsible for nightly reports"
    assert [item["subject"] for item in of_kind(items, "rename_section")] == ["BEEKEEPING"]


def test_missing_evidence_becomes_a_question():
    items = of_kind(
        improvements("Experience with Rust", "Clear written communication"), "confirm_gap"
    )
    assert "Ask the candidate" in items[0]["suggestion"]
    assert "conversation" in items[1]["suggestion"]


def test_short_experience_does_not_invite_changed_dates():
    items = improvements("15+ years of experience with Python")
    (item,) = of_kind(items, "confirm_gap")
    assert "Dates and degrees must stay exactly as they are" in item["suggestion"]


def test_suggestions_never_supply_figures_or_text_that_is_not_on_the_resume():
    items = improvements(
        "Experience with Kafka", "Experience with Rust", "Experience with Airflow",
        "Experience with relational databases",
    )
    assert items
    for item in items:
        assert not re.search(r"\d", item["suggestion"])
        assert item["current_text"] is None or item["current_text"] in RESUME
