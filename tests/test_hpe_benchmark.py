
"""Benchmark resume matching against the HPE AI Enablement Intern role."""

from pathlib import Path

from resume_intelligence.engines.audit_engine import generate_audit_report
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.engines.resume_comparator import compare_resumes
from resume_intelligence.engines.resume_parser import parse_resume_pdf


FIXTURE_PATH = (
    Path(__file__).parent / "fixtures" / "hpe_ai_enablement_job.txt"
)


def test_hpe_job_fixture_contains_expected_requirements():
    description = FIXTURE_PATH.read_text(encoding="utf-8")

    job = extract_requirements(
        description=description,
        title="AI Enablement Intern",
        company="HPE Labs",
    )

    assert job.title == "AI Enablement Intern"
    assert job.company == "HPE Labs"
    assert len(job.requirements) >= 10
    assert len(job.responsibilities) >= 5


def test_hpe_resume_benchmark_with_real_resume_files():
    """Run only when benchmark PDFs are supplied locally."""
    original_path = Path("tests/fixtures/original_resume.pdf")
    tailored_path = Path("tests/fixtures/tailored_resume.pdf")

    if not original_path.exists() or not tailored_path.exists():
        return

    original = parse_resume_pdf(original_path)
    tailored = parse_resume_pdf(tailored_path)

    description = FIXTURE_PATH.read_text(encoding="utf-8")

    job = extract_requirements(
        description=description,
        title="AI Enablement Intern",
        company="HPE Labs",
    )

    requirements = (
        job.requirements
        + job.preferred_qualifications
        + job.responsibilities
    )

    report = generate_audit_report(
        resume=original,
        job_title=job.title,
        requirements=requirements,
        tailored_resume=tailored,
    )

    assert report.job_title == "AI Enablement Intern"
    assert report.comparisons
    assert report.matches


def test_hpe_comparison_identifies_tailored_resume_evidence():
    """Verify that known HPE-relevant content is surfaced in the tailored resume."""
    original_text = """
Jane Doe

Skills:
Python, Machine Learning

Projects:
Security Research
Worked on cybersecurity research.
"""

    tailored_text = """
Jane Doe

Skills:
Python, Machine Learning, PyTorch

Projects:
SAPPHION Multi-Agent Security Platform
Built triage, watchdog, and peer AI agents.
Implemented signed-token controls and policy verification.
Evaluated the system using a pre-registered CIC-IDS2017 protocol.
"""

    original_path = FIXTURE_PATH
    description = original_path.read_text(encoding="utf-8")

    job = extract_requirements(
        description=description,
        title="AI Enablement Intern",
        company="HPE Labs",
    )

    comparisons = compare_resumes(
        original=__import__(
            "resume_intelligence.engines.resume_parser",
            fromlist=["parse_resume_text"],
        ).parse_resume_text(original_text),
        tailored=__import__(
            "resume_intelligence.engines.resume_parser",
            fromlist=["parse_resume_text"],
        ).parse_resume_text(tailored_text),
        requirements=job.requirements + job.responsibilities,
    )

    assert comparisons
    assert any(
        comparison.newly_surfaced_evidence
        for comparison in comparisons
    )
