"""Tests for checking skills that another tool reported as missing."""

import json
import logging
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from resume_intelligence.engines.resume_parser import parse_resume_text
from resume_intelligence.engines.skill_gaps import check_skill_gaps
from resume_intelligence.models.skill_gap import ProposedEvidence
from resume_intelligence.server import check_missing_skills

CASES = json.loads(
    (Path(__file__).parent.parent / "benchmarks" / "skill_gaps.json").read_text(encoding="utf-8")
)
LABELS = {
    "already_named": "supported", "shown_in_other_words": "supported",
    "partly_supported": "partial", "not_found": "not_found",
}
RANK = {"not_found": 0, "partial": 1, "supported": 2}
RESUME = """
Sam Example
sam@example.com

SUMMARY
Engineer interested in generative AI.

EXPERIENCE
Engineer, Contoso | Jan 2022 - Present
- Wrote a REST API in Flask for hotel bookings
- Answered pages one week in five and wrote follow-up reports after outages
- Built a triage tool in which AI agents sort support tickets
- Explainable AI is planned for the triage tool

Teaching Assistant, Example University | Aug 2020 - May 2021
- Led weekly discussions on data protection laws

SKILLS
Python, Docker
"""


def check(skill: str, resume: str = RESUME, **options):
    report = check_skill_gaps(parse_resume_text(resume), [skill], **options)
    return report.results[0], report


def judged(case):
    report = check_skill_gaps(parse_resume_text("\n".join(case["resume"])), list(case["skills"]))
    return {result.skill: result for result in report.results}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_support_is_never_overstated(case):
    for skill, result in judged(case).items():
        found = LABELS[result.status.value]
        assert RANK[found] <= RANK[case["skills"][skill]], f"{skill}: {result.explanation}"


def test_most_supported_skills_are_recognized():
    right = total = 0
    for case in CASES:
        results = judged(case)
        for skill, label in case["skills"].items():
            total += 1
            right += LABELS[results[skill].status.value] == label
    assert right / total >= 0.9


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_every_quote_is_verbatim(case):
    source = " ".join(" ".join(case["resume"]).split())
    for result in judged(case).values():
        for evidence in result.evidence:
            assert " ".join(evidence.quote.split()) in source


@pytest.mark.parametrize(("skill", "status"), [
    ("Agentic AI", "shown_in_other_words"),
    ("API development", "already_named"),
    # Every part of a combined skill is needed.
    ("REST APIs and Kubernetes", "partly_supported"),
    # Listed is not shown.
    ("Containers", "partly_supported"),
    # Interests and plans are not experience.
    ("Generative AI", "not_found"),
    ("Explainable AI", "not_found"),
    ("AI research", "not_found"),
    ("AI operationalization", "not_found"),
])
def test_status(skill, status):
    result, _ = check(skill)
    assert result.status.value == status, result.explanation


def test_teaching_is_not_presented_as_other_work():
    result, _ = check("Data privacy")
    assert result.status.value == "already_named"
    assert "comes from teaching" in result.explanation


def test_only_supported_and_unlisted_skills_are_safe_to_add():
    resume = parse_resume_text(RESUME + "- Flask\n")
    report = check_skill_gaps(resume, ["Agentic AI", "Flask", "Docker", "Kubernetes"])
    assert report.safe_to_add == ["Agentic AI"]
    assert report.ask_candidate == ["Docker"]
    assert report.leave_out == ["Kubernetes"]


def test_job_context_separates_interest_from_experience():
    job = "Requirements:\n- Interest in agentic AI\n- Experience with Kubernetes"
    result, _ = check("Agentic AI", job_description=job)
    assert result.job_context == "Interest in agentic AI"
    assert "only for interest" in result.explanation

    job += "\n- Experience building agentic AI products"
    result, _ = check("Agentic AI", job_description=job)
    assert "only for interest" not in result.explanation


def test_a_real_quote_still_needs_the_candidate():
    quote = "Answered pages one week in five"
    result, report = check(
        "On-call rotation", proposed_evidence=[
            ProposedEvidence(skill="on-call rotation", quote=quote)
        ],
    )
    assert result.status.value == "needs_confirmation"
    assert quote in result.evidence[0].quote
    assert report.ask_candidate == ["On-call rotation"]
    assert report.safe_to_add == []


@pytest.mark.parametrize(("skill", "quote", "reason"), [
    ("On-call rotation", "Led the on-call rotation for two years", "do not appear"),
    ("On-call rotation", "Answered pages", "too short"),
    ("On-call rotation", "Engineer interested in generative AI", "not from work done"),
    ("Django", "Wrote a REST API in Flask for hotel bookings", "does not mention Django"),
    ("PhD in Physics", "Wrote a REST API in Flask for hotel bookings", "cannot be settled"),
])
def test_unusable_quotes_are_rejected(skill, quote, reason):
    result, report = check(
        skill, proposed_evidence=[ProposedEvidence(skill=skill, quote=quote)]
    )
    assert result.status.value == "not_found"
    assert reason in report.rejected_quotes[0].reason


def test_a_quote_for_an_unlisted_skill_is_rejected():
    _, report = check("Kubernetes", proposed_evidence=[
        ProposedEvidence(skill="Docker", quote="Wrote a REST API in Flask"),
    ])
    assert "not in missing_skills" in report.rejected_quotes[0].reason


def test_limits_and_logs(caplog):
    with pytest.raises(ToolError, match="at most 50"):
        check_missing_skills.fn(RESUME, [f"skill {n}" for n in range(51)])
    with pytest.raises(ToolError, match="at most 200 characters"):
        check_missing_skills.fn(RESUME, ["x" * 201])
    with caplog.at_level(logging.INFO, logger="resume_intelligence"):
        check_missing_skills.fn(RESUME, ["Agentic AI"], "Requirements:\n- Agentic AI")
    assert "1 skills checked" in caplog.text
    assert "Contoso" not in caplog.text and "Agentic" not in caplog.text
