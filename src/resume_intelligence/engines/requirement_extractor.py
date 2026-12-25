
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
    "basic qualifications",
    "what you will need",
    "what you'll need",
    "what we are looking for",
    "what we're looking for",
    "qualifications",
    "qualifications and skills",
    "education and experience",
    "education & experience",
    "knowledge and skills",
    "knowledge & skills",
    "who we're looking for",
    "who we are looking for",
    "your qualifications",
    "you will need",
    "you'll bring",
    "what you bring",
    "about you",
    "about the candidate",
    "your background",
    "who you are",
    "the ideal candidate",
    "what we expect",
    "required skills",
    "required experience",
    "minimum requirements",
    "basic requirements",
}

PREFERRED_HEADINGS = {
    "preferred qualifications",
    "desired qualifications",
    "nice to have",
    "nice-to-have",
    "additional qualifications",
    "preferred skills",
    "bonus qualifications",
    "special attributes",
    "additional skills",
    "preferred experience",
}

KEYWORD_PHRASES = (
    "reinforcement learning",
    "multi-gpu",
    "deep learning",
    "pytorch",
    "tensorflow",
    "python",
    "android",
    "llm agents",
    "multi-agent systems",
    "multi-agent",
    "ai security",
    "anomaly detection",
    "controlled experiments",
    "experiment design",
    "language models",
    "fine-tuning",
    "policy optimization",
    "reward design",
    "usenix security",
    "ieee security and privacy",
    "neurips",
    "icml",
    "iclr",
    "acl",
    "emnlp",
    "ccs",
)


RESPONSIBILITY_HEADINGS = {
    "responsibilities",
    "what you will do",
    "what you'll do",
    "key responsibilities",
    "job responsibilities",
    "role overview",
    "duties",
    "your responsibilities",
    "in this role",
    "how you will contribute",
    "your impact",
    "what you will work on",
    "what you will be doing",
    "day to day",
    "position responsibilities",
    "key duties",
    "what you will be responsible for",
}


def normalize_heading(line: str) -> str:
    """Normalize a possible job-description heading."""
    heading = line.strip().lower()
    heading = re.sub(r"^#{1,6}\s*", "", heading)
    heading = re.sub(r"[*_`]", "", heading)
    heading = re.sub(r"[:\s]+$", "", heading)
    return heading.strip()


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


def clean_bullet(line: str) -> str:
    """Remove common bullet and numbering prefixes."""
    return re.sub(
        r"^\s*(?:[-*•▪◦]|\d+[.)])\s*",
        "",
        line,
    ).strip()


def extract_bullet_items(text: str) -> list[str]:
    """Extract bullet-style statements from a section."""
    items = []

    for line in text.splitlines():
        cleaned = clean_bullet(line)
        if cleaned and cleaned != line.strip():
            items.append(cleaned)

    return items


def extract_keywords(text: str) -> list[str]:
    """Extract specific technical terms that can be matched independently."""
    normalized = text.lower()
    return [
        phrase
        for phrase in KEYWORD_PHRASES
        if re.search(
            rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])",
            normalized,
        )
    ]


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

        # Stop collecting when a new, unrecognized heading appears.
        # This avoids assigning unrelated sections to the previous category.
        if line.strip() and (
            line.strip().startswith("#")
            or (
                len(line.strip()) < 80
                and line.strip().endswith(":")
            )
        ):
            current_section = None
            continue

        cleaned = clean_bullet(line)

        if cleaned and current_section is not None:
            is_bullet = cleaned != line.strip()
            if not is_bullet and sections[current_section]:
                sections[current_section][-1] = (
                    f"{sections[current_section][-1]} {cleaned}"
                )
            else:
                sections[current_section].append(cleaned)

    def build_items(
        items: list[str],
        requirement_type: RequirementType,
        prefix: str,
    ) -> list[JobRequirement]:
        # Preserve order while removing duplicate statements.
        unique_items = list(dict.fromkeys(items))

        return [
            JobRequirement(
                id=f"{prefix}-{index}",
                description=item,
                requirement_type=requirement_type,
                keywords=extract_keywords(item),
            )
            for index, item in enumerate(unique_items, start=1)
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
