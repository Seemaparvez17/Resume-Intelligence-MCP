"""Tests for the local demonstration page."""

import asyncio
import base64
import logging

import pymupdf
import pytest
from starlette.testclient import TestClient

from resume_intelligence.demo import app as demo
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.server import MAX_PDF_BYTES

JOB = {"job_description": "Requirements:\n- Experience with Python", "job_title": "Engineer"}


@pytest.fixture
def client():
    with TestClient(demo.create_app(), base_url="http://127.0.0.1:8765") as client:
        yield client


def encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_samples_give_the_documented_results():
    results = asyncio.run(demo.check_samples())
    assert len(results) == 6
    assert [line for passed, line in results if not passed] == []


def test_every_sample_job_is_read_completely():
    for job in demo.load_samples()["jobs"]:
        posting = extract_requirements(job["text"], job["title"], job["company"])
        assert posting.requirements and posting.preferred_qualifications
        assert posting.responsibilities and not posting.warnings


def test_samples_use_reserved_contact_details():
    samples = demo.load_samples()
    for resume in samples["resumes"]:
        for text in (resume["text"], *(version["text"] for version in resume["versions"])):
            assert "@example.com" in text


def test_page_and_samples_are_served_without_caching(client):
    for path in ("/", "/app.js", "/style.css", "/api/samples"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
    assert "script-src 'self'" in response.headers["content-security-policy"]


def test_analysis_and_comparison_return_tool_reports(client):
    resume = demo.load_samples()["resumes"][0]
    analysis = client.post("/api/analyze", json={"resume_text": resume["text"], **JOB}).json()
    assert analysis["report"]["matches"][0]["match_type"] == "direct"
    assert analysis["resume_text"] == resume["text"]

    tailored = resume["versions"][0]["text"]
    comparison = client.post(
        "/api/compare", json={"resume_text": resume["text"], "tailored_text": tailored, **JOB}
    ).json()
    assert comparison["report"]["comparison_summary"]["verdict"]
    assert comparison["tailored_text"] == tailored


def test_pdf_uploads_are_accepted_for_both_versions(client, classic_pdf, two_column_pdf):
    response = client.post(
        "/api/compare",
        json={
            "resume_pdf_base64": encode(classic_pdf),
            "tailored_pdf_base64": encode(two_column_pdf), **JOB,
        },
    )
    assert response.status_code == 200
    assert response.json()["report"]["candidate_name"] == "Priya Raman"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"resume_text": " "}, "resume text is empty"),
        ({"resume_text": "x" * 200_001}, "limit is 200,000"),
        ({"resume_text": 5}, "must be text"),
        ({"job_title": ""}, "job title is empty"),
        ({"job_description": "We make tea."}, "No job requirements"),
        ({"resume_pdf_base64": "not base64!"}, "valid standard base64"),
        ({"resume_pdf_base64": encode(b"plain text")}, "PDF header"),
        ({"resume_pdf_base64": encode(b"%PDF-1.7" + b"0" * MAX_PDF_BYTES)}, "10 MB limit"),
    ],
    ids=["empty", "long", "type", "title", "job", "base64", "not-pdf", "oversized"],
)
def test_bad_input_is_explained(client, changes, message):
    response = client.post("/api/analyze", json={"resume_text": "Jane Doe", **JOB, **changes})
    assert response.status_code == 422
    assert message in response.json()["error"]


def test_scanned_locked_and_long_pdfs_are_explained(client, image_only_pdf, encrypted_pdf):
    with pymupdf.open() as document:
        for _ in range(51):
            document.new_page().insert_text((72, 72), "Jane Doe")
        long_pdf = document.tobytes()
    for data, message in (
        (image_only_pdf, "require OCR"), (encrypted_pdf, "password protected"), (long_pdf, "50"),
    ):
        response = client.post("/api/analyze", json={"resume_pdf_base64": encode(data), **JOB})
        assert response.status_code == 422
        assert message in response.json()["error"]


def test_requests_larger_than_any_valid_upload_are_refused(client, monkeypatch):
    monkeypatch.setattr(demo, "MAX_REQUEST_BYTES", 1000)
    response = client.post("/api/analyze", json={"resume_text": "x" * 2000, **JOB})
    assert response.status_code == 413


def test_other_websites_cannot_use_the_page(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    response = client.post(
        "/api/analyze", content='{"resume_text": "Jane"}', headers={"content-type": "text/plain"}
    )
    assert response.status_code == 415
    assert client.post(
        "/api/analyze", content="{", headers={"content-type": "application/json"}
    ).status_code == 400


def test_unexpected_errors_reveal_nothing(client, monkeypatch, caplog, capsys):
    async def broken(name, arguments):
        raise RuntimeError(arguments["resume_text"])

    monkeypatch.setattr(demo, "call_tool", broken)
    with caplog.at_level(logging.DEBUG):
        response = client.post("/api/analyze", json={"resume_text": "Private Person", **JOB})
    assert response.status_code == 500
    output = capsys.readouterr()
    assert "Private Person" not in response.text + caplog.text + output.out + output.err


def test_documents_are_never_logged(client, caplog, capsys):
    text = "Private Person\n\nSKILLS\nPython, Zymurgy"
    job = {"job_description": "Requirements:\n- Zymurgical flair", "job_title": "Brewer"}
    with caplog.at_level(logging.INFO):
        assert client.post("/api/analyze", json={"resume_text": text, **job}).is_success
        assert not client.post(
            "/api/analyze", json={"resume_text": text, **job, "job_title": ""}
        ).is_success
    output = capsys.readouterr()
    logged = caplog.text + output.out + output.err
    assert "Private Person" not in logged and "Zymurg" not in logged


def test_the_page_is_only_served_on_this_computer(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(demo.uvicorn, "run", lambda app, **options: calls.append(options))
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "80")
    demo.run(["--port", "9001"])
    assert calls[0]["host"] == "127.0.0.1" and calls[0]["port"] == 9001
    assert "http://127.0.0.1:9001" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        demo.run(["--host", "0.0.0.0"])


def test_check_reports_unexpected_results(monkeypatch, capsys):
    demo.run(["--check"])
    assert "The demo is ready." in capsys.readouterr().out

    async def failing():
        return [(False, "a sample")]

    monkeypatch.setattr(demo, "check_samples", failing)
    with pytest.raises(SystemExit):
        demo.run(["--check"])
    assert "FAIL  a sample" in capsys.readouterr().out
