"""FastMCP server for evidence-aware resume intelligence."""

import argparse
import base64
import binascii
import logging
import os
import sys
import time
from pathlib import Path
from typing import Annotated, Any

import uvicorn
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, ValidationError, WithJsonSchema
from starlette.applications import Starlette

from resume_intelligence.engines.audit_engine import generate_audit_report, profile_warnings
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.engines.resume_parser import (
    extract_pdf_text_from_bytes,
    parse_resume_text,
)
from resume_intelligence.engines.skill_gaps import check_skill_gaps
from resume_intelligence.models.evidence import AuditReport
from resume_intelligence.models.job import JobPosting, JobRequirement
from resume_intelligence.models.resume import ResumeProfile
from resume_intelligence.models.skill_gap import ProposedEvidence, SkillGapReport

logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 10 * 1024 * 1024
# Larger than any valid upload, so that a PDF over the limit gets an explanation from the
# tool. The MCP library otherwise refuses requests over 4 MB before a tool sees them.
MAX_REQUEST_BYTES = 32 * 1024 * 1024
MAX_RESUME_CHARS = 200_000
MAX_JOB_CHARS = 100_000
MAX_SKILLS = 50
MAX_SKILL_CHARS = 200
MAX_QUOTE_CHARS = 2_000


class InvalidInputError(ToolError, ValueError):
    """A problem with the supplied input, explained in terms the caller can act on."""


def _inline_schema(model: type) -> dict[str, Any]:
    """Return a JSON schema without references, which many MCP clients cannot follow."""
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                target = definitions[node["$ref"].rsplit("/", 1)[-1]]
                siblings = {key: value for key, value in node.items() if key != "$ref"}
                return resolve({**target, **siblings})
            return {key: resolve(value) for key, value in node.items()}
        if isinstance(node, list):
            return [resolve(value) for value in node]
        return node

    return resolve(schema)


REPORT_SCHEMA = _inline_schema(AuditReport)

ResumeText = Annotated[
    str, Field(description="Full plain text of the resume, keeping its line breaks.")
]
JobDescription = Annotated[
    str, Field(description="Full text of the job posting, keeping its line breaks and headings.")
]
JobTitle = Annotated[str, Field(description="Title of the job being applied for.")]
Company = Annotated[str | None, Field(description="Name of the hiring company, if known.")]


def _check_text(value: str, label: str, limit: int) -> str:
    if not value.strip():
        raise InvalidInputError(f"The {label} is empty. Provide its full text.")
    if len(value) > limit:
        raise InvalidInputError(
            f"The {label} has {len(value):,} characters; the limit is {limit:,}."
        )
    return value


def _extract_job(
    job_description: str,
    job_title: str,
    company: str | None,
) -> tuple[JobPosting, list[JobRequirement]]:
    """Extract requirements or fail clearly instead of returning an empty audit."""
    _check_text(job_description, "job description", MAX_JOB_CHARS)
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
        raise InvalidInputError(
            "No job requirements or responsibilities could be extracted from "
            "the supplied description. Check that the full job description was "
            "provided, or add recognizable sections such as Requirements, "
            "Preferred Qualifications, or Responsibilities."
        )
    return job, requirements


def _parse_text(resume_text: str, label: str = "resume text") -> ResumeProfile:
    return parse_resume_text(_check_text(resume_text, label, MAX_RESUME_CHARS))


