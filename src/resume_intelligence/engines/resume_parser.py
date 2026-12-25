
"""Extract and organize evidence from PDF resumes and resume text."""

import re
from pathlib import Path

import pymupdf

from resume_intelligence.models.resume import (
    Project,
    ResumeEvidence,
    ResumeProfile,
    Skill,
)


SECTION_ALIASES = {
    "summary": {"summary", "professional summary", "profile", "about me"},
    "skills": {"skills", "technical skills", "core competencies", "technologies"},
    "projects": {"projects", "research projects", "selected projects"},
    "publications": {
        "publications",
        "research publications",
        "selected publications",
        "publications and scholarly work",
    },
    "work_experience": {
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "research experience",
        "teaching experience",
    },
    "education": {"education", "academic background", "academic qualifications"},
    "certifications": {
        "certifications",
        "certifications and achievements",
        "certifications & achievements",
        "licenses and certifications",
    },
    "leadership": {
        "leadership",
        "academic service",
        "leadership, academic service and outreach",
        "leadership and service",
    },
}


def normalize_heading(line: str) -> str | None:
    """Identify a recognized resume section heading."""
    cleaned = re.sub(r"[:\s]+$", "", line.strip().lower())

    for section, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return section

    return None


def extract_candidate_name(text: str) -> str | None:
    """Extract a likely candidate name from the first lines of a resume."""
    ignored_headings = {
        "resume",
        "curriculum vitae",
        "cv",
        "professional resume",
    }

    for raw_line in text.splitlines()[:10]:
        line = raw_line.strip()

        if not line or normalize_heading(line):
            continue

        if line.lower().rstrip(":") in ignored_headings:
            continue

        if "@" in line or re.search(r"\d", line):
            continue

        if re.search(r"https?://|www\.|linkedin|github", line, re.IGNORECASE):
            continue

        words = line.split()

        if 2 <= len(words) <= 5 and all(
            re.fullmatch(r"[A-Za-z][A-Za-z'.-]*", word)
            for word in words
        ):
            return line

    return None


def extract_pdf_text(file_path: str | Path) -> str:
    """Extract selectable text from a PDF resume."""
    path = Path(file_path)

    if path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")

    if not path.exists():
        raise FileNotFoundError(f"Resume file not found: {path}")

    try:
        with pymupdf.open(path) as document:
            pages = [page.get_text("text") for page in document]
    except Exception as exc:
        raise ValueError(f"Could not read PDF: {exc}") from exc

    text = "\n".join(pages).strip()

    if not text:
        raise ValueError(
            "No selectable text found. This PDF may be scanned and require OCR."
        )

    return text


def extract_pdf_text_from_bytes(pdf_bytes: bytes) -> str:
    """Extract selectable text from PDF bytes supplied by an MCP client."""
    if not pdf_bytes:
        raise ValueError("The uploaded PDF is empty.")
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            pages = [page.get_text("text") for page in document]
    except Exception as exc:
        raise ValueError(f"Could not read PDF: {exc}") from exc

    text = "\\n".join(pages).strip()
    if not text:
        raise ValueError(
            "No selectable text found. This PDF may be scanned and require OCR."
        )
    return text


def split_sections(text: str) -> dict[str, list[str]]:
    """Split resume text into recognized sections."""
    sections: dict[str, list[str]] = {"additional": []}
    current_section = "additional"

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if not line:
            continue

        heading = normalize_heading(line)

        if heading:
            current_section = heading
            sections.setdefault(current_section, [])
            continue

        sections.setdefault(current_section, []).append(line)

    return sections


def parse_resume_text(text: str) -> ResumeProfile:
    """Convert extracted resume text into a structured evidence profile."""
    sections = split_sections(text)
    profile = ResumeProfile()

    profile.name = extract_candidate_name(text)

    summary_lines = sections.get("summary", [])
    if summary_lines:
        profile.summary = " ".join(summary_lines)

    for line in sections.get("skills", []):
        cleaned = re.sub(r"^[•*\-]\s*", "", line).strip()

        for item in re.split(r"[,;|]", cleaned):
            skill_name = item.strip()

            if skill_name:
                profile.skills.append(Skill(name=skill_name))

    project_lines = sections.get("projects", [])

    if project_lines:
        project_title = project_lines[0]
        project_description = " ".join(project_lines[1:])

        profile.projects.append(
            Project(
                title=project_title,
                description=project_description or project_title,
            )
        )

        for line in project_lines:
            profile.additional_evidence.append(
                ResumeEvidence(text=line, source_section="projects")
            )

    for section in (
        "publications",
        "work_experience",
        "education",
        "certifications",
        "leadership",
        "additional",
    ):
        for line in sections.get(section, []):
            profile.additional_evidence.append(
                ResumeEvidence(
                    text=line,
                    source_section=section,
                )
            )

    return profile


def parse_resume_pdf(file_path: str | Path) -> ResumeProfile:
    """Extract and structure a PDF resume."""
    return parse_resume_text(extract_pdf_text(file_path))
