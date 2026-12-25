"""Curated vocabulary linking the different ways people name the same skill.

Two relationships are kept strictly apart:

* ``aliases`` are other names for the same thing ("k8s" is Kubernetes). They count as
  the skill itself.
* ``related`` entries are evidence that suggests the skill without naming it
  ("multi-agent" for agentic AI). They never count as more than a semantic match.

``KINDS`` marks the related entries that are cases of the skill by definition: PyTorch is an
AI/ML framework, and an A/B test is a designed experiment. Matching still reports them as
semantic, because the resume does not use the job's word.
"""

import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Term:
    """A skill found in text, with its position."""

    name: str
    start: int
    end: int


# Names that are also ordinary English words must be written with this exact casing.
_CASE_SENSITIVE = {
    "Go", "R", "C", "Rust", "Swift", "React", "Spark", "Excel", "Chef", "Puppet", "Julia",
    "Dart", "Ray", "Flask", "Express", "Snowflake", "Tableau", "Looker", "Lambda", "Jenkins",
    "Angular", "Airflow", "Agile", "Ruby", "Rails", "Triton", "Scala", "REST",
}

# The first six entries keep the order that existing clients see in ``keywords``.
TERMS: dict[str, tuple[str, ...]] = {
    "reinforcement learning": ("rl", "rlhf"),
    "multi-gpu": ("multi gpu", "multiple gpus", "distributed training"),
    "deep learning": ("neural networks", "neural network", "deep neural networks"),
    "pytorch": ("torch",),
    "tensorflow": ("keras",),
    "python": ("python3",),
    "android": (),
    "agentic ai": (
        "agentic systems", "agentic workflows", "agentic", "llm agents", "llm agent",
        "llm-based agents",
    ),
    "multi-agent": ("multi-agent systems", "multi agent", "multiagent"),
    "ai security": ("adversarial machine learning", "llm security", "ml security"),
    "anomaly detection": ("outlier detection",),
    "controlled experiments": ("controlled experiment",),
    "experiment design": (
        "experimental design", "design experiments", "designed experiments",
        "designing experiments", "designing controlled experiments", "experimentation",
    ),
    "language models": (
        "llm", "llms", "large language model", "large language models", "language model",
    ),
    "generative ai": ("genai", "gen ai", "generative models", "generative model"),
    "fine-tuning": ("fine tuning", "finetuning", "fine-tuned", "fine-tune", "finetuned"),
    "policy optimization": (),
    "reward design": (),
    "usenix security": (),
    "ieee security and privacy": ("ieee s&p",),
    "neurips": ("nips",),
    "icml": (),
    "iclr": (),
    "acl": (),
    "emnlp": (),
    "ccs": (),
    # Languages
    "java": (),
    "javascript": ("js", "ecmascript"),
    "typescript": (),
    "c++": ("cpp",),
    "c#": ("csharp",),
    "c": ("C",),
    "go": ("Go", "golang"),
    "rust": ("Rust",),
    "ruby": ("Ruby",),
    "ruby on rails": ("Rails",),
    "php": (),
    "scala": ("Scala",),
    "kotlin": (),
    "swift": ("Swift",),
    "r": ("R",),
    "matlab": (),
    "julia": ("Julia",),
    "dart": ("Dart",),
    "bash": ("shell scripting", "shell scripts"),
    "sql": (),
    "html": ("html5",),
    "css": ("css3",),
    # Data and machine learning
    "machine learning": ("ml", "machine-learning"),
    "data science": (),
    "ai/ml frameworks": (
        "ai ml frameworks", "ml frameworks", "machine learning frameworks",
        "deep learning frameworks",
    ),
    "scikit-learn": ("sklearn", "scikit learn"),
    "pandas": (),
    "numpy": (),
    "jax": (),
    "xgboost": (),
    "hugging face": ("huggingface", "hugging face transformers"),
    "langchain": (),
    "natural language processing": ("nlp",),
    "computer vision": ("image recognition", "object detection"),
    "retrieval-augmented generation": (
        "retrieval augmented generation", "rag", "retrieval-augmented",
    ),
    "vector databases": (
        "vector database", "vector store", "vector stores", "pinecone", "weaviate", "faiss",
        "pgvector", "chromadb",
    ),
    "prompt engineering": ("prompt design",),
    "ai guardrails": ("guardrails", "guardrail"),
    "responsible ai": ("ai ethics", "ai safety", "ai governance"),
    "model evaluation": ("ai evaluation", "llm evaluation", "evaluating models"),
    "model deployment": (
        "deploying models", "deploy models", "model serving", "ml deployment", "ai deployment",
        "ai operationalization", "ml operationalization", "model operationalization",
        "model productionization",
    ),
    "explainable ai": (
        "xai", "model explainability", "model interpretability", "interpretable machine learning",
    ),
    "mlops": ("ml ops",),
    "feature stores": ("feature store",),
    "statistics": ("statistical analysis", "statistical modeling"),
    "a/b testing": ("ab testing", "a/b tests", "a/b test"),
    "data analysis": ("data analyst", "data analytics", "analyzing data", "analyzed data"),
    "data visualization": ("data visualisation",),
    "data pipelines": ("data pipeline", "etl", "elt", "etl pipelines", "data engineering"),
    "data warehousing": ("data warehouse",),
    "business intelligence": (),
    "workflow orchestration": (),
    "data privacy": (
        "gdpr", "hipaa", "information privacy", "data protection", "privacy-preserving",
    ),
    "spark": ("apache spark", "pyspark", "Spark"),
    "kafka": ("apache kafka",),
    "airflow": ("apache airflow", "Airflow"),
    "hadoop": (),
    "dbt": (),
    "snowflake": ("Snowflake",),
    "databricks": (),
    "bigquery": (),
    "redshift": (),
    "tableau": ("Tableau",),
    "power bi": ("powerbi",),
    "excel": ("Excel", "microsoft excel", "ms excel"),
    # Databases
    "postgresql": ("postgres", "psql"),
    "mysql": (),
    "sql server": ("mssql",),
    "oracle database": ("oracle db", "pl/sql"),
    "mongodb": ("mongo",),
    "redis": (),
    "cassandra": (),
    "dynamodb": (),
    "elasticsearch": ("elastic search", "opensearch"),
    "relational databases": ("relational database", "rdbms", "sql databases"),
    "nosql": ("nosql databases", "non-relational databases"),
    # Cloud and operations
    "cloud platforms": (
        "cloud platform", "public cloud", "cloud computing", "cloud services",
        "cloud providers", "cloud provider", "cloud environments",
    ),
    "aws": ("amazon web services",),
    "sagemaker": ("aws sagemaker", "amazon sagemaker"),
    "gcp": ("google cloud", "google cloud platform"),
    "azure": ("microsoft azure",),
    "docker": (),
    "containers": ("containerization", "containerized", "containerisation", "container"),
    "kubernetes": ("k8s", "eks", "gke", "aks"),
    "helm": (),
    "terraform": (),
    "ansible": (),
    "infrastructure as code": ("iac", "infrastructure-as-code", "cloudformation", "pulumi"),
    "ci/cd": (
        "cicd", "ci cd", "continuous integration", "continuous delivery",
        "continuous deployment",
    ),
    "github actions": (),
    "jenkins": ("Jenkins",),
    "gitlab ci": (),
    "git": ("version control",),
    "linux": ("unix",),
    "devops": ("site reliability engineering", "sre"),
    "observability": ("monitoring",),
    "prometheus": (),
    "grafana": (),
    "datadog": (),
    # Software engineering
    "software engineering": (
        "software engineer", "software engineers", "software development",
        "software developer", "software developers",
    ),
    "backend development": (
        "backend developer", "backend engineer", "back-end development", "backend",
        "back-end", "server-side",
    ),
    "frontend development": (
        "frontend developer", "frontend engineer", "front-end development", "frontend",
        "front-end",
    ),
    "full-stack development": ("full stack", "full-stack", "fullstack"),
    "react": ("React", "react.js", "reactjs"),
    "angular": ("Angular", "angularjs"),
    "vue": ("vue.js", "vuejs"),
    "next.js": ("nextjs",),
    "node.js": ("nodejs", "node js"),
    "express": ("express.js", "expressjs"),
    "django": (),
    "flask": ("Flask",),
    "fastapi": (),
    "spring boot": ("spring framework", "spring mvc"),
    ".net": ("dotnet", "asp.net"),
    "graphql": (),
    "grpc": (),
    "rest apis": (
        "rest api", "restful apis", "restful api", "restful services", "restful",
        "restful web services", "REST",
    ),
    "apis": ("api",),
    "microservices": ("microservice", "microservice architecture"),
    "distributed systems": ("distributed system", "distributed computing"),
    "system design": ("systems design",),
    "unit testing": ("unit tests", "unit test", "test-driven development", "tdd"),
    "test automation": ("automated testing", "automated tests"),
    "object-oriented programming": ("oop", "object-oriented", "object-oriented design"),
    "data structures": ("data structures and algorithms",),
    "open source": ("open-source",),
    "agile": ("Agile", "agile methodologies", "scrum", "kanban"),
    "jira": (),
    # Security
    "cybersecurity": ("cyber security", "information security", "infosec", "network security"),
    "penetration testing": ("penetration test", "pen testing", "pentesting"),
    "offensive security": ("ethical hacking", "red teaming"),
    "incident response": ("incident handling",),
    "threat modeling": ("threat modelling", "threat model"),
    "siem": ("splunk",),
    "prompt injection": (),
    # Product, business, and people
    "product management": ("product manager",),
    "project management": ("project manager", "program management"),
    "mentoring": ("mentored", "mentor", "mentorship", "coaching"),
    "public speaking": (),
    "technical writing": (),
    "salesforce": (),
    "sap": (),
    "figma": (),
    "autocad": (),
    "solidworks": (),
}

