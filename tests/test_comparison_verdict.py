"""Tests for judging whether a tailored resume gives stronger evidence."""

import pytest

from resume_intelligence.server import compare_resume_versions

ORIGINAL = """Jane Doe

SKILLS
Python, Kafka

EXPERIENCE
Data Engineer, Northwind Traders | Jan 2020 - Present
- Built Python loaders that fill PostgreSQL tables
- Packaged the loaders in Docker

EDUCATION
Bachelor of Science in Statistics, Lakeside State University | 2019
"""
JOB = """Requirements:
- Experience with relational databases
- Experience with Kafka
- Experience with Kubernetes
- Experience with Docker
"""
POSTGRES = "Built Python loaders that fill PostgreSQL tables"
DOCKER = "- Packaged the loaders in Docker\n"


def compare(tailored: str) -> tuple[dict, dict[str, dict]]:
    report = compare_resume_versions.fn(ORIGINAL, tailored, JOB, "Engineer")
    changes = {
        item["requirement"].removeprefix("Experience with "): item
        for item in report["comparisons"]
    }
    return report["comparison_summary"], changes


def test_identical_resumes_have_no_change():
    summary, changes = compare(ORIGINAL)
    assert summary["verdict"] == "no_material_change"
    assert summary["claims_to_confirm"] == []
    assert {item["change"] for item in changes.values()} == {"unchanged"}


def test_clearer_wording_of_existing_work_is_stronger():
    reworded = POSTGRES + ", a relational database"
    summary, changes = compare(ORIGINAL.replace(POSTGRES, reworded))
    assert summary["verdict"] == "stronger"
    assert summary["claims_to_confirm"] == []
    databases = changes["relational databases"]
    assert databases["change"] == "improved"
    assert databases["reworded_evidence"] == [{"original": POSTGRES, "revised": reworded}]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Python, Kafka", "Python, Kafka, Kubernetes"),
        (DOCKER, DOCKER + "- Kubernetes, Terraform, Helm\n"),
        (DOCKER, DOCKER + "- Technologies: Kubernetes, Helm\n"),
        ("SKILLS\n", "SUMMARY\nKubernetes engineer and Kubernetes expert\n\nSKILLS\n"),
    ],
    ids=["skills", "job", "label", "summary"],
)
def test_added_keywords_are_not_an_improvement(old, new):
    summary, changes = compare(ORIGINAL.replace(old, new))
    assert summary["verdict"] == "no_material_change"
    assert changes["Kubernetes"]["change"] == "listed_only"
    assert any("Kubernetes" in claim["details"] for claim in summary["claims_to_confirm"])


@pytest.mark.parametrize("skill", ["Kubernetes", "Kafka"])
def test_a_new_claim_needs_confirming_even_when_the_skill_was_listed(skill):
    summary, changes = compare(
        ORIGINAL.replace(DOCKER, DOCKER + f"- Operated {skill} clusters for the sales team\n")
    )
    assert summary["verdict"] == "unconfirmed"
    assert changes[skill]["change"] == "unconfirmed"
    assert skill in changes[skill]["change_explanation"]
    assert skill in summary["claims_to_confirm"][0]["details"]


def test_removed_evidence_is_a_regression():
    summary, changes = compare(ORIGINAL.replace(DOCKER, ""))
    assert summary["verdict"] == "weaker"
    assert changes["Docker"]["change"] == "regressed"


def test_gains_and_losses_are_mixed():
    summary, _ = compare(
        ORIGINAL.replace(DOCKER, "").replace(POSTGRES, POSTGRES + ", a relational database")
    )
    assert summary["verdict"] == "mixed"


@pytest.mark.parametrize(
    ("old", "new", "detail"),
    [
        ("in Docker", "in Docker, saving 30%", "30%"),
        ("Data Engineer,", "Lead Data Engineer,", "position or title"),
        ("Jan 2020 -", "Jan 2017 -", "dates"),
        ("Bachelor of Science in", "Master of Science in", "degree"),
    ],
)
def test_new_figures_titles_dates_and_degrees_are_flagged(old, new, detail):
    summary, _ = compare(ORIGINAL.replace(old, new))
    details = [detail for claim in summary["claims_to_confirm"] for detail in claim["details"]]
    assert detail in details
