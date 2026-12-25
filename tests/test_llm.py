"""Tests for the optional language model review. No test contacts a real provider."""

import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from resume_intelligence.demo import app as demo
from resume_intelligence.engines.audit_engine import generate_audit_report
from resume_intelligence.engines.requirement_extractor import extract_requirements
from resume_intelligence.engines.resume_parser import parse_resume_text
from resume_intelligence.llm.providers import PROVIDERS, LLMClient, ProviderError, load_config
from resume_intelligence.llm.reviewer import SCHEMA, ReviewStats, review_matches

sys.path.insert(0, str(Path(__file__).parent.parent / "benchmarks"))
import compare_models  # noqa: E402

RESUME = """Jane Doe
jane@example.com | (555) 010-7788 | Troy, NY

SKILLS
Python, Kafka

EXPERIENCE
Developer, Contoso Travel | Jan 2020 - Present
- Answered pages one week in five
- Packaged the booking service in Docker, see https://example.com/jane
- Interested in learning stream processing

EDUCATION
Bachelor of Science in Statistics, Lakeside State University | 2019
"""
ON_CALL = "Participation in an on-call rotation"
SPEAKING = "Experience with public speaking"
JOB = f"""Requirements:
- {ON_CALL}
- {SPEAKING}
- Experience with Kubernetes
- Experience with Docker and Kubernetes
- 12+ years of experience with Python
- Clear written communication
"""
KEYS = {"OPENAI_API_KEY": "o-key", "GEMINI_API_KEY": "g-key", "GROQ_API_KEY": "q-key"}


def answer(*reviews: tuple) -> str:
    names = ("requirement", "rating", "statements", "reason")
    return json.dumps({"reviews": [dict(zip(names, review, strict=True)) for review in reviews]})


class FakeProvider:
    """Answer like a provider and remember what was sent."""

    def __init__(self, content: str = "", status: int = 200, error: Exception | None = None):
        self.content, self.status, self.error = content, status, error
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.error:
            raise self.error
        if self.status != 200:
            return httpx.Response(self.status, text="secret details about Jane Doe")
        usage = {"prompt_tokens": 90, "completion_tokens": 10}
        if not self.body["stream"]:
            message = {"choices": [{"message": {"content": self.content}}], "usage": usage}
            return httpx.Response(200, json=message)
        pieces = [self.content[i : i + 7] for i in range(0, len(self.content), 7)]
        events = [{"choices": [{"delta": {"content": piece}}]} for piece in pieces]
        events.append({"choices": [], "usage": usage})
        lines = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
        return httpx.Response(200, text=f": hello\n\n{lines}data: [DONE]\n\n")

    @property
    def body(self) -> dict:
        return json.loads(self.requests[-1].content)

    @property
    def prompt(self) -> str:
        return self.body["messages"][1]["content"]

    def number_of(self, text: str) -> str:
        line = next(line for line in self.prompt.splitlines() if text in line)
        return line.split()[0].rstrip(":")


def make_client(fake: FakeProvider, provider: str = "openai", **env: str) -> LLMClient:
    config = load_config({"RESUME_LLM_PROVIDER": provider, **KEYS, **env})
    return LLMClient(config, transport=httpx.MockTransport(fake))


def review(fake: FakeProvider, provider: str = "openai", **env: str):
    async def run():
        resume = parse_resume_text(RESUME)
        job = extract_requirements(JOB, "Engineer", None)
        report = generate_audit_report(resume, "Engineer", job.requirements)
        stats = ReviewStats()
        client = make_client(fake, provider, **env)
        found = [match async for match in review_matches(client, resume, report.matches, stats)]
        await client.aclose()
        return {match.requirement: match for match in found}, stats

    return asyncio.run(run())


@pytest.fixture
def numbers():
    """The numbers the prompt gives to requirements and statements."""
    fake = FakeProvider(answer(("R1", "none", [], "")))
    review(fake)
    return fake.number_of


# Configuration