RELATED: dict[str, tuple[str, ...]] = {
    "agentic ai": (
        "multi-agent", "multi agent", "autonomous agents", "ai agents", "reviewer agents",
        "cooperating agents",
    ),
    "multi-agent": ("agentic", "cooperating agents", "ai agents"),
    "ai guardrails": (
        "policy verification", "policy enforcement", "prompt injection", "safety constraints",
        "content filtering",
    ),
    "ai security": ("prompt injection", "adversarial examples", "model robustness"),
    "experiment design": (
        "pre-registered", "experimental protocol", "controlled experiment",
        "controlled experiments", "evaluation protocol", "a/b test", "a/b testing",
    ),
    "controlled experiments": ("pre-registered", "a/b test", "ablation"),
    "experiment evaluation": (
        "model evaluation", "error analysis", "performance evaluation", "evaluation protocol",
    ),
    "model evaluation": ("error analysis", "evaluation harness", "benchmarking", "benchmark"),
    "generative ai": (
        "large language model", "large language models", "llm", "llms", "language models",
        "retrieval-augmented generation", "rag", "langchain", "stable diffusion", "gpt",
    ),
    "language models": (
        "retrieval-augmented generation", "rag", "langchain", "gpt", "bert", "generative ai",
        "prompt engineering", "hugging face transformers",
    ),
    "ai/ml frameworks": ("pytorch", "tensorflow", "scikit-learn", "jax", "hugging face", "keras"),
    "machine learning": (
        "pytorch", "tensorflow", "scikit-learn", "deep learning", "neural network",
        "gradient boosting", "text classifiers", "classifier", "random forest", "xgboost",
    ),
    "deep learning": ("pytorch", "tensorflow", "transformers", "cnn", "lstm"),
    "natural language processing": (
        "text classification", "text classifiers", "document-classification", "language models",
        "llm", "llms", "named entity recognition", "sentiment analysis",
    ),
    "relational databases": (
        "postgresql", "postgres", "mysql", "sql server", "oracle", "sql", "sqlite", "mariadb",
    ),
    "nosql": ("mongodb", "dynamodb", "cassandra", "redis", "couchbase"),
    "sql": ("postgresql", "postgres", "mysql", "sql server", "bigquery", "snowflake"),
    "cloud platforms": ("aws", "gcp", "google cloud", "azure", "amazon web services"),
    "aws": ("ec2", "s3", "sagemaker", "dynamodb", "cloudformation", "eks"),
    "gcp": ("bigquery", "gke", "vertex ai"),
    "containers": ("docker", "kubernetes", "podman"),
    "docker": ("containerized", "containers"),
    "infrastructure as code": ("terraform", "ansible"),
    "ci/cd": ("github actions", "jenkins", "gitlab ci", "circleci", "automated rollbacks"),
    "devops": ("ci/cd", "continuous integration", "kubernetes", "terraform"),
    "mlops": ("sagemaker", "mlflow", "kubeflow", "model serving", "model deployment"),
    "model deployment": ("sagemaker", "mlflow", "deployed a pytorch", "model services"),
    "observability": ("prometheus", "grafana", "datadog", "opentelemetry", "dashboards"),
    "data pipelines": ("airflow", "spark", "dbt"),
    "data visualization": ("tableau", "power bi", "matplotlib", "dashboards", "looker"),
    "rest apis": ("fastapi", "flask api", "express.js", "api endpoints", "apis"),
    "apis": ("rest apis", "graphql", "grpc", "fastapi"),
    "distributed systems": ("microservices", "kafka", "spark", "distributed training"),
    "microservices": ("grpc", "service mesh"),
    "software engineering": (
        "backend developer", "backend engineer", "frontend developer", "frontend engineer",
        "full stack developer", "full-stack engineer", "machine learning engineer",
        "data engineer", "web developer", "open source", "rest apis", "unit testing", "ci/cd",
        "docker", "git",
    ),
    "backend development": ("rest apis", "microservices", "django", "flask", "spring boot"),
    "frontend development": ("react", "angular", "vue", "typescript", "css"),
    "javascript": ("react", "node.js", "typescript", "vue", "angular"),
    "git": ("github", "gitlab", "github actions"),
    "agile": ("sprint", "sprints", "jira"),
    "unit testing": ("test coverage", "pytest", "junit"),
    "cybersecurity": (
        "intrusion detection", "threat detection", "security alerts", "siem",
        "security operations",
    ),
    "mentoring": ("supervised", "tutored", "teaching assistant"),
    "data privacy": ("de-identified", "anonymized", "privacy"),
    "responsible ai": (
        "bias evaluation", "fairness", "policy enforcement", "explainable ai",
        "human-in-the-loop",
    ),
    "incident response": ("incident report", "security alerts"),
    "retrieval-augmented generation": ("vector database", "semantic search"),
    "vector databases": ("semantic search", "embeddings index"),
}