def decode_pdf(encoded: str) -> bytes:
    """Decode an upload, accepting the forms that clients commonly send."""
    if not encoded.strip():
        raise InvalidInputError("The uploaded PDF is empty.")
    # Leave room for line breaks and a data URL prefix around the encoded bytes.
    if len(encoded) > MAX_PDF_BYTES * 1.4:
        raise InvalidInputError("PDF upload exceeds the 10 MB limit.")
    if encoded.lstrip().startswith("data:"):
        encoded = encoded.partition(",")[2]
    try:
        # Command line tools wrap base64 at 76 columns.
        pdf_bytes = base64.b64decode("".join(encoded.split()), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidInputError(
            "resume_pdf_base64 must contain valid standard base64."
        ) from exc
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise InvalidInputError("PDF upload exceeds the 10 MB limit.")
    return pdf_bytes


def _parse_pdf(pdf_bytes: bytes) -> ResumeProfile:
    try:
        text = extract_pdf_text_from_bytes(pdf_bytes)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc
    return _parse_text(text)


def _report(
    tool: str,
    resume: ResumeProfile,
    job_description: str,
    job_title: str,
    company: str | None,
    tailored_resume: ResumeProfile | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    if not job_title.strip():
        raise InvalidInputError("The job title is empty.")
    job, requirements = _extract_job(job_description, job_title, company)
    report = generate_audit_report(
        resume=resume,
        job_title=job_title,
        requirements=requirements,
        tailored_resume=tailored_resume,
        company=company,
        warnings=[*(warnings or []), *job.warnings],
    )
    # Never log resume or job text: it contains personal information.
    logger.info(
        "%s: %d requirements analyzed in %.0f ms",
        tool, len(requirements), (time.perf_counter() - started) * 1000,
    )
    return report.model_dump(mode="json")


mcp = FastMCP(
    name="Resume Intelligence MCP",
    instructions=(
        "An evidence-aware resume analysis server. "
        "It evaluates job requirements against resume evidence, "
        "compares original and tailored resumes, and produces "
        "explainable audit reports. Never invent candidate qualifications. "
        "Requirements reported without evidence are not proven gaps: ask the candidate. "
        "Quote evidence_traces when explaining a match, and pass on any warnings. "
        "When another service lists skills missing from a resume, use check_missing_skills "
        "before believing the list or adding the skills. After rewording a resume, use "
        "compare_resume_versions to check that no new claims were introduced."
    ),
    # Unexpected errors must not reveal file paths or resume content.
    mask_error_details=True,
)
_READ_ONLY = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}


@mcp.tool(output_schema=REPORT_SCHEMA, annotations=_READ_ONLY)
def analyze_resume(
    resume_text: ResumeText,
    job_description: JobDescription,
    job_title: JobTitle,
    company: Company = None,
) -> dict:
    """Analyze a resume against a job description.

    Extracts resume evidence and job requirements, then generates
    an explainable audit report.
    """
    return _report(
        "analyze_resume", _parse_text(resume_text), job_description, job_title, company
    )


@mcp.tool(output_schema=REPORT_SCHEMA, annotations=_READ_ONLY)
def analyze_resume_pdf(
    resume_pdf_base64: Annotated[
        str, Field(description="The PDF file's bytes encoded as standard base64.")
    ],
    job_description: JobDescription,
    job_title: JobTitle,
    company: Company = None,
) -> dict:
    """Analyze a selectable-text PDF resume uploaded as base64-encoded bytes.

    The decoded PDF is limited to 10 MB. Scanned PDFs requiring OCR are not
    supported. The client should send the PDF bytes as standard base64.
    """
    resume = _parse_pdf(decode_pdf(resume_pdf_base64))
    return _report("analyze_resume_pdf", resume, job_description, job_title, company)


@mcp.tool(output_schema=REPORT_SCHEMA, annotations=_READ_ONLY)
def compare_resume_versions(
    original_resume_text: ResumeText,
    tailored_resume_text: ResumeText,
    job_description: JobDescription,
    job_title: JobTitle,
    company: Company = None,
) -> dict:
    """Compare original and tailored resumes against the same job.

    Identifies evidence found in both versions, newly surfaced evidence,
    omitted evidence, and requirements without supporting resume evidence.
    """
    original = _parse_text(original_resume_text, "original resume text")
    tailored = _parse_text(tailored_resume_text, "tailored resume text")
    return _report(
        "compare_resume_versions", original, job_description, job_title, company, tailored
    )


def _unknown_fields(data: Any, model: type, path: str = "") -> list[str]:
    """List supplied fields the model would otherwise drop without notice."""
    unknown = []
    for key, value in data.items():
        field = model.model_fields.get(key)
        if field is None:
            unknown.append(f"{path}{key}")
        elif isinstance(value, list):
            item_model = next(
                (arg for arg in getattr(field.annotation, "__args__", ())
                 if hasattr(arg, "model_fields")), None,
            )
            if item_model:
                for item in value:
                    if isinstance(item, dict):
                        unknown.extend(_unknown_fields(item, item_model, f"{path}{key}."))
    return list(dict.fromkeys(unknown))


@mcp.tool(output_schema=REPORT_SCHEMA, annotations=_READ_ONLY)
def analyze_structured_resume(
    resume_data: Annotated[dict[str, Any], WithJsonSchema(_inline_schema(ResumeProfile))],
    job_description: JobDescription,
    job_title: JobTitle,
    company: Company = None,
) -> dict:
    """Analyze an already structured resume without parsing resume text."""
    try:
        resume = ResumeProfile.model_validate(resume_data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors()[:10]
        )
        raise InvalidInputError(f"resume_data is not valid. {problems}") from exc
    _extract_job(job_description, job_title, company)
    if resume == ResumeProfile(name=resume.name):
        raise InvalidInputError(
            "resume_data contains no resume content. Recognized fields: "
            f"{', '.join(ResumeProfile.model_fields)}."
        )
    unknown = _unknown_fields(resume_data, ResumeProfile)
    warnings = (
        [f"These resume_data fields are not recognized and were ignored: {', '.join(unknown)}."]
        if unknown else []
    )
    return _report(
        "analyze_structured_resume", resume, job_description, job_title, company,
        warnings=warnings,
    )


@mcp.tool(output_schema=_inline_schema(SkillGapReport), annotations=_READ_ONLY)
def check_missing_skills(
    resume_text: ResumeText,
    missing_skills: Annotated[
        list[str],
        Field(description=(
            "Skills or keywords another tool says are not on the resume, one per item, "
            f"written as that tool writes them. At most {MAX_SKILLS}."
        )),
    ],
    job_description: Annotated[
        str | None,
        Field(description="Full text of the job posting, to show what it says about each skill."),
    ] = None,
    proposed_evidence: Annotated[
        list[ProposedEvidence] | None,
        # Clients that cannot follow references need the item schema in place.
        WithJsonSchema({
            "description": (
                "Optional second step: exact resume quotes you believe show a skill that came "
                "back as not_found or partly_supported."
            ),
            "anyOf": [
                {"type": "array", "items": _inline_schema(ProposedEvidence)}, {"type": "null"},
            ],
        }),
    ] = None,
) -> dict:
    """Check skills a job site or keyword scanner says are missing from a resume.

    Says which ones the resume really supports, with quotes, which need the candidate's
    answer, and which have no evidence. Work described in other words counts, but listing
    a skill does not prove it.

    If skills come back as not_found or partly_supported, read the resume yourself. Where a
    statement does show the skill, call again with that statement in proposed_evidence. The
    quote is checked against the resume and returned as needs_confirmation, never as proof.
    Only safe_to_add skills may be added without asking the candidate.
    """
    started = time.perf_counter()
    skills = [skill for skill in missing_skills if skill.strip()]
    if not skills:
        raise InvalidInputError("missing_skills is empty. List at least one skill.")
    if len(skills) > MAX_SKILLS or len(proposed_evidence or []) > MAX_SKILLS:
        raise InvalidInputError(f"Send at most {MAX_SKILLS} skills and {MAX_SKILLS} quotes.")
    if any(len(skill) > MAX_SKILL_CHARS for skill in skills):
        raise InvalidInputError(
            f"Each skill can have at most {MAX_SKILL_CHARS} characters. Send one per item."
        )
    if any(len(item.quote) > MAX_QUOTE_CHARS for item in proposed_evidence or []):
        raise InvalidInputError(f"Each quote can have at most {MAX_QUOTE_CHARS:,} characters.")
    if job_description is not None and job_description.strip():
        _check_text(job_description, "job description", MAX_JOB_CHARS)
    else:
        job_description = None
    resume = _parse_text(resume_text)
    report = check_skill_gaps(resume, skills, job_description, proposed_evidence)
    report.warnings = profile_warnings(resume)
    # Never log resume or job text: it contains personal information.
    logger.info(
        "check_missing_skills: %d skills checked in %.0f ms",
        len(report.results), (time.perf_counter() - started) * 1000,
    )
    return report.model_dump(mode="json")


def analyze_resume_file(
    file_path: Annotated[
        str, Field(description="Absolute path of a PDF resume on the computer running this server.")
    ],
    job_description: JobDescription,
    job_title: JobTitle,
    company: Company = None,
) -> dict:
    """Analyze a selectable-text PDF resume stored on this computer.

    Prefer this over analyze_resume_pdf when the file is on the same computer,
    because the PDF does not have to pass through the conversation.
    """
    path = Path(file_path).expanduser()
    if path.suffix.lower() != ".pdf":
        raise InvalidInputError("Only PDF files are supported.")
    try:
        if not path.is_file():
            raise InvalidInputError(f"No file was found at {file_path}.")
        if path.stat().st_size > MAX_PDF_BYTES:
            raise InvalidInputError("The PDF exceeds the 10 MB limit.")
        pdf_bytes = path.read_bytes()
    except OSError as exc:
        raise InvalidInputError(f"The file at {file_path} could not be read.") from exc
    return _report(
        "analyze_resume_file", _parse_pdf(pdf_bytes), job_description, job_title, company
    )


def enable_local_files() -> None:
    """Offer the file tool, which is only safe when client and server share a computer."""
    mcp.tool(output_schema=REPORT_SCHEMA, annotations=_READ_ONLY)(analyze_resume_file)


def create_http_app() -> Starlette:
    """Build the HTTP application, accepting requests large enough for a PDF upload."""
    app = mcp.http_app()
    for route in app.routes:
        manager = getattr(getattr(route, "endpoint", None), "session_manager", None)
        limiter = getattr(manager, "asgi_app", None)
        if hasattr(limiter, "max_body_size"):
            limiter.max_body_size = MAX_REQUEST_BYTES
    return app


def run(argv: list[str] | None = None) -> None:
    """Launch the Resume Intelligence MCP server."""
    parser = argparse.ArgumentParser(
        prog="resume-intelligence-mcp", description="Evidence-aware resume analysis over MCP."
    )
    parser.add_argument(
        "--transport", choices=("http", "stdio"),
        default=os.environ.get("MCP_TRANSPORT", "http"),
        help="stdio for a desktop client that starts the server itself; http otherwise "
             "(default: MCP_TRANSPORT or http)",
    )
    # Hosting platforms announce the port through PORT and need every interface.
    hosted = "PORT" in os.environ
    parser.add_argument(
        "--host", default=os.environ.get("HOST", "0.0.0.0" if hosted else "127.0.0.1"),
        help="HTTP address (default: HOST, or 0.0.0.0 when PORT is set, or 127.0.0.1)",
    )
    parser.add_argument(
        "--port", type=int, default=os.environ.get("PORT", "8000"),
        help="HTTP port (default: PORT or 8000)",
    )
    args = parser.parse_args(argv)
    if args.transport not in {"http", "stdio"}:
        parser.error("MCP_TRANSPORT must be http or stdio")

    # Standard output carries the protocol in stdio mode, so logs go to standard error.
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    if level not in logging.getLevelNamesMapping():
        parser.error(f"LOG_LEVEL {level!r} is not a logging level")
    logging.getLogger("resume_intelligence").setLevel(level)
    if args.transport == "stdio":
        enable_local_files()
        mcp.run(transport="stdio", show_banner=False)
    else:
        logger.info("Serving MCP at http://%s:%d/mcp", args.host, args.port)
        uvicorn.run(create_http_app(), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    run()
