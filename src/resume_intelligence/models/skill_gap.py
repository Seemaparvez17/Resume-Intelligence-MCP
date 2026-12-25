"""Models for checking skills that another tool reported as missing from a resume."""

from enum import Enum

from pydantic import BaseModel, Field


class SkillGapStatus(str, Enum):
    """What the resume really shows for a skill reported as missing."""

    ALREADY_NAMED = "already_named"
    SHOWN_IN_OTHER_WORDS = "shown_in_other_words"
    PARTLY_SUPPORTED = "partly_supported"
    NEEDS_CONFIRMATION = "needs_confirmation"
    NOT_FOUND = "not_found"


class SkillEvidence(BaseModel):
    """A resume statement that bears on one skill."""

    quote: str = Field(description="Verbatim resume text.")
    source_section: str
    source_title: str | None = None
    because: str = Field(description="The words in the quote that connect it to the skill.")


class SkillGapResult(BaseModel):
    """The finding for one skill."""

    skill: str
    status: SkillGapStatus = Field(
        description=(
            "already_named: the resume shows it under this or an equivalent name. "
            "shown_in_other_words: work on the resume is a case of it, but never uses the term. "
            "partly_supported: only listed, only part of it, or only closely related work. "
            "needs_confirmation: rests on a quote the caller proposed; the quote is real, but "
            "whether it shows the skill was not checked. "
            "not_found: no evidence, which does not prove that the candidate lacks it."
        )
    )
    explanation: str
    evidence: list[SkillEvidence] = Field(default_factory=list)
    job_context: str | None = Field(
        default=None, description="The job posting's own sentence about this skill, if found."
    )
    suggestion: str


class ProposedEvidence(BaseModel):
    """A quote the caller believes shows a skill."""

    skill: str = Field(description="One of missing_skills, written the same way.")
    quote: str = Field(description="Words copied exactly from a single resume statement.")


class RejectedQuote(BaseModel):
    """A proposed quote that failed a check."""

    skill: str
    quote: str
    reason: str


class SkillGapReport(BaseModel):
    """Result of checking skills reported as missing against the resume itself."""

    summary: str
    results: list[SkillGapResult]
    safe_to_add: list[str] = Field(
        default_factory=list,
        description="Supported skills that the skills section does not list by this name yet.",
    )
    ask_candidate: list[str] = Field(
        default_factory=list, description="Skills to add only if the candidate confirms them."
    )
    leave_out: list[str] = Field(
        default_factory=list, description="Skills the resume shows no evidence for."
    )
    rejected_quotes: list[RejectedQuote] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