# Evidence that is a case of the skill by definition, not merely a sign of it.
KINDS: dict[str, tuple[str, ...]] = {
    "artificial intelligence": (
        "machine learning", "deep learning", "language models", "generative ai", "agentic ai",
        "computer vision", "natural language processing", "reinforcement learning",
        "ai agent", "scikit-learn", "pytorch", "tensorflow",
    ),
    "machine learning": (
        "deep learning", "gradient boosting", "random forest", "xgboost", "reinforcement learning",
    ),
    "generative ai": (
        "language models", "retrieval-augmented generation", "gpt", "stable diffusion",
        "diffusion model",
    ),
    "agentic ai": ("ai agent",),
    "computer vision": ("image segmentation", "image classification", "segment anything"),
    "ai/ml frameworks": ("pytorch", "tensorflow", "scikit-learn", "jax", "hugging face"),
    "ai security": ("prompt injection", "adversarial examples"),
    "ai guardrails": ("prompt injection defense", "content filtering"),
    "experiment design": (
        "pre-registered", "controlled experiments", "a/b testing", "ablation study",
        "ablation studies", "randomized trial",
    ),
    "experiment evaluation": (
        "model evaluation", "benchmark", "error analysis", "a/b testing", "ablation study",
        "ablation studies",
    ),
    "relational databases": ("postgresql", "mysql", "sql server", "mariadb", "sqlite"),
    "nosql": ("mongodb", "dynamodb", "cassandra", "redis", "couchbase"),
    "cloud platforms": ("aws", "gcp", "azure"),
    "containers": ("docker", "kubernetes", "podman"),
    "infrastructure as code": ("terraform",),
    "ci/cd": ("github actions", "jenkins", "gitlab ci", "circleci"),
    "observability": ("prometheus", "grafana", "datadog", "opentelemetry"),
    "data visualization": ("tableau", "power bi", "matplotlib", "looker"),
    "business intelligence": ("tableau", "power bi", "looker"),
    "data warehousing": ("snowflake", "bigquery", "redshift"),
    "workflow orchestration": ("airflow", "dagster", "prefect"),
    "apis": ("rest apis", "graphql", "grpc"),
    "offensive security": ("penetration testing",),
    "cybersecurity": (
        "penetration testing", "threat modeling", "incident response", "intrusion detection",
        "malware analysis", "ai security",
    ),
    "software engineering": (
        "backend developer", "backend engineer", "frontend developer", "frontend engineer",
        "full stack developer", "full stack engineer", "web developer",
    ),
}

