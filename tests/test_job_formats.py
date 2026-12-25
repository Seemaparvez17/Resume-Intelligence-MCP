"""Tests for job descriptions as people actually paste them."""

import pytest

from resume_intelligence.engines.requirement_extractor import (
    classify_heading,
    extract_requirements,
)
from resume_intelligence.models.job import RequirementType


def descriptions(items):
    return [item.description for item in items]


def test_unbulleted_requirements_stay_separate(platform_job):
    job = extract_requirements(platform_job, "Engineer")

    assert len(job.requirements) == 9
    assert "Experience with Kafka and Spark" in descriptions(job.requirements)
    assert len(job.responsibilities) == 3
    assert descriptions(job.responsibilities)[1].endswith("dependable production systems")


def test_unrelated_sections_are_excluded(platform_job):
    job = extract_requirements(platform_job, "Engineer")
    everything = " ".join(
        descriptions(job.requirements + job.preferred_qualifications + job.responsibilities)
    )

    for unrelated in ("espresso", "Medical", "PTO", "equal opportunity"):
        assert unrelated not in everything


def test_nested_bullets_keep_their_introduction(platform_job):
    job = extract_requirements(platform_job, "Engineer")
    preferred = descriptions(job.preferred_qualifications)

    assert "Experience with Rust" in preferred
    assert "Experience with Feature stores" in preferred
    assert "3+ years of experience with Kubernetes" in preferred


def test_single_paragraph_description(paragraph_job):
    job = extract_requirements(paragraph_job, "Engineer")

    assert descriptions(job.requirements) == [
        "3+ years of experience with Go.",
        "Experience with Postgres and Redis.",
        "Familiarity with GraphQL.",
    ]
    assert descriptions(job.preferred_qualifications) == ["Experience with Kubernetes is a plus."]
    assert len(job.responsibilities) == 2


def test_optional_item_under_requirements_is_preferred():
    job = extract_requirements("Requirements:\n- Python\n- Kubernetes is a plus", "Engineer")

    assert descriptions(job.requirements) == ["Python"]
    assert descriptions(job.preferred_qualifications) == ["Kubernetes is a plus"]


def test_description_without_headings_is_inferred_with_a_warning():
    job = extract_requirements(
        "We need someone with 4 years of experience in Salesforce. You will own our CRM. "
        "Strong Excel skills are a must. We are an equal opportunity employer.",
        "Administrator",
    )

    assert len(job.requirements) == 2
    assert descriptions(job.responsibilities) == ["You will own our CRM."]
    assert "inferred" in job.warnings[0]


def test_skipped_section_with_requirements_is_reported():
    job = extract_requirements(
        "Requirements:\n- Python\n\nOur Stack:\n- Experience with Elixir", "Engineer"
    )

    assert descriptions(job.requirements) == ["Python"]
    assert "our stack" in job.warnings[0]


@pytest.mark.parametrize(
    ("heading", "expected"),
    [
        ("What You’ll Do:", RequirementType.RESPONSIBILITY),
        ("**What you'll be doing**", RequirementType.RESPONSIBILITY),
        ("Minimum Qualifications (MQs)", RequirementType.REQUIRED),
        ("Must-haves", RequirementType.REQUIRED),
        ("Bonus points if you have:", RequirementType.PREFERRED),
        ("Nice to Haves", RequirementType.PREFERRED),
        ("Benefits", None),
        ("We are looking for people who enjoy hard problems.", None),
    ],
)
def test_heading_variants(heading, expected):
    assert classify_heading(heading) == expected
