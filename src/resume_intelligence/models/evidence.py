"""Models for explainable evidence matching."""

from enum import Enum

from pydantic import BaseModel, Field

from resume_intelligence.models.job import RequirementType
from resume_intelligence.models.resume import ResumeProfile


class MatchType(str, Enum):
    """How candidate evidence relates to a job requirement."""

    DIRECT = "direct"
    SEMANTIC = "semantic"
    PARTIAL = "partial"
    NO_EVIDENCE = "no_evidence"


class EvidenceStrength(str, Enum):
    """What kind of support one piece of resume text gives."""

    DEMONSTRATED = "demonstrated"
    RELATED = "related"
    CLAIMED = "claimed"


class EvidenceTrace(BaseModel):
    """Traceable source evidence associated with a job requirement."""

    text: str = Field(description="Verbatim resume text.")
    source_section: str
    source_title: str | None = Field(
        default=None, description="The role, project, or publication the text belongs to."
    )
    match_type: MatchType
    strength: EvidenceStrength = Field(
        default=EvidenceStrength.DEMONSTRATED,
        description=(
            "demonstrated: used in work, a project, or a publication. "
            "related: suggests the skill without naming it. "
            "claimed: only listed, summarized, or studied."
        ),
    )
    matched_terms: list[str] = Field(default_factory=list)
    explanation: str


class EvidenceMatch(BaseModel):
    """Evidence supporting or failing to support a job requirement."""

    requirement_id: str
    requirement: str
    requirement_type: RequirementType | None = None
    match_type: MatchType
    evidence: list[str] = Field(default_factory=list)
    source_sections: list[str] = Field(default_factory=list)
    explanation: str
    confidence: float = Field(
        ge=0.0, le=1.0, default=0.0,
        description="Heuristic strength of the evidence, not a probability.",
    )
    matched_terms: list[str] = Field(default_factory=list)
    missing_terms: list[str] = Field(
        default_factory=list,
        description="Parts of the requirement that the resume does not show.",
    )
    evidence_traces: list[EvidenceTrace] = Field(default_factory=list)


class ResumeComparison(BaseModel):
    """Comparison of original and tailored resume evidence coverage."""

    requirement_id: str
    requirement: str
    original_match: EvidenceMatch
    tailored_match: EvidenceMatch
    newly_surfaced_evidence: list[str] = Field(default_factory=list)
    omitted_evidence: list[str] = Field(default_factory=list)


class MatchCounts(BaseModel):
    """Number of requirements in each match category."""

    total: int = 0
    direct: int = 0
    semantic: int = 0
    partial: int = 0
    no_evidence: int = 0


class AuditSummary(BaseModel):
    """Counts of match results, overall and by requirement type."""

    overview: str = ""
    overall: MatchCounts = Field(default_factory=MatchCounts)
    required: MatchCounts = Field(default_factory=MatchCounts)
    preferred: MatchCounts = Field(default_factory=MatchCounts)
    responsibilities: MatchCounts = Field(default_factory=MatchCounts)


class AuditReport(BaseModel):
    """Overall evidence-aware job matching report."""

    job_title: str
    company: str | None = None
    candidate_name: str | None = None
    summary: AuditSummary = Field(default_factory=AuditSummary)
    matches: list[EvidenceMatch] = Field(default_factory=list)
    comparisons: list[ResumeComparison] = Field(default_factory=list)
    missing_evidence: list[str] = Field(
        default_factory=list,
        description=(
            "Requirements the resume shows no evidence for. "
            "This is not proof that the candidate lacks them."
        ),
    )
    genuinely_missing: list[str] = Field(
        default_factory=list,
        description="Same content as missing_evidence, kept for existing clients.",
    )
    overlooked_evidence: list[str] = Field(
        default_factory=list, description="Requirements with only partial evidence."
    )
    recommendations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(
        default_factory=list, description="Anything that may make this analysis incomplete."
    )
    candidate_profile: ResumeProfile | None = Field(
        default=None, description="What was read from the resume, so it can be checked."
    )