# Named languages, libraries, and products, as opposed to concepts such as "deep learning".
_TOOLS = frozenset("""
    pytorch tensorflow python android java javascript typescript c++ c# go rust ruby php scala
    kotlin swift r matlab julia dart bash sql html css scikit-learn pandas numpy jax xgboost
    langchain spark kafka airflow hadoop dbt snowflake databricks bigquery redshift tableau excel
    postgresql mysql mongodb redis cassandra dynamodb elasticsearch aws sagemaker gcp azure docker
    kubernetes helm terraform ansible jenkins git linux prometheus grafana datadog react angular
    vue next.js node.js express django flask fastapi .net graphql grpc jira salesforce sap figma
    autocad solidworks
""".split()) | {
    "ruby on rails", "hugging face", "power bi", "sql server", "oracle database",
    "github actions", "gitlab ci", "spring boot",
}

# Retained for callers that import the original concept map.
CONCEPT_ALIASES = {name: list(phrases) for name, phrases in RELATED.items()}


@lru_cache(maxsize=4096)
def phrase_pattern(phrase: str) -> re.Pattern[str]:
    """Compile a whole-word pattern; spaces and hyphens are interchangeable."""
    case_sensitive = phrase in _CASE_SENSITIVE
    body = re.escape(phrase).replace(r"\ ", r"[\s-]+")
    before = r"(?<![A-Za-z0-9])" if not phrase.startswith(".") else r"(?<![A-Za-z0-9.])"
    after = r"(?![A-Za-z0-9])"
    if phrase in {"C", "c"}:
        after = r"(?![A-Za-z0-9+#.&'’-])"
    elif phrase in {"R", "r"}:
        after = r"(?![A-Za-z0-9.&'’])(?!\s*&)"
    elif phrase == "Go":
        after = r"(?![A-Za-z0-9-])"
    elif phrase in {"java", "c++"}:
        after = r"(?![A-Za-z0-9+#])"
    elif re.search(r"[ -].*[a-rt-z]$", phrase):
        after = r"s?" + after  # "threat models" names the same thing as "threat model".
    return re.compile(before + body + after, 0 if case_sensitive else re.IGNORECASE)


