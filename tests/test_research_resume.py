"""Regression tests for defects found by an acceptance test on real research resumes.

All names, employers, papers, and projects here are invented.
"""

import re

import pytest

from resume_intelligence.engines.evidence_matcher import match_requirement
from resume_intelligence.engines.pdf_text import _Fragment, _render, _rows
from resume_intelligence.engines.resume_parser import (
    extract_pdf_text_from_bytes,
    parse_resume_text,
)
from resume_intelligence.models.evidence import MatchType
from resume_intelligence.models.job import JobRequirement


@pytest.fixture
def research_resume(research_pdf):
    return parse_resume_text(extract_pdf_text_from_bytes(research_pdf))


def match(description: str, resume_text: str):
    requirement = JobRequirement(id="REQ-1", description=description, requirement_type="required")
    return match_requirement(requirement, parse_resume_text(resume_text))


def test_skill_list_wrapped_after_a_bold_label_stays_whole(research_resume):
    skills = {skill.name: skill.category for skill in research_resume.skills}

    assert skills["Current and Tide Forecasting"] == "Research Interests"
    assert skills["Field Robotics"] == "Research Interests"
    assert None not in skills.values()


def test_one_long_skill_does_not_discard_the_rest_of_the_list(research_resume):
    skills = [
        skill.name for skill in research_resume.skills if skill.category == "Security & Forensics"
    ]

    assert skills == [
        "Splunk (SIEM)", "Wireshark", "Malware triage",
        "Cloud hardening and incident response drills (graduate coursework)",
        "Volatility", "Log review",
    ]


def test_role_wrapped_beside_a_right_aligned_date(research_resume):
    first, second = research_resume.work_experience

    assert (first.role, first.organization, first.start_date, first.end_date) == (
        "Graduate Teaching Assistant",
        "Department of Ocean Sciences, Fjordland University",
        "Aug 2023", "May 2024",
    )
    assert (second.role, second.organization) == ("Research Intern", "Harbor Institute")


def test_employer_that_nearly_reaches_its_date_is_not_merged_with_the_role():
    fragments = [
        _Fragment(36, 10, 380, 20, "Northern Coastal Survey Cooperative", 9, True, True),
        _Fragment(396, 10, 470, 20, "Aug 2023 - May 2024", 9, False, False),
        _Fragment(36, 21, 110, 31, "Research Intern", 9, False, False),
    ]
    rows = _rows(fragments)

    assert _render(rows, set(), True, rows[0]) == [
        "Northern Coastal Survey Cooperative\tAug 2023 - May 2024", "Research Intern",
    ]


def test_publication_dates_status_and_remarks(research_resume):
    poster, forum, submitted = research_resume.publications

    assert poster.title == "Mapping Kelp Forests with Low-Cost Sonar Arrays"
    assert poster.venue == "12th Nordic Forum on Sea Engineering, Bergen"
    assert (poster.date, poster.status) == ("Apr 2021", "Poster")
    assert (forum.title, forum.venue, forum.date) == (
        "Drift Correction for Tethered Survey Vehicles", "OCEANIX'23 - Forum", "2023",
    )
    assert submitted.venue == "Journal of Invented Oceans"
    assert submitted.status == "Submitted for publication to the Journal of Invented Oceans."


def test_bulleted_papers_are_still_separate_publications():
    resume = parse_resume_text(
        "PUBLICATIONS\n"
        "Selected papers in peer-reviewed journals and IEEE conference proceedings\n"
        "• Tidal Power Forecasting at Scale, Journal of Invented Oceans, 2022\n"
        "• Quiet Propellers for Survey Craft, Journal of Invented Oceans, 2021\n"
    )

    titles = [publication.title for publication in resume.publications]
    assert "Tidal Power Forecasting at Scale" in titles
    assert "Quiet Propellers for Survey Craft" in titles


