"""End-to-end tests that start the installed server and talk to it over MCP."""

import asyncio
import base64
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

from resume_intelligence.server import MAX_PDF_BYTES

ROOT = Path(__file__).parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "resumes"
SERVER = [sys.executable, "-m", "resume_intelligence.server"]
HOSTED_TOOLS = {
    "analyze_resume", "analyze_resume_pdf", "compare_resume_versions", "analyze_structured_resume",
    "check_missing_skills",
}
RESUME = "Jane Doe\n\nSKILLS\nPython\n\nPROJECTS\nReport Bot\n- Wrote Python scripts with Docker\n"


def server_env(**extra: str) -> dict[str, str]:
    path = os.pathsep.join([str(ROOT / "src"), os.environ.get("PYTHONPATH", "")])
    kept = {k: v for k, v in os.environ.items() if k not in {"PORT", "HOST", "MCP_TRANSPORT"}}
    return {**kept, "PYTHONPATH": path, "NO_PROXY": "127.0.0.1", **extra}


@pytest.fixture(scope="module")
def http_url():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        SERVER, env=server_env(PORT=str(port), HOST="127.0.0.1"),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(150):
            if process.poll() is not None:
                pytest.fail("The HTTP server exited during startup.")
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.2)
        else:
            pytest.fail("The HTTP server did not start.")
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture(params=["http", "stdio"])
def connect(request, monkeypatch):
    """Return a function that opens a client on each supported transport."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    if request.param == "http":
        url = request.getfixturevalue("http_url")
        return lambda: Client(url, timeout=30)
    return lambda: Client(
        StdioTransport(SERVER[0], [*SERVER[1:], "--transport", "stdio"], env=server_env()),
        timeout=30,
    )


def call(connect, name: str, **arguments):
    async def run():
        async with connect() as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(run()).structured_content


def encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_every_tool_is_described(connect):
    async def run():
        async with connect() as client:
            return await client.list_tools()

    tools = {tool.name: tool for tool in asyncio.run(run())}
    assert HOSTED_TOOLS <= tools.keys()
    for tool in tools.values():
        assert tool.description
        if tool.name == "check_missing_skills":
            assert set(tool.inputSchema["required"]) == {"resume_text", "missing_skills"}
            assert "results" in tool.outputSchema["properties"]
            assert "$ref" not in str(tool.inputSchema) + str(tool.outputSchema)
        else:
            assert {"job_description", "job_title"} <= set(tool.inputSchema["required"])
            assert "matches" in tool.outputSchema["properties"]
        for name, schema in tool.inputSchema["properties"].items():
            assert schema.get("description") or name == "resume_data"


def test_pdf_upload_returns_a_complete_report(connect, classic_pdf, platform_job):
    report = call(
        connect, "analyze_resume_pdf", resume_pdf_base64=encode(classic_pdf),
        job_description=platform_job, job_title="Senior ML Engineer", company="Fourth Coffee",
    )

    assert report["candidate_name"] == "Priya Raman"
    assert report["company"] == "Fourth Coffee"
    assert report["summary"]["required"]["total"] == 9
    assert report["summary"]["overall"]["total"] == len(report["matches"])
    assert len(report["candidate_profile"]["projects"]) == 3
    results = {match["requirement"]: match["match_type"] for match in report["matches"]}
    assert results["Experience with K8s and Docker in production"] == "direct"
    assert results["Experience with Kafka and Spark"] == "partial"
    assert results["Working knowledge of relational databases"] == "semantic"
    assert results["Must be authorized to work in the United States"] == "no_evidence"
    assert report["missing_evidence"] == report["genuinely_missing"]


def test_results_are_repeatable(connect, classic_pdf, platform_job):
    arguments = {
        "resume_pdf_base64": encode(classic_pdf), "job_description": platform_job,
        "job_title": "Engineer",
    }
    assert call(connect, "analyze_resume_pdf", **arguments) == call(
        connect, "analyze_resume_pdf", **arguments
    )


def test_wrapped_base64_and_data_urls_are_accepted(connect, classic_pdf):
    wrapped = "data:application/pdf;base64," + base64.encodebytes(classic_pdf).decode("ascii")
    report = call(
        connect, "analyze_resume_pdf", resume_pdf_base64=wrapped,
        job_description="Requirements:\n- Python", job_title="Engineer",
    )
    assert report["matches"][0]["match_type"] == "direct"


def test_large_pdf_within_the_limit_is_accepted(connect, classic_pdf):
    """The MCP library refuses HTTP requests over 4 MB unless it is configured."""
    padded = classic_pdf + b"\n" * (MAX_PDF_BYTES - len(classic_pdf))
    report = call(
        connect, "analyze_resume_pdf", resume_pdf_base64=encode(padded),
        job_description="Requirements:\n- Python", job_title="Engineer",
    )
    assert report["candidate_name"] == "Priya Raman"


@pytest.mark.parametrize(
    ("upload", "message"),
    [
        ("", "uploaded PDF is empty"),
        ("not base64!", "valid standard base64"),
        (encode(b"plain text"), "PDF header"),
        (encode(b"%PDF-1.7 broken"), "damaged or incomplete"),
        (encode(b"%PDF-1.7" + b"0" * MAX_PDF_BYTES), "10 MB limit"),
    ],
    ids=["empty", "base64", "not-pdf", "corrupt", "oversized"],
)
def test_bad_uploads_are_explained(connect, upload, message):
    with pytest.raises(ToolError, match=message):
        call(
            connect, "analyze_resume_pdf", resume_pdf_base64=upload,
            job_description="Requirements:\n- Python", job_title="Engineer",
        )


def test_scanned_and_encrypted_uploads_are_explained(connect, image_only_pdf, encrypted_pdf):
    for data, message in ((image_only_pdf, "require OCR"), (encrypted_pdf, "password protected")):
        with pytest.raises(ToolError, match=message):
            call(
                connect, "analyze_resume_pdf", resume_pdf_base64=encode(data),
                job_description="Requirements:\n- Python", job_title="Engineer",
            )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"resume_text": "  "}, "resume text is empty"),
        ({"job_description": ""}, "job description is empty"),
        ({"job_title": " "}, "job title is empty"),
        ({"job_description": "We make tea."}, "No job requirements"),
        ({"resume_text": "x" * 200_001}, "the limit is 200,000"),
    ],
)
def test_bad_text_input_is_explained(connect, changes, message):
    arguments = {
        "resume_text": RESUME, "job_description": "Requirements:\n- Python",
        "job_title": "Engineer", **changes,
    }
    with pytest.raises(ToolError, match=message):
        call(connect, "analyze_resume", **arguments)


def test_comparison_reports_added_and_removed_evidence(connect):
    report = call(
        connect, "compare_resume_versions",
        original_resume_text=RESUME,
        tailored_resume_text=RESUME.replace("with Docker", "with Kafka"),
        job_description="Requirements:\n- Experience with Docker\n- Experience with Kafka",
        job_title="Engineer",
    )

    docker, kafka = report["comparisons"]
    assert docker["omitted_evidence"] == ["Wrote Python scripts with Docker"]
    assert kafka["newly_surfaced_evidence"] == ["Wrote Python scripts with Kafka"]
    assert any("Confirm that it is accurate" in item for item in report["recommendations"])


def test_structured_resume_reports_ignored_fields(connect):
    report = call(
        connect, "analyze_structured_resume",
        resume_data={
            "name": "Jane Doe", "skills": [{"name": "Python", "level": 5}], "experience": [],
        },
        job_description="Requirements:\n- Python", job_title="Engineer",
    )
    assert "skills.level, experience" in report["warnings"][0]


def test_missing_skills_are_checked_against_the_resume(connect):
    arguments = {
        "resume_text": RESUME, "missing_skills": ["Containers", "Office automation", "Kubernetes"],
        "job_description": "Requirements:\n- Experience with containers",
    }
    report = call(connect, "check_missing_skills", **arguments)
    assert report["safe_to_add"] == ["Containers"]
    assert report["leave_out"] == ["Office automation", "Kubernetes"]
    assert report["results"][0]["job_context"] == "Experience with containers"

    quote = "Wrote Python scripts with Docker"
    report = call(connect, "check_missing_skills", **arguments, proposed_evidence=[
        {"skill": "Office automation", "quote": quote}, {"skill": "Kubernetes", "quote": quote},
    ])
    assert report["ask_candidate"] == ["Office automation"]
    assert report["leave_out"] == ["Kubernetes"]
    assert len(report["rejected_quotes"]) == 1


def test_missing_skills_need_at_least_one_skill(connect):
    with pytest.raises(ToolError, match="missing_skills is empty"):
        call(connect, "check_missing_skills", resume_text=RESUME, missing_skills=[" "])


def test_invalid_structured_resume_is_explained(connect):
    with pytest.raises(ToolError, match=re.escape("projects.0.title: Field required")):
        call(
            connect, "analyze_structured_resume", resume_data={"projects": [{}]},
            job_description="Requirements:\n- Python", job_title="Engineer",
        )


def test_local_files_are_only_available_over_stdio(request, connect, platform_job):
    arguments = {"job_description": platform_job, "job_title": "Engineer"}
    path = str(FIXTURES / "two_column.pdf")
    if "http" in request.node.name:
        with pytest.raises(ToolError, match="Unknown tool"):
            call(connect, "analyze_resume_file", file_path=path, **arguments)
        return

    report = call(connect, "analyze_resume_file", file_path=path, **arguments)
    assert report["candidate_name"] == "José García-López"
    for bad_path, message in ((str(ROOT / "README.md"), "Only PDF"), ("/no/such.pdf", "No file")):
        with pytest.raises(ToolError, match=message):
            call(connect, "analyze_resume_file", file_path=bad_path, **arguments)