def test_a_key_alone_never_turns_a_provider_on():
    assert load_config(KEYS) is None
    assert load_config({**KEYS, "RESUME_LLM_PROVIDER": " "}) is None


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"RESUME_LLM_PROVIDER": "acme"}, "must be one of: openai, gemini, groq, ollama"),
        ({"RESUME_LLM_PROVIDER": "groq"}, "Set GROQ_API_KEY"),
        ({"RESUME_LLM_PROVIDER": "ollama"}, "Set RESUME_LLM_MODEL"),
        ({"RESUME_LLM_PROVIDER": "openai", **KEYS, "RESUME_LLM_TIMEOUT": "soon"}, "TIMEOUT"),
        ({"RESUME_LLM_PROVIDER": "openai", **KEYS, "RESUME_LLM_TIMEOUT": "nan"}, "TIMEOUT"),
    ],
)
def test_incomplete_settings_are_explained(env, message):
    with pytest.raises(ProviderError, match=message):
        load_config(env)


def test_model_address_and_time_limit_can_be_chosen():
    config = load_config(
        {
            "RESUME_LLM_PROVIDER": "Ollama", "RESUME_LLM_MODEL": "some-model",
            "OLLAMA_BASE_URL": "http://localhost:9999/v1/", "RESUME_LLM_TIMEOUT": "60",
        }
    )
    assert (config.model, config.base_url) == ("some-model", "http://localhost:9999/v1")
    assert (config.timeout, config.api_key) == (60, None)


def test_keys_are_not_shown_when_settings_are_printed():
    assert "o-key" not in repr(load_config({"RESUME_LLM_PROVIDER": "openai", **KEYS}))


# Requests


@pytest.mark.parametrize("provider", list(PROVIDERS))
def test_every_provider_gets_one_request_it_accepts(provider):
    fake = FakeProvider(answer(("R1", "none", [], "")))
    review(fake, provider, **({"RESUME_LLM_MODEL": "m"} if provider == "ollama" else {}))
    assert len(fake.requests) == 1
    request, body = fake.requests[0], fake.body
    assert str(request.url) == f"{PROVIDERS[provider].base_url}/chat/completions"
    assert body["response_format"]["json_schema"] == {
        "name": "requirement_reviews", "strict": True, "schema": SCHEMA,
    }
    assert body["stream"] is (provider != "groq")
    assert ("authorization" in request.headers) is (provider != "ollama")


def test_options_follow_the_model():
    fake = FakeProvider(answer(("R1", "none", [], "")))
    review(fake)
    assert fake.body["reasoning_effort"] == "none" and "temperature" not in fake.body
    review(fake, RESUME_LLM_MODEL="gpt-4.1-mini")
    assert fake.body["temperature"] == 0 and "reasoning_effort" not in fake.body
    review(fake, "gemini")
    assert fake.body["reasoning_effort"] == "minimal"
    review(fake, "gemini", RESUME_LLM_MODEL="gemini-3.8-flash")
    assert fake.body["reasoning_effort"] == "low"
    review(fake, "groq")
    assert fake.body["include_reasoning"] is False
    review(fake, "groq", RESUME_LLM_MODEL="llama-3.3-70b-versatile")
    assert "include_reasoning" not in fake.body


def test_only_what_is_needed_is_sent():
    fake = FakeProvider(answer(("R1", "none", [], "")))
    review(fake)
    sent = fake.requests[0].content.decode()
    for private in ("Jane", "jane", "010-7788", "Troy", "example.com", "Bachelor", "Kafka"):
        assert private not in sent
    assert "Answered pages" in sent and "Interested in" not in sent
    # Rules settle dates, soft skills, and products that no statement names.
    asked = fake.prompt.split("Resume statements")[0]
    assert "years" not in asked and "communication" not in asked
    assert ": Experience with Kubernetes" not in asked


# Checks on answers


