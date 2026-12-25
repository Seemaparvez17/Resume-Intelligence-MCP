"""FastMCP server for evidence-aware resume intelligence."""

import base64
import binascii
import os

from fastmcp import FastMCP

from resume_intelligence.engines.audit_engine import generate_audit_report
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.engines.resume_parser import (\n    extract_pdf_text_from_bytes,\n    parse_resume_text,\n)
from resume_intelligence.models.resume import ResumeProfile


def _extract_job_requirements(
    job_description: str,
    job_title: str,
    company: str | None,
):
    """Extract requirements or fail clearly instead of returning an empty audit."""
    job = extract_requirements(
        description=job_description,
        title=job_title,
        company=company,
    )
    requirements = (
        job.requirements
        + job.preferred_qualifications
        + job.responsibilities
    )
    if not requirements:
        raise ValueError(
            "No job requirements or responsibilities could be extracted from "
            "the supplied description. Check that the full job description was "
            "provided, or add recognizable sections such as Requirements, "
            "Preferred Qualifications, or Responsibilities."
        )
    return requirements

mcp = FastMCP(
    name="Resume Intelligence MCP",
    instructions=(
        "An evidence-aware resume analysis server. "
        "It evaluates job requirements against resume evidence, "
        "compares original and tailored resumes, and produces "
        "explainable audit reports. Never invent candidate qualifications."
    ),
)


@mcp.tool
def analyze_resume(
    resume_text: str,
    job_description: str,
    job_title: str,
    company: str | None = None,
) -> dict:
    """Analyze a resume against a job description.

    Extracts resume evidence and job requirements, then generates
    an explainable audit report.
    """
    resume = parse_resume_text(resume_text)

    requirements = _extract_job_requirements(
        job_description=job_description,
        job_title=job_title,
        company=company,
    )

    report = generate_audit_report(
        resume=resume,
        job_title=job_title,
        requirements=requirements,
    )

    return report.model_dump(mode="json")


@mcp.tool
def analyze_resume_pdf(
    resume_pdf_base64: str,
    job_description: str,
    job_title: str,
    company: str | None = None,
) -> dict:
    """Analyze a selectable-text PDF resume uploaded as base64-encoded bytes.

    The decoded PDF is limited to 10 MB. Scanned PDFs requiring OCR are not
    supported. The client should send the PDF bytes as standard base64.
    """
    if len(resume_pdf_base64) > 14_000_000:
        raise ValueError("PDF upload exceeds the 10 MB limit.")

    try:
        pdf_bytes = base64.b64decode(resume_pdf_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("resume_pdf_base64 must contain valid standard base64.") from exc

    if len(pdf_bytes) > 10 * 1024 * 1024:
        raise ValueError("PDF upload exceeds the 10 MB limit.")

    resume = parse_resume_text(extract_pdf_text_from_bytes(pdf_bytes))
    requirements = _extract_job_requirements(
        job_description=job_description,
        job_title=job_title,
        company=company,
    )
    report = generate_audit_report(
        resume=resume,
        job_title=job_title,
        requirements=requirements,
    )
    return report.model_dump(mode="json")


@mcp.tool
def compare_resume_versions(
    original_resume_text: str,
    tailored_resume_text: str,
    job_description: str,
    job_title: str,
    company: str | None = None,
) -> dict:
    """Compare original and tailored resumes against the same job.

    Identifies evidence found in both versions, newly surfaced evidence,
    omitted evidence, and requirements without supporting resume evidence.
    """
    original = parse_resume_text(original_resume_text)
    tailored = parse_resume_text(tailored_resume_text)

    requirements = _extract_job_requirements(
        job_description=job_description,
        job_title=job_title,
        company=company,
    )

    report = generate_audit_report(
        resume=original,
        job_title=job_title,
        requirements=requirements,
        tailored_resume=tailored,
    )

    return report.model_dump(mode="json")


@mcp.tool
def analyze_structured_resume(
    resume_data: dict,
    job_description: str,
    job_title: str,
    company: str | None = None,
) -> dict:
    """Analyze an already structured resume without parsing resume text."""
    resume = ResumeProfile.model_validate(resume_data)

    requirements = _extract_job_requirements(
        job_description=job_description,
        job_title=job_title,
        company=company,
    )

    report = generate_audit_report(
        resume=resume,
        job_title=job_title,
        requirements=requirements,
    )

    return report.model_dump(mode="json")


def run() -> None:
    """Launch the Resume Intelligence MCP server over HTTP."""
    port = int(os.environ.get("PORT", "8000"))

    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=port,
    )


if __name__ == "__main__":
    run()
