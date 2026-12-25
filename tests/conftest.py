"""Shared fixtures for realistic resumes and job descriptions."""

from pathlib import Path

import pymupdf
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def classic_pdf() -> bytes:
    """Two pages, right-aligned dates, bullets drawn as shapes, one unknown heading."""
    return (FIXTURES / "resumes" / "classic_two_page.pdf").read_bytes()


@pytest.fixture
def two_column_pdf() -> bytes:
    """Sidebar layout with informal headings and an accented name."""
    return (FIXTURES / "resumes" / "two_column.pdf").read_bytes()


@pytest.fixture
def office_pdf() -> bytes:
    """A word processor export with numbered papers and British section names."""
    return (FIXTURES / "resumes" / "office_export.pdf").read_bytes()


@pytest.fixture
def platform_job() -> str:
    """Curly apostrophes, unbulleted requirements, nested bullets, and a benefits section."""
    return (FIXTURES / "jobs" / "ml_platform_engineer.txt").read_text(encoding="utf-8")


@pytest.fixture
def paragraph_job() -> str:
    """A whole job description pasted as one line."""
    return (FIXTURES / "jobs" / "messy_paragraph.txt").read_text(encoding="utf-8")


@pytest.fixture
def image_only_pdf() -> bytes:
    """A scanned page: an image with no selectable text."""
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40))
    pixmap.clear_with(200)
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_image(page.rect, pixmap=pixmap)
        return document.tobytes()


@pytest.fixture
def encrypted_pdf(classic_pdf: bytes) -> bytes:
    """A password-protected resume."""
    with pymupdf.open(stream=classic_pdf, filetype="pdf") as document:
        return document.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner"
        )


@pytest.fixture
def latex_style_pdf() -> bytes:
    """Bullet characters, hanging indents, indented roles, and one font size throughout."""
    rows = [
        (60, "Maya Chen", True, None), (60, "maya@example.com", False, None),
        (60, "EXPERIENCE", True, None),
        (72, "Data Engineer", True, "Mar 2020 - Present"), (72, "Litware", False, "Boston, MA"),
        (84, "•", False, None),
        (96, "Built Kafka pipelines that load clinical trial records into", False, 0),
        (96, "Snowflake every fifteen minutes", False, None),
        (84, "•", False, None), (96, "Reduced warehouse cost by 30%", False, 0),
        (72, "Systems Analyst", True, "Jan 2018 - Feb 2020"), (72, "Proseware", False, "Troy, NY"),
        (84, "•", False, None),
        (96, "Documented intake workflows for four laboratories", False, 0),
        (60, "PROJECTS", True, None),
        (72, "Orchard Map", True, "2021"),
        (84, "•", False, None),
        (96, "Published an open source map of community orchards", False, 0),
        (72, "Tide Clock", True, "2019"),
        (84, "•", False, None), (96, "Programmed a Raspberry Pi display in Python", False, 0),
        (60, "TECHNICAL SKILLS", True, None),
        (72, "Languages: Python, SQL, Scala", False, None),
        (72, "Tools: Airflow, dbt, Git", False, None),
    ]
    with pymupdf.open() as document:
        page = document.new_page()
        y = 60
        for x, text, bold, right in rows:
            if right != 0:
                y += 14
            font = "hebo" if bold else "helv"
            page.insert_text((x, y), text, fontsize=10, fontname=font)
            if isinstance(right, str):
                width = pymupdf.get_text_length(right, fontname="helv", fontsize=10)
                page.insert_text((540 - width, y), right, fontsize=10, fontname="helv")
        return document.tobytes()
