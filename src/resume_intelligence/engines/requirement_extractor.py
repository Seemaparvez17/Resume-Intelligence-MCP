
"""Extract structured requirements from job descriptions."""

import re

from resume_intelligence.models.job import (
    JobPosting,
    JobRequirement,
    RequirementType,
)


REQUIRED_HEADINGS = {
    "requirements",
    "required qualifications",
    "minimum qualifications",
    "what you will need",
    "what you'll need",
    "basic qualifications",
    "education & experience",
    "education and experience",
    "knowledge & skills",
    "knowledge and skills",
    "who we're looking for",
    "who we are looking for",
}

PREFERRED_HEADINGS = {
    "preferred qualifications",
    "desired qualifications",
    "nice to have",
    "additional qualifications",
}

RESPONSIBILITY_HEADINGS = {
    "responsibilities",
    "what you will do",
    "what you'll do",
    "key responsibilities",
    "job responsibilities",
    "role overview",
}


def normalize_heading(line: str) -> str:
    """Normalize a possible job-description heading."""
    return re.sub(r"[:\s]+$", "", line.strip().lower())


def classify_heading(line: str) -> RequirementType | None:
    """Classify a job-description section heading."""
    heading = normalize_heading(line)

    if heading in REQUIRED_HEADINGS:
        return RequirementType.REQUIRED

    if heading in PREFERRED_HEADINGS:
        return RequirementType.PREFERRED

    if heading in RESPONSIBILITY_HEADINGS:
        return RequirementType.RESPONSIBILITY

    return None


def extract_bullet_items(text: str) -> list[str]:
    """Extract bullet-style statements from a section."""
    items = []

    for line in text.splitlines():
        cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()

        if cleaned and cleaned != line.strip():
            items.append(cleaned)

    return items


def extract_requirements(
    description: str,
    title: str,
    company: str | None = None,
) -> JobPosting:
    """Extract structured job requirements from section headings."""
    sections: dict[RequirementType, list[str]] = {
        RequirementType.REQUIRED: [],
        RequirementType.PREFERRED: [],
        RequirementType.RESPONSIBILITY: [],
    }

    current_section = None

    for line in description.splitlines():
        heading_type = classify_heading(line)

        if heading_type:
            current_section = heading_type
            continue

        cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()

        if cleaned and current_section is not None:
            sections[current_section].append(cleaned)

    def build_items(
        items: list[str],
        requirement_type: RequirementType,
        prefix: str,
    ) -> list[JobRequirement]:
        return [
            JobRequirement(
                id=f"{prefix}-{index}",
                description=item,
                requirement_type=requirement_type,
            )
            for index, item in enumerate(items, start=1)
        ]

    required = build_items(
        sections[RequirementType.REQUIRED],
        RequirementType.REQUIRED,
        "REQ",
    )

    preferred = build_items(
        sections[RequirementType.PREFERRED],
        RequirementType.PREFERRED,
        "PREF",
    )

    responsibilities = build_items(
        sections[RequirementType.RESPONSIBILITY],
        RequirementType.RESPONSIBILITY,
        "RESP",
    )

    return JobPosting(
        title=title,
        company=company,
        description=description,
        requirements=required,
        preferred_qualifications=preferred,
        responsibilities=responsibilities,
    )
