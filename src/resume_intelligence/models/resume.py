
"""Structured models for candidate resume information."""

from pydantic import BaseModel, Field


class ResumeEvidence(BaseModel):
    """A piece of candidate experience that can support a job requirement."""

    text: str = Field(min_length=1)
    source_section: str
    title: str | None = None


class Skill(BaseModel):
    """A technical or professional skill."""

    name: str
    evidence: list[str] = Field(default_factory=list)


class Project(BaseModel):
    """A research, engineering, or professional project."""

    title: str
    description: str
    technologies: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)


class Publication(BaseModel):
    """A publication, paper, or scholarly contribution."""

    title: str
    venue: str | None = None
    description: str | None = None
    authorship: str | None = None


class WorkExperience(BaseModel):
    """A professional or academic work experience."""

    role: str
    organization: str
    description: str
    achievements: list[str] = Field(default_factory=list)


class Education(BaseModel):
    """An academic qualification."""

    degree: str
    institution: str
    field_of_study: str | None = None
    graduation_date: str | None = None


class ResumeProfile(BaseModel):
    """Complete structured candidate profile."""

    name: str | None = None
    summary: str | None = None
    skills: list[Skill] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    publications: list[Publication] = Field(default_factory=list)
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    additional_evidence: list[ResumeEvidence] = Field(default_factory=list)
