
"""Structured models for job descriptions and requirements."""

from enum import Enum

from pydantic import BaseModel, Field


class RequirementType(str, Enum):
    """Classification of job requirements."""

    REQUIRED = "required"
    PREFERRED = "preferred"
    RESPONSIBILITY = "responsibility"


class JobRequirement(BaseModel):
    """An individual qualification or responsibility from a job posting."""

    id: str
    description: str = Field(min_length=1)
    requirement_type: RequirementType
    keywords: list[str] = Field(default_factory=list)


class JobPosting(BaseModel):
    """A structured job posting."""

    title: str
    company: str | None = None
    description: str
    requirements: list[JobRequirement] = Field(default_factory=list)
    preferred_qualifications: list[JobRequirement] = Field(default_factory=list)
    responsibilities: list[JobRequirement] = Field(default_factory=list)
    warnings: list[str] = Field(
        default_factory=list, description="Text that was skipped or had to be inferred."
    )
