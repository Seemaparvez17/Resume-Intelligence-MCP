"""Serve the demonstration page on this computer only.

Every analysis goes through the MCP server's own tools, over an in-process MCP connection, so the
page shows exactly what any MCP client would receive. Nothing is written to disk or logged.
"""

import argparse
import asyncio
import json
import logging
import sys
from importlib.resources import files
from typing import Any

import uvicorn
from fastmcp import Client
from fastmcp.exceptions import ToolError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from resume_intelligence.engines.resume_parser import extract_pdf_text_from_bytes
from resume_intelligence.server import MAX_REQUEST_BYTES, InvalidInputError, decode_pdf, mcp

# There is no login, so the page must never be reachable from another computer.
HOST = "127.0.0.1"
DEFAULT_PORT = 8765
_ROOT = files("resume_intelligence.demo")
_PAGE_FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class _BadRequest(Exception):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def load_samples() -> dict[str, Any]:
    """Read the invented resumes and jobs, with their text in place of file names."""
    folder = _ROOT / "samples"
    catalog = json.loads((folder / "catalog.json").read_text(encoding="utf-8"))
    versions = [version for resume in catalog["resumes"] for version in resume["versions"]]
    for entry in [*catalog["resumes"], *versions, *catalog["jobs"]]:
        entry["text"] = (folder / entry.pop("file")).read_text(encoding="utf-8")
    return catalog


async def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call one of the server's tools the way an MCP client does."""
    async with Client(mcp) as client:
        result = await client.call_tool(name, arguments)
    return result.structured_content


async def _read_json(request: Request) -> dict[str, Any]:
    # Other websites cannot send this content type here without permission.
    if request.headers.get("content-type", "").partition(";")[0].strip() != "application/json":
        raise _BadRequest("Send the request as JSON.", 415)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_REQUEST_BYTES:
            raise _BadRequest("The upload is too large. PDFs are limited to 10 MB.", 413)
    try:
        data = json.loads(body)
    except ValueError:
        raise _BadRequest("The request is not valid JSON.", 400) from None
    if not isinstance(data, dict):
        raise _BadRequest("The request is not valid JSON.", 400)
    return data


def _text_field(data: dict[str, Any], key: str) -> str:
    value = data.get(key, "")
    if not isinstance(value, str):
        raise _BadRequest(f"{key} must be text.")
    return value


def _resume_text(data: dict[str, Any], prefix: str) -> str:
    """Return a resume as text, reading it from an uploaded PDF when there is one."""
    encoded = _text_field(data, f"{prefix}_pdf_base64")
    if not encoded:
        return _text_field(data, f"{prefix}_text")
    try:
        return extract_pdf_text_from_bytes(decode_pdf(encoded))
    except InvalidInputError:
        raise
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc


def _job(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_description": _text_field(data, "job_description"),
        "job_title": _text_field(data, "job_title"),
        "company": _text_field(data, "company") or None,
    }


async def _analyze(data: dict[str, Any]) -> dict[str, Any]:
    text = await asyncio.to_thread(_resume_text, data, "resume")
    report = await call_tool("analyze_resume", {"resume_text": text, **_job(data)})
    return {"report": report, "resume_text": text}


async def _compare(data: dict[str, Any]) -> dict[str, Any]:
    original = await asyncio.to_thread(_resume_text, data, "resume")
    tailored = await asyncio.to_thread(_resume_text, data, "tailored")
    report = await call_tool(
        "compare_resume_versions",
        {"original_resume_text": original, "tailored_resume_text": tailored, **_job(data)},
    )
    return {"report": report, "tailored_text": tailored}


def _endpoint(handler: Any) -> Any:
    async def respond(request: Request) -> Response:
        try:
            result = await handler(await _read_json(request))
        except _BadRequest as exc:
            return JSONResponse({"error": str(exc)}, exc.status, _HEADERS)
        except ToolError as exc:
            # The server words these for the person who supplied the input.
            return JSONResponse({"error": str(exc)}, 422, _HEADERS)
        except Exception:
            # Say nothing about the cause: it could quote the resume.
            message = "The analysis failed unexpectedly. Try again, or use another document."
            return JSONResponse({"error": message}, 500, _HEADERS)
        return JSONResponse(result, headers=_HEADERS)

    return respond


async def _page(request: Request) -> Response:
    name, media_type = _PAGE_FILES[request.url.path]
    content = (_ROOT / "static" / name).read_text(encoding="utf-8")
    return Response(content, media_type=media_type, headers=_HEADERS)


async def _samples(request: Request) -> Response:
    return JSONResponse(load_samples(), headers=_HEADERS)


def create_app() -> Starlette:
    """Build the demonstration app."""
    return Starlette(
        routes=[
            *(Route(path, _page) for path in _PAGE_FILES),
            Route("/api/samples", _samples),
            Route("/api/analyze", _endpoint(_analyze), methods=["POST"]),
            Route("/api/compare", _endpoint(_compare), methods=["POST"]),
        ],
        # Refusing other host names keeps websites from reaching this page through DNS tricks.
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])],
    )


async def check_samples() -> list[tuple[bool, str]]:
    """Run every sample through the tools and compare the results with what is expected."""
    samples = load_samples()
    jobs = {job["id"]: job for job in samples["jobs"]}
    results = []
    for resume in samples["resumes"]:
        job = jobs[resume["suggested_job"]]
        target = {"job_description": job["text"], "job_title": job["title"]}
        report = await call_tool("analyze_resume", {"resume_text": resume["text"], **target})
        counts = {key: report["summary"]["overall"][key] for key in resume["expected_counts"]}
        summary = (
            f"{counts['direct']} shown, {counts['semantic']} related, {counts['partial']} "
            f"partly shown, {counts['no_evidence']} not shown"
        )
        results.append(
            (counts == resume["expected_counts"], f"{resume['name']} for {job['title']}: {summary}")
        )
        for version in resume["versions"]:
            report = await call_tool(
                "compare_resume_versions",
                {
                    "original_resume_text": resume["text"],
                    "tailored_resume_text": version["text"], **target,
                },
            )
            verdict = report["comparison_summary"]["verdict"]
            results.append(
                (
                    verdict == version["expected_verdict"],
                    f"{resume['name']}, version \"{version['label']}\": "
                    f"{verdict.replace('_', ' ')}",
                )
            )
    return results


def run(argv: list[str] | None = None) -> None:
    """Start the demonstration page, or check that the samples give the expected results."""
    parser = argparse.ArgumentParser(
        prog="resume-intelligence-demo",
        description="Demonstrate evidence-based resume analysis in a browser on this computer.",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="port (default: 8765)")
    parser.add_argument(
        "--check", action="store_true", help="run the samples, print the results, and exit"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

    if args.check:
        results = asyncio.run(check_samples())
        for passed, line in results:
            print(f"{'ok  ' if passed else 'FAIL'}  {line}")
        if not all(passed for passed, _ in results):
            sys.exit("Some samples did not give the expected result.")
        print("The demo is ready.")
        return
    print(f"Open http://{HOST}:{args.port} in a browser. Press Ctrl+C to stop.", flush=True)
    uvicorn.run(create_app(), host=HOST, port=args.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    run()
