
"""Models for explainable evidence matching."""

from enum import Enum

from pydantic import BaseModel, Field


class MatchType(str, Enum):
    """How candidate evidence relates to a job requirement."""

    DIRECT = "direct"
    SEMANTIC = "semantic"
    PARTIAL = "partial"
    NO_EVIDENCE = "no_evidence"


class EvidenceTrace(BaseModel):
    """Traceable source evidence associated with a job requirement."""

    text: str
    source_section: str
    match_type: MatchType
    explanation: str


class EvidenceMatch(BaseModel):
    """Evidence supporting or failing to support a job requirement."""

    requirement_id: str
    requirement: str
    match_type: MatchType
    evidence: list[str] = Field(default_factory=list)
    source_sections: list[str] = Field(default_factory=list)
    explanation: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    evidence_traces: list[EvidenceTrace] = Field(default_factory=list)


class ResumeComparison(BaseModel):
    """Comparison of original and tailored resume evidence coverage."""

    requirement_id: str
    requirement: str
    original_match: EvidenceMatch
    tailored_match: EvidenceMatch
    newly_surfaced_evidence: list[str] = Field(default_factory=list)
    omitted_evidence: list[str] = Field(default_factory=list)


class AuditReport(BaseModel):
    """Overall evidence-aware job matching report."""

    job_title: str
    candidate_name: str | None = None
    matches: list[EvidenceMatch] = Field(default_factory=list)
    comparisons: list[ResumeComparison] = Field(default_factory=list)
    genuinely_missing: list[str] = Field(default_factory=list)
    overlooked_evidence: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
