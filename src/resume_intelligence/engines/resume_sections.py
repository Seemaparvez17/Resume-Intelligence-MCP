"""Recognition of resume section headings."""

import re

SECTION_ALIASES = {
    "summary": {"summary", "professional summary", "profile", "about me", "personal statement",
                "summary of qualifications", "qualifications summary"},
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
        "where i've worked",
        "where i have worked",
    },
    "education": {"education", "academic background", "academic qualifications", "qualifications"},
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
    "languages": {"languages", "spoken languages"},
    "contact": {"contact", "contact information", "contact details", "personal details"},
    "awards": {"awards", "honors", "honours"},
}

# A heading such as "Selected Industry Experience" is recognized when every word is
# either a section noun or a modifier. The first section below whose noun appears wins,
# so "Projects and Research Experience" is resolved the same way every time.
_SECTION_NOUNS = (
    ("publications", {"publications", "publication", "papers", "patents", "scholarly"}),
    ("certifications", {"certifications", "certification", "certificates", "licenses"}),
    ("projects", {"projects", "project", "portfolio"}),
    ("work_experience", {"experience", "employment", "career"}),
    (
        "leadership",
        {"leadership", "outreach", "volunteer", "volunteering", "extracurricular",
         "extracurriculars", "activities", "involvement", "memberships", "affiliations"},
    ),
    ("education", {"education", "academics"}),
    (
        "skills",
        {"skills", "competencies", "technologies", "toolkit", "toolbox", "expertise",
         "proficiencies", "tools"},
    ),
    ("awards", {"awards", "honors", "honours", "achievements", "accomplishments"}),
    ("summary", {"summary", "profile", "objective", "overview"}),
)
_MODIFIERS = {
    "a", "academic", "additional", "and", "applied", "areas", "background", "certificates",
    "community", "core", "frameworks", "history", "i", "industry", "internship", "key",
    "languages", "my", "notable", "of", "open", "other", "personal", "professional",
    "programming", "qualifications", "recent", "relevant", "research", "scholarships",
    "scholarly", "selected", "service", "side", "software", "source", "stack", "teaching",
    "tech", "technical", "the", "training", "work",
}
_ALL_NOUNS = set().union(*(nouns for _, nouns in _SECTION_NOUNS))


def clean_heading(line: str) -> str:
    """Strip decoration that commonly surrounds a heading."""
    cleaned = re.sub(r"^#{1,6}\s+", "", line.strip()).replace("’", "'")
    cleaned = re.sub(r"^[*_]{1,3}|[*_]{1,3}:?$", "", cleaned)
    # Headings are sometimes letter-spaced: "E D U C A T I O N".
    if re.fullmatch(r"(?:[A-Z] ){3,}[A-Z]", cleaned):
        cleaned = cleaned.replace(" ", "")
    return re.sub(r"[:\s]+$", "", cleaned).strip()


def normalize_heading(line: str) -> str | None:
    """Identify a recognized resume section heading."""
    cleaned = clean_heading(line).lower()
    if not cleaned or len(cleaned) > 70:
        return None

    for section, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return section

    if not re.fullmatch(r"[a-z&/,\s-]+", cleaned):
        return None
    words = set(re.findall(r"[a-z]+", cleaned))
    if len(words) > 7 or not words <= (_ALL_NOUNS | _MODIFIERS):
        return None
    for section, nouns in _SECTION_NOUNS:
        if words & nouns:
            return section
    return None
