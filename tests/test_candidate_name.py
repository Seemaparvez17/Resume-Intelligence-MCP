
"""Tests for candidate-name extraction."""

from resume_intelligence.engines.resume_parser import (
    extract_candidate_name,
    parse_resume_text,
)


def test_extracts_candidate_name_from_first_line():
    text = """Jane Doe

Summary:
Computer Science researcher.
"""

    assert extract_candidate_name(text) == "Jane Doe"


def test_extracts_name_after_resume_heading():
    text = """RESUME

Jane Doe

Skills:
Python, PyTorch
"""

    assert extract_candidate_name(text) == "Jane Doe"


def test_ignores_email_and_contact_information():
    text = """jane.doe@example.com
+1 555 123 4567
Jane Doe

Summary:
AI researcher.
"""

    assert extract_candidate_name(text) == "Jane Doe"


def test_returns_none_when_name_is_not_available():
    text = """Professional Summary

Computer Science researcher focused on AI security.

Skills:
Python, PyTorch
"""

    assert extract_candidate_name(text) is None


def test_parser_populates_candidate_name():
    text = """Jane Doe

Summary:
Computer Science researcher.

Skills:
Python, PyTorch
"""

    profile = parse_resume_text(text)

    assert profile.name == "Jane Doe"
