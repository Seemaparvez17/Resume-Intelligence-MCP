"""Serve the demonstration page on this computer only.

Every analysis goes through the MCP server's own tools, over an in-process MCP connection, so the
page shows exactly what any MCP client would receive. Nothing is written to disk or logged.
If a language model provider was chosen, it then reviews what the rules left open.
"""

import argparse
import asyncio
import json
import logging
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.resources import files
from typing import Any

import uvicorn
from fastmcp import Client
from fastmcp.exceptions import ToolError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from resume_intelligence.engines.audit_engine import generate_audit_report
from resume_intelligence.engines.resume_parser import extract_pdf_text_from_bytes
from resume_intelligence.llm.providers import LLMClient, LLMConfig, ProviderError, load_config
from resume_intelligence.llm.reviewer import ReviewStats, review_matches
from resume_intelligence.models.evidence import AuditReport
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
    started = time.perf_counter()
    text = await asyncio.to_thread(_resume_text, data, "resume")
    read = time.perf_counter()
    report = await call_tool("analyze_resume", {"resume_text": text, **_job(data)})
    timing = {
        "read_ms": round((read - started) * 1000, 1),
        "rules_ms": round((time.perf_counter() - read) * 1000, 1),
    }
    return {"report": report, "resume_text": text, "timing": timing}


async def _review(client: LLMClient, report: AuditReport) -> AsyncIterator[dict[str, Any]]:
    """Yield results the model strengthens as they arrive, then the updated report."""
    stats = ReviewStats()
    matches = {match.requirement_id: match for match in report.matches}
    problem = None
    try:
        async for match in review_matches(client, report.candidate_profile, report.matches, stats):
            matches[match.requirement_id] = match
            yield {"match": match.model_dump(mode="json")}
    except ProviderError as exc:
        problem = str(exc)
    except Exception:
        problem = "The language model review failed unexpectedly."
    updated = generate_audit_report(
        resume=report.candidate_profile, job_title=report.job_title, company=report.company,
        requirements=[], matches=list(matches.values()),
    )
    updated.warnings = report.warnings
    yield {
        "report": updated.model_dump(mode="json"),
        "error": problem,
        "timing": {
            "asked": stats.asked,
            "accepted": stats.accepted,
            "rejected": stats.rejected,
            "first_answer_ms": stats.first_answer_ms and round(stats.first_answer_ms, 1),
            "model_ms": round(stats.model_ms, 1),
            "validation_ms": round(stats.validation_ms, 1),
        },
    }


def _review_endpoint(client: LLMClient) -> Any:
    async def prepare(data: dict[str, Any]) -> AuditReport:
        arguments = {"resume_text": _text_field(data, "resume_text"), **_job(data)}
        return AuditReport.model_validate(await call_tool("analyze_resume", arguments))

    async def lines(report: AuditReport) -> AsyncIterator[str]:
        async for event in _review(client, report):
            yield json.dumps(event) + "\n"

    def respond(report: AuditReport) -> Response:
        return StreamingResponse(
            lines(report), media_type="application/x-ndjson", headers=_HEADERS
        )

    return _endpoint(prepare, respond)


async def _compare(data: dict[str, Any]) -> dict[str, Any]:
    original = await asyncio.to_thread(_resume_text, data, "resume")
    tailored = await asyncio.to_thread(_resume_text, data, "tailored")
    report = await call_tool(
        "compare_resume_versions",
        {"original_resume_text": original, "tailored_resume_text": tailored, **_job(data)},
    )
    return {"report": report, "tailored_text": tailored}


def _respond_json(result: dict[str, Any]) -> Response:
    return JSONResponse(result, headers=_HEADERS)


def _endpoint(handler: Any, build_response: Any = _respond_json) -> Any:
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
        return build_response(result)

    return respond


async def _page(request: Request) -> Response:
    name, media_type = _PAGE_FILES[request.url.path]
    content = (_ROOT / "static" / name).read_text(encoding="utf-8")
    return Response(content, media_type=media_type, headers=_HEADERS)


def _samples(client: LLMClient | None) -> Any:
    model = None
    if client is not None:
        provider = client.config.provider
        model = {
            "provider": provider.label, "name": client.config.model, "local": provider.local
        }

    async def respond(request: Request) -> Response:
        return JSONResponse({**load_samples(), "model": model}, headers=_HEADERS)

    return respond


def create_app(client: LLMClient | None = None) -> Starlette:
    """Build the demonstration app, with a model review only when a client is given."""
    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        yield
        if client is not None:
            await client.aclose()

    review = (
        [Route("/api/review", _review_endpoint(client), methods=["POST"])] if client else []
    )
    return Starlette(
        routes=[
            *(Route(path, _page) for path in _PAGE_FILES),
            Route("/api/samples", _samples(client)),
            Route("/api/analyze", _endpoint(_analyze), methods=["POST"]),
            Route("/api/compare", _endpoint(_compare), methods=["POST"]),
            *review,
        ],
        lifespan=lifespan,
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
    try:
        config: LLMConfig | None = load_config()
    except ProviderError as exc:
        parser.error(str(exc))
    if config is None:
        print("No language model is configured. Everything runs on this computer.")
    elif config.provider.local:
        print(f"{config.model} on {config.provider.label} reviews what the rules leave open.")
    else:
        print(
            f"Resume statements will be sent to {config.provider.label} ({config.model}). "
            "Unset RESUME_LLM_PROVIDER to keep everything on this computer."
        )
    client = LLMClient(config) if config else None
    print(f"Open http://{HOST}:{args.port} in a browser. Press Ctrl+C to stop.", flush=True)
    app = create_app(client)
    uvicorn.run(app, host=HOST, port=args.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    run()
