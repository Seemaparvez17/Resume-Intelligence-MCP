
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
- **Truthful improvement suggestions:** Points out skills that are listed but not shown in use, work that is not described in the job's words, and weak wording. Never supplies skills, results, or figures.
- **Original vs. tailored comparison:** Says whether tailoring made the evidence stronger or weaker, gives no credit for added keywords, and lists new claims to confirm.
- **Honest results:** Missing evidence is never reported as proof that a skill is missing.

### How requirements are classified

| Result | Meaning |
| --- | --- |
| `direct` | Every part of the requirement is shown in work, a project, or a publication (or listed as a degree or certification, when that is what was asked). |
| `semantic` | Related evidence suggests the qualification without naming it, such as PostgreSQL for "relational databases". |
| `partial` | Only some parts are shown, or a skill is listed but never demonstrated. A bare list of skills under a job or project counts as listed. `missing_terms` names what is not shown. |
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
    +-- check_missing_skills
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

## Founder Demo

A local web page shows the analysis on invented resumes. Choose a resume and a job, see the supporting text highlighted for each requirement, review improvements, and compare resume versions.

Check that the samples give the expected results, then start the page:

```bash
resume-intelligence-demo --check
resume-intelligence-demo
```

Open <http://127.0.0.1:8765>. Use `--port` to choose another port.

The page calls the MCP tools described below. It is only reachable from this computer, stores nothing, and logs no resume or job text. Nothing leaves the computer unless you turn on a hosted model. It has no login, so do not put it behind a public address.

[docs/founder-demo.md](docs/founder-demo.md) has a step-by-step walkthrough with expected results, likely questions, and known limitations. This is an independent project, and it is not integrated with any job platform.

### Optional language model review

The rules can miss evidence that uses entirely different words. A language model can review the requirements the rules leave open. It is off by default, and an API key alone does not turn it on:

```bash
export RESUME_LLM_PROVIDER=gemini
export GEMINI_API_KEY=...
resume-intelligence-demo
```

