"""Structured models for candidate resume information."""

from pydantic import BaseModel, Field


class ResumeEvidence(BaseModel):
    """A piece of candidate experience that can support a job requirement."""

    text: str = Field(min_length=1)
    source_section: str
    title: str | None = Field(
        default=None, description="The project, role, or heading this text belongs to."
    )


class Skill(BaseModel):
    """A technical or professional skill."""

    name: str
    category: str | None = None
    evidence: list[str] = Field(default_factory=list)


class Project(BaseModel):
    """A research, engineering, or professional project."""

    title: str
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(
        default_factory=list, description="Individual statements that make up the description."
    )
    date: str | None = None
    url: str | None = None


class Publication(BaseModel):
    """A publication, paper, or scholarly contribution."""

    title: str
    venue: str | None = None
    description: str | None = None
    authorship: str | None = None
    date: str | None = None
    status: str | None = Field(
        default=None,
        description="Status as the resume words it, such as 'Submitted to ...' or 'Poster'.",
    )


class WorkExperience(BaseModel):
    """A professional, academic, or leadership position."""

    role: str
    organization: str = Field(default="", description="Empty when it could not be identified.")
    description: str = ""
    achievements: list[str] = Field(default_factory=list)
    location: str | None = None
    start_date: str | None = Field(default=None, description="For example 'June 2022'.")
    end_date: str | None = Field(default=None, description="For example 'May 2024' or 'Present'.")

    @property
    def label(self) -> str:
        """Name the position the way it is cited in evidence."""
        return f"{self.role}, {self.organization}" if self.organization else self.role


class Education(BaseModel):
    """An academic qualification."""

    degree: str
    institution: str = Field(default="", description="Empty when it could not be identified.")
    field_of_study: str | None = None
    start_date: str | None = None
    graduation_date: str | None = None
    details: list[str] = Field(default_factory=list)


class Certification(BaseModel):
    """A certification, license, or completed course."""

    name: str
    date: str | None = None


class ResumeProfile(BaseModel):
    """Complete structured candidate profile."""

    name: str | None = None
    summary: str | None = None
    skills: list[Skill] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    publications: list[Publication] = Field(default_factory=list)
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    leadership: list[WorkExperience] = Field(default_factory=list)
    additional_evidence: list[ResumeEvidence] = Field(
        default_factory=list,
        description=(
            "Verbatim resume statements with their section and entry, including text from "
            "sections that were not recognized."
        ),
    )
