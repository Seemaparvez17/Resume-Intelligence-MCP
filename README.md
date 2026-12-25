
# Resume Intelligence MCP

An evidence-aware Model Context Protocol (MCP) server that evaluates resumes against job descriptions, compares original and AI-tailored resumes, and identifies overlooked qualifications.

Rather than relying exclusively on keyword matching, Resume Intelligence MCP examines evidence across candidate skills, projects, work experience, publications, and education.

## Why This Project?

Traditional resume matching tools can overlook relevant qualifications when candidates describe their experience using different terminology.

For example:

- A job requests Agentic AI experience.
- A resume describes a multi-agent security system.
- A keyword-only matcher may report a missing qualification.
- Resume Intelligence MCP can identify potentially related evidence.

The goal is to distinguish missing evidence from terminology mismatches while keeping recommendations grounded in the supplied resume.

## Features

- **PDF and text resumes:** Reads selectable-text PDFs, including two-column layouts, right-aligned dates, and sentences wrapped across lines.
- **Structured candidate profile:** Separates each position, project, publication, degree, certification, and leadership role. Text from unrecognized sections is kept, searched, and reported.
- **Real-world job descriptions:** Handles many heading styles, missing bullets, nested lists, and descriptions pasted as one paragraph. Skips benefits and company boilerplate.
- **Evidence-aware matching:** Checks each named skill, degree, and number of years separately. Understands "A, B, or C" as alternatives and "A and B" as both required.
- **Evidence traceability:** Every match cites verbatim resume text and the position, project, or publication it came from.
- **Original vs. tailored comparison:** Lists evidence that tailoring added or removed for each requirement.
- **Honest results:** Missing evidence is never reported as proof that a skill is missing.

### How requirements are classified

| Result | Meaning |
| --- | --- |
| `direct` | Every part of the requirement is shown in work, a project, or a publication (or listed as a degree or certification, when that is what was asked). |
| `semantic` | Related evidence suggests the qualification without naming it, such as PostgreSQL for "relational databases". |
| `partial` | Only some parts are shown, or a skill is listed but never demonstrated. `missing_terms` names what is not shown. |
| `no_evidence` | Nothing in the resume supports it. Ask the candidate before treating it as a gap. |

`confidence` is a fixed heuristic, not a probability: at most 0.85 for direct, 0.50 for semantic, and up to 0.45 for partial matches.

## Architecture

```text
MCP Client
    |
    v
FastMCP Server
    |
    +-- analyze_resume
    +-- analyze_resume_pdf
    +-- analyze_resume_file (stdio only)
    +-- compare_resume_versions
    +-- analyze_structured_resume
    |
    v
Resume Intelligence Engine
    |
    +-- PDF Text Reader
    +-- Resume Parser
    +-- Requirement Extractor
    +-- Evidence Matcher
    +-- Resume Comparator
    +-- Audit Engine
    |
    v
Structured Audit Report
```

## Technology Stack

- Python 3.11+
- FastMCP
- Pydantic
- PyMuPDF
- pytest
- pytest-cov
- Ruff
- GitHub Actions

## Installation

Clone the repository:

```bash
git clone https://github.com/Seemaparvez17/Resume-Intelligence-MCP.git
cd Resume-Intelligence-MCP
```

Create and activate a virtual environment:

```bash
python -m venv .venv
```

macOS / Linux:

```bash
source .venv/bin/activate
```

Windows:

```powershell
.venv\Scripts\activate
```

Install the project and development dependencies:

```bash
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Check the installation by analyzing a sample resume through a real MCP connection:

```bash
python examples/analyze_pdf.py tests/fixtures/resumes/classic_two_page.pdf tests/fixtures/jobs/ml_platform_engineer.txt "Senior ML Engineer"
```

## Run the MCP Server

### With a desktop MCP client (stdio)

The client starts the server itself. Add this to the client's MCP configuration, for example `claude_desktop_config.json`, using the full path of your virtual environment:

```json
{
  "mcpServers": {
    "resume-intelligence": {
      "command": "/full/path/to/Resume-Intelligence-MCP/.venv/bin/resume-intelligence-mcp",
      "args": ["--transport", "stdio"]
    }
  }
}
```

On Windows the command is `C:\\full\\path\\to\\Resume-Intelligence-MCP\\.venv\\Scripts\\resume-intelligence-mcp.exe`.

Restart the client, then ask something like: "Analyze /Users/me/resume.pdf against this job description for the Data Engineer role: ..."

### Over HTTP

```bash
resume-intelligence-mcp
```

The server listens at `http://127.0.0.1:8000/mcp`. `python -m resume_intelligence.server` does the same.

| Option | Environment variable | Default |
| --- | --- | --- |
| `--transport` | `MCP_TRANSPORT` | `http` |
| `--host` | `HOST` | `127.0.0.1`, or `0.0.0.0` when `PORT` is set |
| `--port` | `PORT` | `8000` |
| | `LOG_LEVEL` | `INFO` |

Hosting platforms that set `PORT` need no other configuration. **The HTTP server has no authentication**, so anyone who can reach it can use it. Logs never contain resume or job text.

## Available MCP Tools

Every tool also takes `job_description` (full text), `job_title`, and optionally `company`.

| Tool | Resume input | Use it when |
| --- | --- | --- |
| `analyze_resume` | `resume_text` | The resume is available as text. |
| `analyze_resume_file` | `file_path` | The PDF is on the same computer as the server. Only offered over stdio. |
| `analyze_resume_pdf` | `resume_pdf_base64` | A program uploads the PDF as standard base64. |
| `compare_resume_versions` | `original_resume_text`, `tailored_resume_text` | Checking what tailoring changed. |
| `analyze_structured_resume` | `resume_data` | Another application already parsed the resume. |

PDFs are limited to 10 MB and 50 pages, resume text to 200,000 characters, and job descriptions to 100,000 characters.

### Report fields

| Field | Content |
| --- | --- |
| `summary` | A one-sentence overview and counts for required, preferred, and responsibility items. |
| `matches` | One result per requirement: `match_type`, `explanation`, `confidence`, `matched_terms`, `missing_terms`, and `evidence_traces`. |
| `comparisons` | For `compare_resume_versions`: both matches, `newly_surfaced_evidence`, and `omitted_evidence`. |
| `missing_evidence` | Requirements without evidence. `genuinely_missing` repeats this list for older clients. |
| `overlooked_evidence` | Requirements with partial evidence. |
| `recommendations` | Suggested next steps. |
| `warnings` | Anything that may make the analysis incomplete, such as a skipped section. |
| `candidate_profile` | What was read from the resume, so that it can be checked. |

## Example Resume Input

```text
Jane Doe

Summary:
Computer Science researcher focused on AI security.

Skills:
Python, PyTorch, Machine Learning

Projects:
Multi-Agent Security System
Developed a multi-agent system for security alert analysis.
```

## Example Job Description

```text
AI Engineer Intern

Requirements:
- Experience with Python
- Experience with Machine Learning
- Experience with Kubernetes

Preferred Qualifications:
- Experience with Agentic AI
- Experience with LLM applications
```

## Example Result

For "Experience with Kafka and Spark" against the sample resume:

```json
{
  "requirement": "Experience with Kafka and Spark",
  "match_type": "partial",
  "confidence": 0.28,
  "matched_terms": ["Spark"],
  "missing_terms": ["Kafka"],
  "explanation": "The resume supports only part of this requirement. Kafka: no evidence found. Spark: shown in Machine Learning Engineer, Northwind Analytics.",
  "evidence_traces": [
    {
      "text": "Designed Python ETL pipelines in Apache Spark and Airflow to assemble training data from four source systems.",
      "source_section": "work_experience",
      "source_title": "Machine Learning Engineer, Northwind Analytics",
      "strength": "demonstrated"
    }
  ]
}
```

(Shortened: the report also cites the skills list.)