def test_related_evidence_is_added_with_a_verbatim_quote(numbers):
    pages = numbers("Answered pages")
    fake = FakeProvider(answer((numbers(ON_CALL), "supported", [pages], "Took weekly pages")))
    found, stats = review(fake)
    match = found[ON_CALL]
    assert match.match_type == "semantic" and match.confidence == 0.5
    assert match.evidence == ["Answered pages one week in five"]
    assert match.evidence_traces[0].source_title == "Developer, Contoso Travel"
    assert "language model" in match.explanation and "Took weekly pages." in match.explanation
    assert (stats.accepted, stats.rejected, stats.usage.input_tokens) == (1, 0, 90)
    assert stats.first_answer_ms is not None


@pytest.mark.parametrize(
    "change",
    [
        {"statements": ["S99"]}, {"statements": []}, {"statements": "S1"}, {"statements": [1]},
        {"rating": "none"}, {"rating": "direct"}, {"requirement": "R99"}, {"requirement": ["R1"]},
    ],
    ids=str,
)
def test_unusable_answers_change_nothing(numbers, change):
    entry = {
        "requirement": numbers(ON_CALL), "rating": "supported",
        "statements": [numbers("Answered pages")], "reason": "", **change,
    }
    filler = {"requirement": numbers(SPEAKING), "rating": "none", "statements": [], "reason": ""}
    found, _ = review(FakeProvider(json.dumps({"reviews": [entry, filler]})))
    assert found == {}


def test_labels_may_repeat_their_own_text_but_no_other(numbers):
    """Some models answer with the whole line although only its label is asked for."""
    requirement, statement = numbers(ON_CALL), numbers("Answered pages")
    line = f"{statement} [work experience]: Answered pages one week in five"
    for name, cited in ((f"{requirement}: {ON_CALL}", line), (ON_CALL, statement)):
        found, _ = review(FakeProvider(answer((name, "supported", [cited], ""))))
        assert found[ON_CALL].evidence == ["Answered pages one week in five"]
    for cited in (f"{statement} [work experience]: Ran every rotation", f"{statement}9"):
        found, stats = review(FakeProvider(answer((requirement, "supported", [cited], ""))))
        assert found == {} and stats.rejected == 1


