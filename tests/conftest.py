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


@pytest.fixture
def research_pdf() -> bytes:
    """An invented research resume with bold labels, tight dates, and comma-style degrees.

    Word processors wrap text wherever the next word no longer fits, so each row below ends
    where such a program would break it.
    """
    width = pymupdf.get_text_length
    fonts = {"b": "hebo", "r": "helv"}
    # Each row: [(font, text), ...], right-aligned date, extra space above.
    rows: list[tuple[list[tuple[str, str]], str | None, bool]] = [
        ([("b", "Noor Halvorsen")], None, False),
        ([("r", "Bergen, Norway | noor@example.com")], None, False),
        ([("b", "EDUCATION")], None, True),
        ([("b", "Fjordland University")], "Aug 2023 - May 2028", False),
        ([("r", "PhD, Marine Robotics Engineering")], None, False),
        ([("b", "Fjordland University")], "Aug 2021 - May 2023", False),
        ([("r", "MS, Oceanography")], None, False),
        ([("b", "SKILLS")], None, True),
        ([("b", "Research Interests: "),
          ("r", "Underwater Mapping, Sensor Fusion, Coastal Resilience, Current and Tide")],
         None, False),
        ([("r", "Forecasting, Field Robotics, Docking and Recovery, Acoustic Positioning, Sonar "
                "Imaging, Buoy")],
         None, False),
        ([("r", "Networks, Digital Charting")], None, False),
        ([("b", "Security & Forensics: "),
          ("r", "Splunk (SIEM), Wireshark, Malware triage, Cloud hardening and incident")],
         None, False),
        ([("r", "response drills (graduate coursework), Volatility, Log review")], None, False),
        ([("b", "PROJECTS")], None, True),
        ([("b", "KELPNET: Multi-Agent Survey Planner | github.com/example/kelpnet")], None, False),
        ([("r", "• Built route planning in Python with NumPy and pandas over a SQL store.")],
         None, False),
        ([("b", "WORK EXPERIENCE")], None, True),
        ([("b", "Department of Ocean Sciences, Fjordland University | "),
          ("r", "Graduate Teaching")], "Aug 2023 - May 2024", False),
        ([("r", "Assistant")], None, False),
        ([("r", "• Led seminars on information privacy and data protection law.")], None, False),
        ([("b", "Harbor Institute | "), ("r", "Research Intern")], "Jun 2020 - Aug 2020", True),
        ([("r", "• Calibrated sonar rigs before each survey.")], None, False),
        ([("b", "PUBLICATIONS")], None, True),
        ([("b", '"Mapping Kelp Forests with Low-Cost Sonar Arrays" {POSTER}'),
          ("r", ", 12th Nordic Forum on")], "Apr 2021", False),
        ([("r", "Sea Engineering, Bergen")], None, False),
        ([("b", "Drift Correction for Tethered Survey Vehicles"), ("r", ", OCEANIX'23 - Forum")],
         "2023", True),
        ([("b", "Adaptive Sonar Encoders for Seabed Classification"),
          ("r", ", Journal of Invented Oceans")], None, True),
        ([("r", "• Submitted for publication to the Journal of Invented Oceans.")], None, False),
        ([("b", "LEADERSHIP")], None, True),
        ([("b", "Program Committee Member, IEEE FJORD 2026")], "2026", False),
        ([("b", "Panel Member, Coastal Futures event")], "May 2026", True),
    ]
    size, left, right = 9, 36, 445
    with pymupdf.open() as document:
        page = document.new_page()
        y = 40
        for runs, date, spaced in rows:
            y += 20 if spaced else 11
            x = left
            for font, text in runs:
                page.insert_text((x, y), text, fontsize=size, fontname=fonts[font])
                x += width(text, fontname=fonts[font], fontsize=size)
            assert x < right
            if date:
                start = right - width(date, fontname="helv", fontsize=size)
                assert start > x
                page.insert_text((start, y), date, fontsize=size, fontname="helv")
        return document.tobytes()
