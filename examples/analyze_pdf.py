"""Analyze a PDF resume through a real MCP connection and print a readable report.

Usage: python examples/analyze_pdf.py RESUME.pdf JOB.txt "Job title"
"""

import asyncio
import sys
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

SERVER = StdioTransport(
    sys.executable, ["-m", "resume_intelligence.server", "--transport", "stdio"],
    env={"LOG_LEVEL": "WARNING"},
)


async def main(resume: str, job: str, title: str) -> None:
    async with Client(SERVER) as client:
        result = await client.call_tool(
            "analyze_resume_file",
            {
                "file_path": str(Path(resume).resolve()),
                "job_description": Path(job).read_text(encoding="utf-8"),
                "job_title": title,
            },
        )
    report = result.structured_content
    print(f"{report['candidate_name'] or 'Unknown candidate'} for {report['job_title']}")
    print(report["summary"]["overview"], "\n")
    for match in report["matches"]:
        print(f"[{match['match_type']}] {match['requirement']}")
        print(f"    {match['explanation']}")
        for trace in match["evidence_traces"][:2]:
            print(f"    > {trace['text']}")
    for warning in report["warnings"]:
        print(f"\nNote: {warning}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    asyncio.run(main(*sys.argv[1:]))