def test_comma_style_degrees_have_a_field_and_dates(research_resume):
    assert [
        (item.degree, item.field_of_study, item.start_date, item.graduation_date)
        for item in research_resume.education
    ] == [
        ("PhD, Marine Robotics Engineering", "Marine Robotics Engineering",
         "Aug 2023", "May 2028"),
        ("MS, Oceanography", "Oceanography", "Aug 2021", "May 2023"),
    ]


def test_year_in_an_event_name_is_kept(research_resume):
    member, panelist = research_resume.leadership

    assert (member.organization, member.end_date) == ("IEEE FJORD 2026", "2026")
    assert (panelist.organization, panelist.end_date) == ("Coastal Futures event", "May 2026")


def test_project_link_and_named_tools(research_resume):
    project = research_resume.projects[0]

    assert project.title == "KELPNET: Multi-Agent Survey Planner"
    assert project.url == "github.com/example/kelpnet"
    assert project.technologies == ["Python", "NumPy", "pandas", "SQL"]


def test_every_quote_is_verbatim(research_pdf, research_resume):
    def squash(text: str) -> str:
        return re.sub(r"\W", "", text)

    source = squash(extract_pdf_text_from_bytes(research_pdf))
    assert research_resume.additional_evidence
    for item in research_resume.additional_evidence:
        assert squash(item.text) in source


ML_PROJECT = "PROJECTS\nReef Monitor\n• Trained a machine learning model on survey images.\n"


def test_settings_for_experience_are_alternatives():
    result = match(
        "Applied ML experience through research, projects, open-source contributions, "
        "internships, or professional work.", ML_PROJECT,
    )
    assert result.match_type == MatchType.DIRECT

    without = match(
        "Applied ML experience through research, projects, or internships.",
        "PROJECTS\nReef Monitor\n• Painted survey buoys.\n",
    )
    assert without.match_type == MatchType.NO_EVIDENCE


def test_open_source_is_still_required_when_asked_for_itself():
    result = match("Experience with ML and open-source projects.", ML_PROJECT)

    assert result.match_type == MatchType.PARTIAL
    assert "open-source" in result.missing_terms


def test_things_to_build_are_alternatives():
    result = match("Experience building ML applications, systems, or prototypes.", ML_PROJECT)

    assert result.match_type == MatchType.DIRECT
    assert "not confirmed" not in result.explanation


def test_enrolled_student_meets_a_pursuing_requirement():
    description = "Pursuing a Master's or PhD in Computer Science or a related field."
    enrolled = match(
        description, "EDUCATION\nPhD, Computer Science, Fjordland University, May 2099\n"
    )
    finished = match(
        description, "EDUCATION\nPhD, Computer Science, Fjordland University, May 2015\n"
    )

    assert enrolled.match_type == MatchType.DIRECT
    assert "not confirmed" not in enrolled.explanation
    assert finished.match_type == MatchType.PARTIAL


def test_security_as_a_topic_and_data_protection_wording():
    description = "Familiarity with guardrails, security, and data privacy."
    result = match(
        description,
        "WORK EXPERIENCE\nTeaching Assistant, Fjordland University, 2023 - 2024\n"
        "• Taught labs on network security.\n• Led seminars on data protection law.\n",
    )
    unrelated = match(
        description,
        "WORK EXPERIENCE\nClerk, Harbor Institute, 2023 - 2024\n"
        "• Processed Social Security forms.\n",
    )

    assert result.match_type == MatchType.PARTIAL
    assert result.matched_terms == ["security", "data privacy"]
    assert result.missing_terms == ["guardrails"]
    assert unrelated.match_type == MatchType.NO_EVIDENCE


def test_trace_explains_what_is_shown_and_what_is_only_related():
    result = match(
        "Experience with LLMs and generative AI.",
        "PROJECTS\nTide Chat\n• Connected LLMs to a tide table.\n",
    )

    assert result.evidence_traces[0].explanation == (
        "Demonstrates language models; relates to generative ai."
    )