def mentions(text: str, phrase: str) -> re.Match[str] | None:
    """Find a phrase in text as complete words."""
    match = phrase_pattern(phrase).search(text)
    if match is None and phrase in _CASE_SENSITIVE and text.strip().lower() == phrase.lower():
        # A list entry that is only the word itself, such as "react", is unambiguous.
        match = re.search(re.escape(text.strip()), text)
    return match


def _surface_forms(name: str) -> tuple[str, ...]:
    aliases = TERMS.get(name, ())
    ambiguous = {alias.lower() for alias in aliases if alias in _CASE_SENSITIVE}
    return aliases if name in ambiguous else (name, *aliases)


def aliases_for(term: str) -> tuple[str, ...]:
    """Return every spelling that names the same skill as ``term``."""
    canonical = canonical_name(term)
    return _surface_forms(canonical) if canonical else (term,)


def written_as(term: str, text: str) -> str:
    """Name a skill the way a text writes it."""
    found = [match.group(0) for phrase in aliases_for(term) if (match := mentions(text, phrase))]
    return max(found, key=len, default=term)


def related_for(term: str) -> tuple[str, ...]:
    """Return phrases that suggest, but do not name, the skill, in every known spelling."""
    name = canonical_name(term) or term.lower()
    return _every_spelling((*RELATED.get(name, ()), *KINDS.get(name, ())))


def kinds_of(term: str) -> tuple[str, ...]:
    """Return phrases naming something that is a case of the skill by definition."""
    return _every_spelling(KINDS.get(canonical_name(term) or term.lower(), ()))


def _every_spelling(phrases: tuple[str, ...]) -> tuple[str, ...]:
    # "Built a REST API" must count wherever "rest apis" is listed.
    forms = (form for phrase in phrases for form in (phrase, *aliases_for(phrase)))
    return tuple(dict.fromkeys(forms))


@lru_cache(maxsize=1)
def _canonical_index() -> dict[str, str]:
    index = {name: name for name in TERMS}
    for name, aliases in TERMS.items():
        for alias in aliases:
            index.setdefault(alias.lower(), name)
    for name in RELATED:
        index.setdefault(name, name)
    return index


def canonical_name(term: str) -> str | None:
    """Map any known spelling to the canonical skill name."""
    return _canonical_index().get(term.strip().lower())


def find_terms(text: str) -> list[Term]:
    """Find known skills in text, in order, preferring the longest phrase."""
    candidates: list[Term] = []
    names = list(TERMS) + [name for name in RELATED if name not in TERMS]
    for name in names:
        for form in _surface_forms(name):
            if text.strip().lower() == form.lower():
                candidates.append(Term(name, 0, len(text)))
                continue
            candidates.extend(
                Term(name, match.start(), match.end())
                for match in phrase_pattern(form).finditer(text)
            )
    candidates.sort(key=lambda term: (-(term.end - term.start), term.start))
    chosen: list[Term] = []
    for candidate in candidates:
        if all(candidate.end <= t.start or candidate.start >= t.end for t in chosen):
            chosen.append(candidate)
    chosen.sort(key=lambda term: term.start)
    return chosen


def find_tools(text: str) -> list[str]:
    """List the languages, libraries, and products a text names, as it writes them."""
    found = {term.name: text[term.start : term.end] for term in reversed(find_terms(text))}
    return [written for name, written in reversed(found.items()) if name in _TOOLS]