| Provider | `RESUME_LLM_PROVIDER` | Key | Model unless `RESUME_LLM_MODEL` is set |
| --- | --- | --- | --- |
| OpenAI | `openai` | `OPENAI_API_KEY` | `gpt-6-luna` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` | `gemini-3.5-flash-lite` |
| Groq | `groq` | `GROQ_API_KEY` | `openai/gpt-oss-20b` |
| Ollama, on this computer | `ollama` | none | none: choose one that supports JSON schemas |

Only Gemini has been tested with real requests so far, so no provider is recommended over the others. `RESUME_LLM_TIMEOUT` sets the time limit in seconds (default 15), and `OLLAMA_BASE_URL` the address of Ollama.

- **What is sent:** the open requirements and the resume's work, project, and similar statements. The name, contact details, skills list, and education section are left out. Employer names and anything written inside a statement are sent. Read the provider's data terms, because free tiers may use what you send to improve products.
- **What the model can do:** cite numbered statements as related or partial evidence. It cannot lower a result, call a requirement fully shown, or decide on degrees, dates, soft skills, or logistics. A product must be named in the cited statement. Answers that fail a check are dropped.
- **Speed:** the results of the rules appear first. One request covers all open requirements, and accepted answers appear as they arrive. Groq does not stream answers that follow a schema, so they arrive together.
- **If it fails:** the results of the rules stay on the page with a message.

Only the demonstration page uses this. The MCP tools never contact a provider. Version comparison uses the rules alone.

To compare models on 12 invented resume and job pairs with hand-written labels:

```bash
python benchmarks/compare_models.py openai:gpt-6-luna gemini:gemini-3.5-flash-lite groq:openai/gpt-oss-20b
```

Add `--pause 4` to stay within a free plan's limits. Results on 2026-12-25 with a Gemini key, one request at a time:

| | Evidence found | False evidence | Failed requests | Median time | 95% within | Cost per 1,000 |
| --- | --- | --- | --- | --- | --- | --- |
| Rules only | 3 of 105 | 6 of 114 | none | 0.01 s | 0.01 s | none |
| `gemini-3.5-flash-lite` | 105 of 105 | 6 of 114 | 0 of 36 | 1.5 s | 4.8 s | $0.53 |
| `gemini-3.1-flash-lite` | 102 of 105 | 6 of 114 | 1 of 36 | 1.0 s | 3.0 s | $0.32 |
| `gemini-3.8-flash` | no result | no result | 12 of 12 | no result | no result | no result |

The counts add up three runs of the same 12 pairs. All false evidence comes from the rules; the models added none. Every `gemini-3.8-flash` request passed the 15-second limit, which may reflect the key's plan or the provider's load that day. Times leave out failed requests.

These results do not measure accuracy on ordinary resumes: the pairs are few, invented, and deliberately worded so that the rules miss the evidence, and the instructions to the model were adjusted after a trial with one of them.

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

Every tool except `check_missing_skills` also takes `job_description` (full text), `job_title`, and optionally `company`.

| Tool | Resume input | Use it when |
| --- | --- | --- |
| `analyze_resume` | `resume_text` | The resume is available as text. |
| `analyze_resume_file` | `file_path` | The PDF is on the same computer as the server. Only offered over stdio. |
| `analyze_resume_pdf` | `resume_pdf_base64` | A program uploads the PDF as standard base64. |
| `compare_resume_versions` | `original_resume_text`, `tailored_resume_text` | Checking what tailoring changed. |
| `analyze_structured_resume` | `resume_data` | Another application already parsed the resume. |
| `check_missing_skills` | `resume_text`, `missing_skills` | A job site or keyword scanner says skills are missing. `job_description` is optional. |

PDFs are limited to 10 MB and 50 pages, resume text to 200,000 characters, and job descriptions to 100,000 characters.

### Report fields

| Field | Content |
| --- | --- |
| `summary` | A one-sentence overview and counts for required, preferred, and responsibility items. |
| `matches` | One result per requirement: `match_type`, `explanation`, `confidence`, `matched_terms`, `missing_terms`, and `evidence_traces`. |
| `improvements` | Suggestions for the analyzed (original) resume: `kind`, `subject`, `suggestion`, the `current_text` concerned, and the `requirements` supported. |
| `comparisons` | For `compare_resume_versions`: both matches, `newly_surfaced_evidence`, `omitted_evidence`, `reworded_evidence`, and the `change` with its `change_explanation`. |
| `comparison_summary` | For `compare_resume_versions`: the `verdict`, an `explanation`, counts, and `claims_to_confirm`. |
| `missing_evidence` | Requirements without evidence. `genuinely_missing` repeats this list for older clients. |
| `overlooked_evidence` | Requirements with partial evidence. |
| `recommendations` | Suggested next steps. |
| `warnings` | Anything that may make the analysis incomplete, such as a skipped section. |
| `candidate_profile` | What was read from the resume, so that it can be checked. |

### Check skills another service calls missing

Keyword scanners report a skill as missing when its exact words are absent. `check_missing_skills` compares that list with what the resume says:

| Status | Meaning |
| --- | --- |
| `already_named` | Shown in work, a project, or a publication, under this or an equivalent name. |
| `shown_in_other_words` | The work is a case of the skill, but never uses the term. PyTorch work is AI/ML framework experience. |
| `partly_supported` | Only listed, only part of it, or only closely related work. |
| `needs_confirmation` | Rests on a quote the client proposed. |
| `not_found` | No evidence, which does not prove that the candidate lacks it. |

The report sorts the skills into `safe_to_add`, `ask_candidate`, and `leave_out`. Every finding quotes the resume and, when a job description is given, the posting's own sentence.

The fixed vocabulary misses work described in unusual words. The assistant using the server can read the resume, find a statement, and send it back in `proposed_evidence`. The server rejects quotes that are not in the resume, come from a list or an interest, or are about a different named product. A quote that passes only becomes `needs_confirmation`, because the server cannot judge whether it really shows the skill.

#### Use it next to Tsenta

There is no direct connection between this server and Tsenta. An assistant such as Claude, connected to both, passes information between them:

1. Install this version and connect it over stdio, as described above. Connect Tsenta in the same client.
2. Ask: "Read the job description for this Tsenta application. Tsenta says these skills are not on my resume: ... Check them against my attached resume with check_missing_skills. Do not change or submit anything in Tsenta."
3. Review the quotes. Answer the questions about `ask_candidate` skills yourself.
4. Ask for new wording for the supported skills, then check it with `compare_resume_versions`. `claims_to_confirm` must be empty or true.
5. Update the resume in Tsenta yourself, or approve the exact text first.

Copy the list of missing skills from Tsenta's "What I changed" page, or paste a screenshot. Check that Tsenta started from the right resume version before tailoring.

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

Comparing the sample resume "Avery Lindqvist" with the version that only adds keywords:

```json
{
  "verdict": "no_material_change",
  "explanation": "The tailored version does not give materially stronger evidence for this job. 2 requirements gained a listed keyword with nothing showing its use.",
  "counts": {"improved": 0, "unconfirmed": 0, "listed_only": 2, "unchanged": 10, "regressed": 0}
}
```

(Shortened: the summary also lists `claims_to_confirm`.)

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
- Requirements described entirely in different words may be reported without evidence. `check_missing_skills` accepts quotes from the client for this, but cannot judge their meaning.
- Years of experience count whole positions that mention the skill, which can overstate how long it was used.
- Confidence scores are heuristic and are not calibrated probabilities.
- Reworded statements are paired by shared words. A bullet rewritten in entirely different words appears as both added and omitted.
- New claims in a tailored resume are flagged, but whether they are true is for the candidate to confirm.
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
- [x] Improvement suggestions and comparison verdicts
- [x] Local demonstration page
- [x] Checking skills that another service reports as missing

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
+-- docs/
|   +-- founder-demo.md
|
+-- examples/
|   +-- analyze_pdf.py
|
+-- benchmarks/
|   +-- cases.json
|   +-- skill_gaps.json
|   +-- compare_models.py
|
+-- src/
|   +-- resume_intelligence/
|       +-- demo/
|       |   +-- app.py
|       |   +-- samples/
|       |   +-- static/
|       |
|       +-- engines/
|       |   +-- audit_engine.py
|       |   +-- dates.py
|       |   +-- evidence_matcher.py
|       |   +-- improvement_engine.py
|       |   +-- pdf_text.py
|       |   +-- qualifications.py
|       |   +-- requirement_extractor.py
|       |   +-- resume_comparator.py
|       |   +-- resume_parser.py
|       |   +-- resume_sections.py
|       |   +-- skill_gaps.py
|       |   +-- taxonomy.py
|       |
|       +-- llm/
|       |   +-- providers.py
|       |   +-- reviewer.py
|       |
|       +-- models/
|       |   +-- evidence.py
|       |   +-- job.py
|       |   +-- resume.py
|       |   +-- skill_gap.py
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
