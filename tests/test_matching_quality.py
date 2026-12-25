"""Tests that matching neither overstates nor hides what a resume shows."""

from datetime import date

import pytest

from resume_intelligence.engines.evidence_matcher import match_requirement
from resume_intelligence.engines.requirement_extractor import extract_keywords
from resume_intelligence.engines.resume_parser import (
    extract_pdf_text_from_bytes,
    parse_resume_text,
)
from resume_intelligence.models.job import JobRequirement, RequirementType
from resume_intelligence.models.resume import ResumeProfile

TODAY = date(2026, 12, 25)


def match(text: str, resume: ResumeProfile):
    requirement = JobRequirement(
        id="REQ-1", description=text, requirement_type=RequirementType.REQUIRED,
        keywords=extract_keywords(text),
    )
    return match_requirement(requirement, resume, TODAY)


@pytest.fixture
def resume(classic_pdf) -> ResumeProfile:
    return parse_resume_text(extract_pdf_text_from_bytes(classic_pdf))


@pytest.mark.parametrize(
    ("requirement", "expected"),
    [
        # Other names for the same skill are the skill itself.
        ("Experience with K8s", "direct"),
        ("Experience with Postgres", "direct"),
        # Alternatives need one member; combinations need all of them.
        ("Java or Kotlin experience", "direct"),
        ("Experience with Java and Kotlin", "partial"),
        ("Experience with a public cloud such as AWS, GCP, or Azure", "direct"),
        # Related evidence is never presented as the skill.
        ("Experience with relational databases", "semantic"),
        ("Experience with agentic AI", "semantic"),
        # Listed skills are not demonstrated skills.
        ("Experience with TypeScript", "partial"),
        # A named skill does not cover the rest of a detailed requirement.
        ("Experience designing petabyte-scale streaming architectures in Python", "partial"),
        ("Experience with Veeva Vault and Python", "partial"),
        # "Interested in learning Rust" is not experience.
        ("Experience with Rust", "no_evidence"),
        # Short names must not match inside other words or symbols.
        ("Experience with C", "no_evidence"),
        ("Experience with R", "no_evidence"),
        ("Experience with Go", "no_evidence"),
        # Certifications have to be listed.
        ("AWS certification", "direct"),
        ("Kubernetes certification", "partial"),
        # Degrees consider level, field, and enrollment.
        ("Bachelor's degree in Computer Science or a related field", "direct"),
        ("PhD in Computer Science", "partial"),
        ("Master's degree in Nursing", "partial"),
        ("Currently pursuing a Master's degree in Computer Science", "partial"),
        # Years are calculated from dated positions that show the skill.
        ("3+ years of experience with Kubernetes", "direct"),
        ("10+ years of Python experience", "partial"),
        ("5+ years as a nurse", "no_evidence"),
        ("3+ years of relevant experience", "semantic"),
    ],
)
def test_match_type(resume, requirement, expected):
    result = match(requirement, resume)
    assert result.match_type.value == expected, result.explanation


def test_every_match_is_traceable_to_resume_text(resume, classic_pdf):
    source = " ".join(extract_pdf_text_from_bytes(classic_pdf).replace("\t", " ").split())

    for text in ("Python and Docker", "relational databases", "3+ years of Kubernetes",
                 "Bachelor's degree", "Experience with TypeScript"):
        result = match(text, resume)
        assert result.evidence_traces
        for trace in result.evidence_traces:
            for part in trace.text.split(" | "):
                assert " ".join(part.split()) in source


def test_evidence_names_the_position_it_came_from(resume):
    result = match("Experience with Docker", resume)

    assert result.evidence_traces[0].source_title == (
        "Machine Learning Engineer, Northwind Analytics"
    )
    assert result.evidence_traces[0].strength.value == "demonstrated"
    assert "Northwind Analytics" in result.explanation


def test_partial_match_names_what_is_missing(resume):
    result = match("Experience with Kafka and Spark", resume)

    assert result.matched_terms == ["Spark"]
    assert result.missing_terms == ["Kafka"]


def test_statements_are_not_repeated_as_separate_evidence(resume):
    evidence = match("Experience with Python", resume).evidence

    assert len(evidence) == len(set(evidence))
    for text in evidence:
        assert not any(text != other and text in other and len(text) > 20 for other in evidence)


def test_missing_evidence_is_not_presented_as_proof(resume):
    result = match("Experience with GraphQL", resume)

    assert result.confidence == 0.0
    assert "does not prove" in result.explanation


def test_logistics_and_soft_skills_are_explained(resume):
    assert "confirm it with the candidate" in match(
        "Must be authorized to work in the United States", resume
    ).explanation
    assert "assess it in conversation" in match(
        "Excellent communication skills", resume
    ).explanation


def test_confidence_reflects_strength_of_evidence(resume):
    direct = match("Experience with Docker", resume).confidence
    semantic = match("Experience with relational databases", resume).confidence
    partial = match("Experience with TypeScript", resume).confidence

    assert 0 < partial < semantic < direct < 0.9


def test_overlapping_positions_are_counted_once():
    resume = parse_resume_text("""
EXPERIENCE
Python Developer, Acme                Jan 2020 - Dec 2021
- Wrote Python services
Python Consultant, Beta               Jan 2020 - Dec 2021
- Wrote Python scripts
""")

    assert match("2+ years of Python", resume).match_type.value == "direct"
    assert match("3+ years of Python", resume).match_type.value == "partial"


def test_degree_in_progress_is_not_a_completed_degree():
    resume = parse_resume_text(
        "EDUCATION\nPhD in Computer Science (expected May 2030)\nExample State University"
    )

    assert match("PhD in Computer Science", resume).match_type.value == "partial"
    assert match("Pursuing a PhD in Computer Science", resume).match_type.value == "direct"


def test_related_skills_are_found_in_every_spelling():
    resume = parse_resume_text("""
PROJECTS
Booking Service
- Built a REST API for hotel bookings
- Drew threat models before each release
- Explainable AI is planned for the next version
""")

    # "REST API" has to count wherever the vocabulary says "rest apis".
    assert match("Experience with software engineering", resume).match_type.value == "semantic"
    assert match("Experience with threat modeling", resume).match_type.value == "direct"
    # A plan is not experience.
    assert match("Experience with explainable AI", resume).match_type.value == "no_evidence"
