# Demo walkthrough

A 10-minute demonstration of evidence-based resume analysis. The sample people, employers, and resumes are invented. This is an independent product: no Tsenta integration exists.

## Before the meeting

Install the project as described in the [README](../README.md#installation), activate the virtual environment, and run:

```bash
resume-intelligence-demo --check
```

Expected output:

```text
ok    Avery Lindqvist for Data Platform Engineer: 5 shown, 1 related, 2 partly shown, 4 not shown
ok    Avery Lindqvist, version "Tailored": stronger
ok    Avery Lindqvist, version "Keywords added": no material change
ok    Avery Lindqvist, version "Overclaimed": weaker
ok    Tomas Okafor for Applied AI Engineer: 3 shown, 1 related, 3 partly shown, 5 not shown
ok    Tomas Okafor, version "Tailored": stronger
The demo is ready.
```

Two `AuthlibDeprecationWarning` messages may appear first. They come from a dependency and are harmless.

Then start the page and open <http://127.0.0.1:8765>:

```bash
resume-intelligence-demo
```

If the port is in use, add `--port 8766`. Press Ctrl+C to stop. After installation, the demo needs no internet connection.

## The demonstration

### 1. Choose a resume and a job

Keep **Avery Lindqvist** and **Data Platform Engineer**. Open "Read the job description" to show that it is an ordinary posting, then choose **Analyze resume**.

> "Most matching tools give a score. This shows which sentence on the resume supports each requirement."

### 2. Requirements

Select each requirement below. Its evidence is highlighted on the resume.

| Requirement | Result | What to point out |
| --- | --- | --- |
| 3+ years of experience with Python | Shown | The years come from the dates of the job where Python was used. |
| Strong SQL and experience with relational databases | Related | The resume names PostgreSQL and SQL but never says "relational databases". A keyword filter could miss this. |
| Experience with Kafka | Partly shown | Kafka is in the skills list, but nothing shows it in use. |
| Experience with Kubernetes | Not shown | The tool says so, and does not claim that the candidate lacks the skill. |

### 3. Improvements

Open **Improvements**. Point out Airflow: the work already shows it, but the skills list leaves it out. Then point out Kafka and Kubernetes, where the tool asks the candidate instead of writing something for them.

> "It never supplies a skill, a result, or a number."

### 4. Compare versions

Open **Compare versions** and try the three versions in this order.

| Version | Result | What to point out |
| --- | --- | --- |
| Tailored | Stronger evidence | The same work, described in the job's words. Nothing new to confirm. |
| Keywords added | No real change | Kubernetes, Terraform, and others were added to the skills list and as a bare line under a job. They earn nothing. |
| Overclaimed | Weaker evidence | A better title, a Kafka and Kubernetes claim, and a 45% saving were added, and real dbt work was removed. Each new claim is highlighted for confirmation. |

This is the strongest part of the demo: a tailored resume can be checked before it is sent.

### 5. Optional: another resume

Choose **Tomas Okafor** to show a different field. His tailored version is stronger, but two requirements depend on claims that the tool asks him to confirm.

To show a PDF, choose "Use another resume…" and select `tests/fixtures/resumes/classic_two_page.pdf`, which is also invented. If someone offers a real resume, it stays on your computer and is not saved, but ask before putting it on a shared screen.

### 6. Optional: a language model for unusual wording

Set up a provider as described in the [README](../README.md#optional-language-model-review) before starting the page, and analyze **Tomas Okafor**. The results of the rules appear first. The model then finds evidence that the rules miss, such as the pytest checks for "Experience with automated testing", and quotes it from the resume. In tests with Gemini, the first results took under a second and the complete analysis 1 to 3 seconds. This needs an internet connection. If the provider fails, the results of the rules stay on the page.

To show the page without it, clear "Review with ..." beside the button.

### 7. Optional: the same tools over MCP

The page calls the same MCP tools that any client can use. To show this in a terminal:

```bash
python examples/analyze_pdf.py tests/fixtures/resumes/classic_two_page.pdf tests/fixtures/jobs/ml_platform_engineer.txt "Senior ML Engineer"
```

## How this could complement Tsenta

These are ideas to discuss, not existing features.

- **Before applying:** show which requirements a resume supports, with the evidence, next to a recommended job.
- **After tailoring:** check a tailored resume against the original and ask the candidate to confirm new claims before it is sent.
- **For the candidate:** turn a weak match into a specific question instead of a score.

It would connect through MCP or by calling the Python package. Both need an agreement and an authorized API.

## Questions to expect

**Is there an AI model behind this?** Not by default. Fixed rules and a hand-written vocabulary give the same result every time, on this computer, at no cost per analysis. The price is that unusual wording can be missed. An [optional language model](../README.md#optional-language-model-review) can review what the rules leave open. The rules check each of its answers, and it can only cite text that is on the resume.

**How accurate is it?** It has not been measured on a large labelled set of resumes. That would be a sensible first step in a pilot.

**Can it detect a false claim?** No. It detects that a claim is *new* compared with the original. Only the candidate can say whether it is true.

**Is the confidence a chance of getting the job?** No. It is a fixed scale for the strength of the evidence, which is why the page does not show it.

**What does it miss?** With the rules alone, Tomas wrote pytest checks but "Experience with automated testing" is reported as not shown, because the vocabulary does not connect the two. The optional language model finds it.

## Known limitations

- English only, and scanned PDFs need OCR first.
- The vocabulary covers software, data, and AI. Other professions get more "Partly shown" and "Not shown" results.
- Soft skills are reported as not shown unless the resume states them in the same words.
- Reworded statements are paired by shared words, so a complete rewrite appears as one removal and one addition.
- A keyword list is recognized when most of its entries are in the vocabulary. A fluent but false sentence counts as evidence, and is flagged only when an original is there to compare with.
- The demo is for one person on one computer. It has no accounts, storage, or public hosting.
- PyMuPDF, which reads the PDFs, is licensed under the AGPL or commercially. Settle this before any commercial use.
