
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

- **Evidence-aware job matching:** Compare candidate evidence against individual job requirements.
- **Resume parsing:** Extract structured information from resume text and selectable-text PDFs.
- **Job requirement extraction:** Identify required qualifications, preferred qualifications, and responsibilities.
- **Original vs. tailored comparison:** Identify newly surfaced and omitted evidence for individual requirements.
- **Overlooked qualification detection:** Identify partial and conceptually related evidence.
- **Evidence traceability:** Return supporting text, source sections, match classifications, and explanations.
- **Explainable results:** Provide heuristic confidence scores and actionable recommendations.
- **MCP integration:** Expose analysis capabilities through FastMCP tools.

## Architecture

```text
MCP Client
    |
    v
FastMCP Server
    |
    +-- analyze_resume
    +-- compare_resume_versions
    +-- analyze_structured_resume
    |
    v
Resume Intelligence Engine
    |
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

## Run the MCP Server

Start the server:

```bash
resume-intelligence-mcp
```

Alternatively:

```bash
python -m resume_intelligence.server
```

The server uses FastMCP's default transport configuration. For local MCP clients, configure the server using the appropriate stdio launch command.

## Available MCP Tools

### 1. `analyze_resume`

Analyze a resume against a job description.

Inputs:

  `resume_text`: Candidate resume text.
  `job_description`: Full job description.
  `job_title`: Job title.
  `company`: Optional company name.

Returns:

  Candidate name, when detected.
  Requirement-level evidence matches.
  Evidence traces and source sections.
  Match classifications and explanations.
  Overlooked evidence.
  Requirements without supporting resume evidence.
  Recommendations.

### 2. `analyze_resume_pdf`

Analyze a selectable-text PDF directly through the MCP server. Supply the PDF
file bytes encoded as standard base64 in `resume_pdf_base64`, along with the
job description and title. The decoded upload is limited to 10 MB. Scanned
PDFs requiring OCR are not supported.

Inputs:

- `resume_pdf_base64`
- `job_description`
- `job_title`
- `company` (optional)

Returns the same evidence trace and audit structure as `analyze_resume`.

### 3. `compare_resume_versions`

Compare an original resume with an AI-tailored version.

Inputs:

  `original_resume_text`
  `tailored_resume_text`
  `job_description`
  `job_title`
  `company` (optional)

Returns:

  Original resume matches.
  Tailored resume matches.
  Requirement-specific newly surfaced evidence.
  Requirement-specific omitted evidence.
  Requirement-level comparisons.
  Audit recommendations.

### 4. `analyze_structured_resume`

Analyze an already structured candidate profile.

Inputs:

- `resume_data`: Structured resume data.
- `job_description`
- `job_title`
- `company` (optional)

This tool is useful when another application has already parsed the candidate's resume.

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

## Current Limitations

This is an early MVP. Current limitations include:

- Resume parsing uses selectable PDF text and does not yet support OCR.
- Resume section recognition depends on known headings.
- Candidate-name extraction uses a heuristic.
- Job requirement extraction depends on recognized section headings.
- Evidence matching uses deterministic matching and curated concept aliases rather than a trained semantic model.
- Confidence scores are heuristic and are not calibrated probabilities.
- Newly surfaced and omitted evidence is compared at the text-entry level, not through semantic equivalence.
- No direct Tsenta API integration is implemented.
- No hosted deployment or authentication layer is included.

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

### Future Enhancements

- [ ] Improved semantic matching using embeddings
- [ ] More robust resume parsing and OCR
- [ ] Semantic equivalence for original vs. tailored resume comparison
- [ ] Tsenta integration through an authorized API
- [ ] Hosted deployment and authentication

## Project Structure

```text
Resume-Intelligence-MCP/
|
+-- .github/
|   +-- workflows/
|       +-- ci.yml
|
+-- src/
|   +-- resume_intelligence/
|       +-- engines/
|       |   +-- audit_engine.py
|       |   +-- evidence_matcher.py
|       |   +-- requirement_extractor.py
|       |   +-- resume_comparator.py
|       |   +-- resume_parser.py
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