## Run Tests

Run the complete test suite:

```bash
pytest
```

Run with coverage:

```bash
pytest --cov --cov-report=term-missing
```

Run lint checks:

```bash
ruff check .
```

The repository also includes GitHub Actions CI for automated testing and lint checks.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| "No selectable text found" | The PDF is a scan. Export it again from the original document, or run OCR first. |
| "damaged or unsupported font encoding" | Export the PDF again, or paste the resume as text. |
| "No job requirements or responsibilities could be extracted" | Paste the full description, or add a `Requirements:` heading. |
| A warning says a section was not analyzed | Rename that heading to `Requirements` or `Preferred Qualifications`. |
| Skills are only `partial` | They appear only in a skills list. Describe where they were used. |
| A position or project looks wrong | Check `candidate_profile`. Clear headings and one date range per position help most. |
| The desktop client shows no tools | Use the full path to the command, include `--transport stdio`, and restart the client. |
| `analyze_resume_file` is missing | It is only offered over stdio, never over HTTP. |
| "address already in use" | Choose another port with `--port 8001`. |

## Current Limitations

This is an MVP, not a hiring decision system.

- English resumes and job descriptions only. Scanned PDFs need OCR first.
- Resume structure is found with rules. Unusual layouts, tables, and graphics can still be misread, so check `candidate_profile`.
- A project's `technologies` come from a labelled list when there is one, and otherwise from known tool names in its text. Specialized tools outside the vocabulary are not listed there, though their text is still searched.
- Related skills come from a hand-written vocabulary focused on software, data, and AI. Other professions rely more on exact wording and will see more `partial` and `no_evidence` results.
- Requirements described entirely in different words may be reported without evidence.
- Years of experience count whole positions that mention the skill, which can overstate how long it was used.
- Confidence scores are heuristic and are not calibrated probabilities.
- Original and tailored resumes are compared by exact statement, so a reworded bullet appears as both added and omitted.
- The HTTP server has no authentication or rate limiting. Do not expose it publicly with real resumes.
- PyMuPDF is licensed under the AGPL (or commercially). Review its terms before distributing or hosting this project commercially.

Absence of evidence in a supplied resume does not prove that a candidate lacks a qualification.

## Roadmap

### Completed

- [x] Structured resume and job models
- [x] Resume text and PDF parsing
- [x] Job requirement extraction
- [x] Evidence-aware matching
- [x] Original and tailored resume comparison
- [x] Requirement-specific evidence comparison
- [x] Structured evidence traceability
- [x] Evidence-aware audit engine
- [x] FastMCP server and tools
- [x] MCP protocol integration tests
- [x] Automated tests and GitHub Actions CI
- [x] CLI launch entry point
- [x] Layout-aware PDF parsing
- [x] Degree and years-of-experience checks

### Future Enhancements

- [ ] Improved semantic matching using embeddings
- [ ] OCR for scanned resumes
- [ ] Semantic equivalence for original vs. tailored resume comparison
- [ ] Tsenta integration through an authorized API
- [ ] Authentication for hosted deployments

## Project Structure

```text
Resume-Intelligence-MCP/
|
+-- .github/
|   +-- workflows/
|       +-- ci.yml
|
+-- examples/
|   +-- analyze_pdf.py
|
+-- src/
|   +-- resume_intelligence/
|       +-- engines/
|       |   +-- audit_engine.py
|       |   +-- dates.py
|       |   +-- evidence_matcher.py
|       |   +-- pdf_text.py
|       |   +-- qualifications.py
|       |   +-- requirement_extractor.py
|       |   +-- resume_comparator.py
|       |   +-- resume_parser.py
|       |   +-- resume_sections.py
|       |   +-- taxonomy.py
|       |
|       +-- models/
|       |   +-- evidence.py
|       |   +-- job.py
|       |   +-- resume.py
|       |
|       +-- server.py
|
+-- tests/
|
+-- LICENSE
+-- README.md
```

## License

This project is licensed under the MIT License.
