
# Resume Intelligence MCP

An evidence-aware Model Context Protocol (MCP) server designed to improve resume analysis and job matching.

Resume Intelligence MCP evaluates a candidate's complete experience against job requirements, including research, projects, publications, technical skills, and work experience.

## Why this project?

Traditional keyword-based resume matching can overlook relevant qualifications when candidates describe their experience using different terminology.

This project aims to distinguish between:

Qualifications genuinely missing from a candidate's experience.
Qualifications supported by evidence but described differently.
Relevant experience that an AI-tailored resume failed to surface.
Job requirements that are not supported by the candidate's evidence.

## Planned capabilities

Parse and analyze complete resumes.
Extract structured job requirements.
Map requirements to evidence across resume sections
Compare original and AI-tailored resumes.
Identify overlooked qualifications.
Evaluate keyword-based versus evidence-based matching.
Generate transparent, evidence-backed recommendations.
Provide an MCP interface for AI assistants.
Integrate with job platforms through authorized connectors.

## Technology

Python
FastMCP
Pydantic
PyMuPDF
pytest
GitHub Actions

## Project status

Early development. The initial milestone focuses on building and testing the evidence-matching engine independently of external job-platform integrations.

## Ethical principles

Never invent candidate qualifications.
Distinguish direct evidence from inferred relevance.
Preserve factual accuracy when suggesting resume improvements.
Make matching decisions explainable and auditable.
Protect candidate resume data.

## License

MIT License. See [LICENSE](LICENSE).
