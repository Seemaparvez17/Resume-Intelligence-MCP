"""Deterministic, explainable matching between job requirements and resume evidence."""

import re

from resume_intelligence.models.evidence import EvidenceMatch, EvidenceTrace, MatchType
from resume_intelligence.models.job import JobRequirement
from resume_intelligence.models.resume import ResumeProfile

CONCEPT_ALIASES = {
    "agentic ai": ["multi-agent", "multi agent", "autonomous agents", "ai agents"],
    "ai guardrails": [
        "policy verification", "policy enforcement",
        "prompt injection defense", "safety constraints",
    ],
    "experiment design": [
        "pre-registered protocol", "experimental protocol",
        "controlled experiment", "evaluation protocol",
    ],
    "experiment evaluation": [
        "model evaluation", "error analysis",
        "performance evaluation", "evaluation protocol",
    ],
    "generative ai": [
        "large language model", "large language models",
        "llm", "llms", "generative model",
    ],
    "ai ml frameworks": ["pytorch", "tensorflow", "scikit-learn", "hugging face transformers"],
}

STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "have", "has",
    "using", "use", "experience", "knowledge", "ability", "strong", "good",
    "working", "familiarity", "proficiency", "including", "such", "across",
    "years", "year", "required", "preferred", "plus", "about", "into",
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


def collect_resume_evidence(resume: ResumeProfile) -> list[tuple[str, str]]:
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


def _tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9+#.-]+", normalize(text))
        if len(token) > 2 and token not in STOPWORDS
    }


def match_requirement(requirement: JobRequirement, resume: ResumeProfile) -> EvidenceMatch:
    """Match one requirement without treating a single keyword as proof of a compound skill."""
    evidence = collect_resume_evidence(resume)
    substantive = [(text, section) for text, section in evidence if section != "skills"]
    skills = [(text, section) for text, section in evidence if section == "skills"]

    terms = requirement.keywords or []
    if not terms:
        # A short requirement is a useful exact phrase; otherwise compare meaningful terms.
        terms = [requirement.description]

    matched_terms = {
        term for term in terms
        if any(contains_phrase(text, term) for text, _ in substantive)
    }
    direct_matches = [
        (text, section) for text, section in substantive
        if any(contains_phrase(text, term) for term in terms)
    ]
    skills_matches = [
        (text, section) for text, section in skills
        if any(contains_phrase(text, term) for term in terms)
    ]

    # For compound requirements, require every extracted technical term to be
    # demonstrated in substantive resume evidence before assigning DIRECT.
    all_terms_demonstrated = bool(matched_terms) and len(matched_terms) == len(terms)
    if direct_matches and all_terms_demonstrated:
        selected = direct_matches + skills_matches
        match_type = MatchType.DIRECT
        confidence = 0.90
        explanation = (
            "All extracted technical terms are supported by non-skills resume evidence. "
            "Review the cited context to confirm the depth and recency of experience."
        )
    elif direct_matches or skills_matches:
        selected = direct_matches + skills_matches
        match_type = MatchType.PARTIAL
        confidence = 0.45 if direct_matches else 0.30
        if len(terms) > 1 and matched_terms:
            missing_terms = [term for term in terms if term not in matched_terms]
            explanation = (
                "The resume demonstrates only part of this compound requirement. "
                f"Evidence was not found for: {', '.join(missing_terms)}."
            )
        elif skills_matches and not direct_matches:
            explanation = (
                "The skill appears in the skills section, but no project, work, "
                "education, or publication evidence demonstrates its use."
            )
        else:
            explanation = (
                "Some requirement terminology appears in substantive resume evidence, "
                "but the available text does not establish the full qualification."
            )
    else:
        normalized_requirement = normalize(requirement.description)
        related_terms: list[str] = []
        for concept, aliases in CONCEPT_ALIASES.items():
            if contains_phrase(normalized_requirement, concept):
                related_terms.extend(aliases)

        related_matches = [
            (text, section) for text, section in substantive
            if any(contains_phrase(text, term) for term in related_terms)
        ]
        if related_matches:
            selected = related_matches
            match_type = MatchType.SEMANTIC
            confidence = 0.65
            explanation = (
                "Related terminology from a curated concept map was found. "
                "This is a potential relationship, not proof of the full qualification."
            )
        else:
            requirement_tokens = _tokens(requirement.description)
            partial_matches = []
            for text, section in substantive:
                overlap = requirement_tokens.intersection(_tokens(text))
                # Require at least two meaningful shared terms, or one unusually
                # specific token (8+ characters), to avoid generic-word matches.
                if len(overlap) >= 2 or any(len(token) >= 8 for token in overlap):
                    partial_matches.append((text, section))
            if partial_matches:
                selected = partial_matches
                match_type = MatchType.PARTIAL
                confidence = 0.25
                explanation = (
                    "Some meaningful terminology overlaps with the requirement, "
                    "but there is insufficient evidence to establish the qualification."
                )
            else:
                selected = []
                match_type = MatchType.NO_EVIDENCE
                confidence = 0.0
                explanation = (
                    "No supporting evidence was found in the inspected resume sections. "
                    "This does not prove the candidate lacks the qualification."
                )

    traces = [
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
        evidence_traces=traces,
    )


def match_requirements(
    requirements: list[JobRequirement], resume: ResumeProfile
) -> list[EvidenceMatch]:
    """Match multiple job requirements against a resume."""
    return [match_requirement(requirement, resume) for requirement in requirements]