def test_the_time_limit_covers_the_whole_answer():
    """A provider that keeps sending something must not hold up the page."""
    class Drip(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                await asyncio.sleep(0.02)
                yield b": still thinking\n\n"

    def drip(request):
        return httpx.Response(200, stream=Drip())

    started = time.perf_counter()
    with pytest.raises(ProviderError, match="did not answer in time"):
        review(drip, RESUME_LLM_TIMEOUT="0.2")
    assert time.perf_counter() - started < 2


def test_a_busy_provider_is_asked_once_more(monkeypatch):
    monkeypatch.setattr("resume_intelligence.llm.providers.RETRY_DELAY", 0)
    fake = FakeProvider(status=503)
    with pytest.raises(ProviderError, match="status 503"):
        review(fake)
    assert len(fake.requests) == 2


def test_a_missing_product_keeps_a_requirement_partial(numbers):
    requirement = "Experience with Docker and Kubernetes"
    claim = (numbers(requirement), "supported", [numbers("in Docker")], "")
    found, _ = review(FakeProvider(answer(claim)))
    assert found == {}  # Already partial, and Docker does not stand in for Kubernetes.
    pages = (numbers(requirement), "supported", [numbers("Answered pages")], "")
    found, stats = review(FakeProvider(answer(pages)))
    assert found == {} and stats.rejected == 1


@pytest.mark.parametrize("reason", ["Ran Kubernetes for the team", "Handled 500 incidents"])
def test_reasons_with_invented_details_are_dropped(numbers, reason):
    fake = FakeProvider(
        answer((numbers(ON_CALL), "supported", [numbers("Answered pages")], reason))
    )
    found, _ = review(fake)
    assert found[ON_CALL].match_type == "semantic"
    assert reason not in found[ON_CALL].explanation


def test_answers_before_a_cut_off_are_kept(numbers):
    whole = answer((numbers(ON_CALL), "supported", [numbers("Answered pages")], ""))
    found, _ = review(FakeProvider(whole[:-2] + ', {"requirement": "R2", "rat'))
    assert list(found) == [ON_CALL]


# Failures


@pytest.mark.parametrize(
    ("fake", "message"),
    [
        (FakeProvider(status=401), "refused the API key"),
        (FakeProvider(status=404), "does not offer this model"),
        (FakeProvider(status=429), "usage limit"),
        (FakeProvider(status=500), "status 500"),
        (FakeProvider(error=httpx.ReadTimeout("Jane")), "did not answer in time"),
        (FakeProvider(error=httpx.ConnectError("Jane")), "could not be reached"),
        (FakeProvider("I cannot help with that."), "no usable answer"),
    ],
    ids=["key", "model", "limit", "server", "timeout", "network", "prose"],
)
def test_failures_are_explained_without_details(fake, message):
    with pytest.raises(ProviderError, match=message) as caught:
        review(fake)
    assert "Jane" not in str(caught.value) and "o-key" not in str(caught.value)


# Demonstration page

TARGET = {"job_description": JOB, "job_title": "Engineer"}


def stream_review(fake: FakeProvider) -> list[dict]:
    app = demo.create_app(make_client(fake))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post("/api/review", json={"resume_text": RESUME, **TARGET})
        assert response.status_code == 200
        return [json.loads(line) for line in response.text.splitlines()]


def test_page_receives_matches_and_then_an_updated_report(numbers, caplog):
    fake = FakeProvider(
        answer((numbers(ON_CALL), "supported", [numbers("Answered pages")], ""))
    )
    with caplog.at_level("INFO"):
        first, last = stream_review(fake)
    assert first["match"]["requirement"] == ON_CALL
    assert last["error"] is None and last["timing"]["accepted"] == 1
    assert ON_CALL not in last["report"]["missing_evidence"]
    assert last["report"]["summary"]["overall"]["semantic"] == 1
    assert "Answered" not in caplog.text and "on-call" not in caplog.text


def test_page_keeps_the_rule_results_when_the_model_fails():
    (last,) = stream_review(FakeProvider(status=500))
    assert "status 500" in last["error"]
    assert ON_CALL in last["report"]["missing_evidence"]


def test_page_never_contacts_a_provider_unless_one_is_configured(monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient, "stream", lambda *args, **kw: pytest.fail("contacted"))
    with TestClient(demo.create_app(), base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/samples").json()["model"] is None
        assert client.post("/api/review", json={}).status_code == 404
        body = {"resume_text": RESUME, **TARGET}
        assert client.post("/api/analyze", json=body).status_code == 200


def test_starting_the_page_says_where_text_is_sent(monkeypatch, capsys):
    monkeypatch.setattr(demo.uvicorn, "run", lambda app, **options: None)
    monkeypatch.delenv("RESUME_LLM_PROVIDER", raising=False)
    demo.run([])
    assert "Everything runs on this computer" in capsys.readouterr().out
    monkeypatch.setenv("RESUME_LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "q-key")
    demo.run([])
    output = capsys.readouterr().out
    assert "will be sent to Groq" in output and "q-key" not in output
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(SystemExit):
        demo.run([])


# Benchmark


def test_benchmark_cases_are_labelled_consistently():
    cases = compare_models.load_cases()
    assert len(cases) >= 10
    for case in cases:
        assert "@example.com" in case["resume"]
        job = extract_requirements(case["job"], case["title"], None)
        assert [item.description for item in job.requirements] == [
            item["text"] for item in case["requirements"]
        ]
        for item in case["requirements"]:
            assert all(part in case["resume"] for part in item["evidence"])


def test_benchmark_measures_the_rules_without_a_provider():
    (rules,) = asyncio.run(compare_models.main([], 1))
    assert rules["failed_requests"] == "0/12" and rules["total_ms_median"] > 0


def test_attending_a_talk_is_not_experience():
    resume = parse_resume_text(
        "Jo Lee\n\nEXPERIENCE\nDeveloper, Contoso | 2020 - 2022\n- Attended a talk about Kafka\n"
    )
    job = extract_requirements("Requirements:\n- Experience with Kafka", "Engineer", None)
    report = generate_audit_report(resume, "Engineer", job.requirements)
    assert report.matches[0].match_type == "no_evidence"
