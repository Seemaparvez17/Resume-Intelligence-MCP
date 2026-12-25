"""Compare language models on evidence quality, reliability, latency, and cost.

Usage: python benchmarks/compare_models.py [openai:MODEL gemini:MODEL ...] [--runs 3]

With no models, only the rules are measured. Keys are read from the environment. The resumes in
cases.json are invented, and their labels were written by hand before any model was run.
"""

import argparse
import asyncio
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from resume_intelligence.engines.audit_engine import generate_audit_report
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.engines.resume_parser import parse_resume_text
from resume_intelligence.llm.providers import LLMClient, ProviderError, load_config
from resume_intelligence.llm.reviewer import ReviewStats, review_matches
from resume_intelligence.models.evidence import EvidenceMatch, MatchType

CASES = Path(__file__).parent / "cases.json"
# US dollars per million input and output tokens, from each provider's pricing page on
# 2026-12-25. Check them again before relying on the cost column.
PRICES = {
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-6-luna": (0.10, 0.50),
    "gemini-3.8-flash": (0.75, 3.75),  # Doubles on 2027-01-01.
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "openai/gpt-oss-20b": (0.17, 0.36),
    "openai/gpt-oss-120b": (0.33, 0.71),
}


def load_cases() -> list[dict[str, Any]]:
    """Read the labelled resume and job pairs."""
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    for case in cases:
        case["resume"] = "\n".join(case["resume"])
        listed = "\n".join(f"- {item['text']}" for item in case["requirements"])
        case["job"] = f"Requirements:\n{listed}\n"
    return cases


def score(case: dict[str, Any], matches: list[EvidenceMatch]) -> dict[str, int]:
    """Count evidence that was found, missed, or claimed where there is none."""
    counts = {"found": 0, "missed": 0, "false": 0, "correctly_none": 0}
    results = {match.requirement: match for match in matches}
    for item in case["requirements"]:
        match = results[item["text"]]
        if item["evidence"]:
            quoted = any(part in text for part in item["evidence"] for text in match.evidence)
            counts["found" if quoted else "missed"] += 1
        else:
            nothing = match.match_type == MatchType.NO_EVIDENCE
            counts["correctly_none" if nothing else "false"] += 1
    return counts


async def run_case(case: dict[str, Any], client: LLMClient | None) -> dict[str, Any]:
    """Analyze one pair, timing every step."""
    started = time.perf_counter()
    resume = parse_resume_text(case["resume"])
    parsed = time.perf_counter()
    job = extract_requirements(case["job"], case["title"], None)
    extracted = time.perf_counter()
    report = generate_audit_report(resume, case["title"], job.requirements)
    ruled = time.perf_counter()
    result: dict[str, Any] = {
        "parse_ms": (parsed - started) * 1000,
        "extract_ms": (extracted - parsed) * 1000,
        "rules_ms": (ruled - extracted) * 1000,
        "error": None,
    }
    matches = {match.requirement_id: match for match in report.matches}
    stats = ReviewStats()
    if client is not None:
        try:
            async for match in review_matches(client, resume, report.matches, stats):
                matches[match.requirement_id] = match
        except ProviderError as exc:
            result["error"] = str(exc)
        final = list(matches.values())
        generate_audit_report(resume, case["title"], [], matches=final)
    result.update(score(case, list(matches.values())))
    result["total_ms"] = (time.perf_counter() - started) * 1000
    result["stats"] = stats
    return result


def percentile(values: list[float], share: float) -> float:
    """Return the value that the given share of the measurements does not exceed."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * share) - 1)]


def summarize(name: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine the results of one model."""
    def total(key: str) -> int:
        return sum(result[key] for result in results)

    stats = [result["stats"] for result in results]
    answered = [result["total_ms"] for result in results if not result["error"]]
    asked = sum(item.asked for item in stats)
    first = [item.first_answer_ms for item in stats if item.first_answer_ms is not None]
    price = PRICES.get(name.partition(":")[2])
    cost = None
    if price:
        tokens_in = statistics.mean(item.usage.input_tokens for item in stats)
        tokens_out = statistics.mean(item.usage.output_tokens for item in stats)
        cost = (tokens_in * price[0] + tokens_out * price[1]) / 1000  # Per 1,000 analyses.
    return {
        "model": name,
        "evidence_found": f"{total('found')}/{total('found') + total('missed')}",
        "false_evidence": f"{total('false')}/{total('false') + total('correctly_none')}",
        "failed_requests": f"{sum(bool(result['error']) for result in results)}/{len(results)}",
        "requirements_answered": f"{sum(item.answered for item in stats)}/{asked}",
        "rejected_answers": sum(item.rejected for item in stats),
        "first_answer_ms_median": round(statistics.median(first)) if first else None,
        "total_ms_median": round(statistics.median(answered)) if answered else None,
        "total_ms_p95": round(percentile(answered, 0.95)) if answered else None,
        "usd_per_1000": round(cost, 3) if cost is not None else None,
        "errors": sorted({result["error"] for result in results if result["error"]}),
        "steps_ms_median": {
            key: round(statistics.median(result[f"{key}_ms"] for result in results), 1)
            for key in ("parse", "extract", "rules")
        },
    }


async def measure(
    name: str | None, cases: list[dict[str, Any]], runs: int, pause: float = 0
) -> dict[str, Any]:
    """Run every pair, one at a time so that requests do not slow each other down."""
    client = None
    if name is not None:
        provider, _, model = name.partition(":")
        config = load_config(
            {**os.environ, "RESUME_LLM_PROVIDER": provider, "RESUME_LLM_MODEL": model}
        )
        client = LLMClient(config)
    try:
        results = []
        for case in cases * runs:
            if results:
                await asyncio.sleep(pause)  # Between pairs, so it is not part of any timing.
            results.append(await run_case(case, client))
    finally:
        if client is not None:
            await client.aclose()
    return summarize(name or "rules only", results)


async def main(names: list[str], runs: int, pause: float = 0) -> list[dict[str, Any]]:
    cases = load_cases()
    await measure(None, cases[:1], 1)  # Fill the pattern caches before timing anything.
    summaries = [await measure(None, cases, runs)]
    # Different providers do not compete with each other, so they can run side by side.
    summaries += await asyncio.gather(*(measure(name, cases, runs, pause) for name in names))
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("models", nargs="*", metavar="PROVIDER:MODEL")
    parser.add_argument("--runs", type=int, default=3, help="times to run each pair (default: 3)")
    parser.add_argument(
        "--pause", type=float, default=0,
        help="seconds between requests, to stay within a free plan's limits (default: 0)",
    )
    options = parser.parse_args()
    try:
        output = asyncio.run(main(options.models, options.runs, options.pause))
    except ProviderError as problem:
        sys.exit(str(problem))
    print(json.dumps(output, indent=2))
