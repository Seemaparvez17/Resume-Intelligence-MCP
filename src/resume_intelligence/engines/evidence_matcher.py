
"""Deterministic, explainable matching between job requirements and resume evidence."""

import re

from resume_intelligence.models.evidence import (
    EvidenceMatch,
    EvidenceTrace,
    MatchType,
)
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeProfile

# Curated concept relationships. These surface potentially relevant evidence;
# they do not prove that a candidate has a qualification.
CONCEPT_ALIASES = {
    "agentic ai": [
        "multi-agent",
        "multi agent",
        "autonomous agents",
        "ai agents",
    ],
    "ai guardrails": [
        "policy verification",
        "policy enforcement",
        "prompt injection defense",
        "safety constraints",
    ],
    "experiment design": [
        "pre-registered protocol",
        "experimental protocol",
        "controlled experiment",
        "evaluation protocol",
    ],
    "experiment evaluation": [
        "model evaluation",
        "error analysis",
        "performance evaluation",
        "evaluation protocol",
    ],
    "generative ai": [
        "large language model",
        "large language models",
        "llm",
        "llms",
        "generative model",
    ],
    "ai ml frameworks": [
        "pytorch",
        "tensorflow",
        "scikit-learn",
        "hugging face transformers",
    ],
}


def normalize(text: str) -> str:
    """Normalize text for case-insensitive matching."""
    return re.sub(r"[^a-z0-9+#.\s-]", " ", text.lower()).strip()


def contains_phrase(text: str, phrase: str) -> bool:
    """Check whether a phrase appears as a complete normalized phrase."""
    normalized_text = normalize(text)
    normalized_phrase = normalize(phrase)

    if not normalized_phrase:
        return False

    pattern = rf"(?<![a-z0-9]){re.escape(normalized_phrase)}(?![a-z0-9])"
    return re.search(pattern, normalized_text) is not None


def collect_resume_evidence(
    resume: ResumeProfile,
) -> list[tuple[str, str]]:
    """Collect searchable evidence and its source section."""
    evidence: list[tuple[str, str]] = []

    def add(text: str | None, section: str) -> None:
        if text and text.strip():
            evidence.append((text.strip(), section))

    add(resume.summary, "summary")

    for skill in resume.skills:
        add(skill.name, "skills")
        for item in skill.evidence:
            add(item, "skills")

    for project in resume.projects:
        add(project.title, "projects")
        add(project.description, "projects")
        for technology in project.technologies:
            add(technology, "projects")
        for outcome in project.outcomes:
            add(outcome, "projects")

    for publication in resume.publications:
        add(publication.title, "publications")
        add(publication.venue, "publications")
        add(publication.description, "publications")
        add(publication.authorship, "publications")

    for experience in resume.work_experience:
        add(experience.role, "work_experience")
        add(experience.organization, "work_experience")
        add(experience.description, "work_experience")
        for achievement in experience.achievements:
            add(achievement, "work_experience")

    for education in resume.education:
        add(education.degree, "education")
        add(education.institution, "education")
        add(education.field_of_study, "education")

    for item in resume.additional_evidence:
        add(item.text, item.source_section)

    return evidence


def match_requirement(
    requirement: JobRequirement,
    resume: ResumeProfile,
) -> EvidenceMatch:
    """Match one job requirement against the complete resume."""
    resume_evidence = collect_resume_evidence(resume)

    direct_matches: list[tuple[str, str]] = []
    skills_only_matches: list[tuple[str, str]] = []
    related_matches: list[tuple[str, str]] = []

    search_terms = requirement.keywords or [requirement.description]

    for text, section in resume_evidence:
        if any(contains_phrase(text, term) for term in search_terms):
            if section == "skills":
                skills_only_matches.append((text, section))
            else:
                direct_matches.append((text, section))

    if direct_matches:
        # Skills-list mentions can corroborate demonstrated evidence, but cannot
        # establish a direct match on their own.
        selected = direct_matches + skills_only_matches
        match_type = MatchType.DIRECT
        confidence = 0.95
        explanation = (
            "Explicit terminology from the requirement was found in the resume. "
            "Review the cited evidence to confirm its context."
        )
    elif skills_only_matches:
        selected = skills_only_matches
        match_type = MatchType.PARTIAL
        confidence = 0.35
        explanation = (
            "The skill is listed in the resume's skills section, but no project, "
            "work, education, or publication evidence demonstrates its use."
        )
    else:
        normalized_requirement = normalize(requirement.description)
        related_terms: list[str] = []

        for concept, aliases in CONCEPT_ALIASES.items():
            if contains_phrase(normalized_requirement, concept):
                related_terms.extend(aliases)

        for text, section in resume_evidence:
            if any(contains_phrase(text, term) for term in related_terms):
                related_matches.append((text, section))

        if related_matches:
            selected = related_matches
            match_type = MatchType.SEMANTIC
            confidence = 0.70
            explanation = (
                "Related terminology from a curated concept map was found. "
                "This is a potential evidence match, not proof of the full qualification."
            )
        else:
            requirement_tokens = {
                token
                for token in re.findall(r"[a-z0-9+#.-]+", normalized_requirement)
                if len(token) > 2
            }

            partial_matches = []

            for text, section in resume_evidence:
                evidence_tokens = set(
                    re.findall(r"[a-z0-9+#.-]+", normalize(text))
                )
                overlap = requirement_tokens.intersection(evidence_tokens)

                if overlap:
                    partial_matches.append((text, section))

            if partial_matches:
                selected = partial_matches
                match_type = MatchType.PARTIAL
                confidence = 0.35
                explanation = (
                    "Some terminology overlaps with the requirement, but the "
                    "available evidence does not establish the full qualification."
                )
            else:
                selected = []
                match_type = MatchType.NO_EVIDENCE
                confidence = 0.0
                explanation = (
                    "No supporting evidence was found in the inspected resume sections. "
                    "This does not prove the candidate lacks the qualification."
                )

    evidence_traces = [
        EvidenceTrace(
            text=text,
            source_section=section,
            match_type=match_type,
            explanation=explanation,
        )
        for text, section in selected
    ]

    return EvidenceMatch(
        requirement_id=requirement.id,
        requirement=requirement.description,
        match_type=match_type,
        evidence=[text for text, _ in selected],
        source_sections=sorted({section for _, section in selected}),
        explanation=explanation,
        confidence=confidence,
        evidence_traces=evidence_traces,
    )


def match_requirements(
    requirements: list[JobRequirement],
    resume: ResumeProfile,
) -> list[EvidenceMatch]:
    """Match multiple job requirements against a resume."""
    return [
        match_requirement(requirement, resume)
        for requirement in requirements
    ]
