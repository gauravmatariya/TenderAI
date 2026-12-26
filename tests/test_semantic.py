"""Offline tests. No API keys or network access required."""

import io
import json
import pytest
import semantic


ITEMS = [
    {"title": "Submission deadline", "text": "Submit by 15 March 2028",
     "status": "Changed", "previous": {"text": "Submit by 14 March 2028"}},
    {"title": "Bid security / EMD", "text": "EMD is INR 5,000",
     "status": "Original", "note": "private reviewer comment", "name": "secret.pdf"},
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("Groq_API_Keys", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr(semantic, "build_opener", lambda *_: pytest.fail("Unexpected request"))


def response(text="Submit by 15 March 2028", refs=None):
    return {"summary": {"text": text, "refs": [1] if refs is None else refs},
            "actions": [{"text": "Check the EMD", "refs": [2]}], "risks": []}


def mock_provider(monkeypatch, reply):
    monkeypatch.setenv("GROQ_API_KEY", "placeholder")
    monkeypatch.setattr(semantic, "_groq", lambda *_: reply)


def test_local_hindi_query():
    result = semantic.summarize(ITEMS, "hi", "ईएमडी कितनी है?")
    assert result["mode"] == "local"
    assert "संबंधित" in result["summary"]
    assert result["actions"][0]["refs"] == [2]
    assert not result["risks"]


def test_empty_or_unrelated_questions():
    assert not semantic.summarize([], "hi")["summaryRefs"]
    result = semantic.summarize(ITEMS, "en", "What is the weather?")
    assert not result["actions"] and not result["risks"]


def test_remote_hindi_reply(monkeypatch):
    mock_provider(monkeypatch, response("ईएमडी INR 5,000 है।", [2]))
    result = semantic.summarize(ITEMS, "Hindi", "EMD?")
    assert result["mode"] == "ai"
    assert result["summaryRefs"] == [2]


@pytest.mark.parametrize("bad_response", [
    response(refs=[]), response(refs=[True]), response(refs=[99]),
    response("EMD is INR 5,000", [1]), response("Submit by 19 March 2028"),
    {"summary": 55}, [], None, response("https://example.org")
])
def test_bad_responses_fall_back(monkeypatch, bad_response):
    mock_provider(monkeypatch, bad_response)
    result = semantic.summarize(ITEMS, "en")
    assert result["mode"] == "local"
    assert result["risks"][0]["refs"] == [1]


def test_unknown(monkeypatch):
    mock_provider(monkeypatch, {"unknown": True})
    result = semantic.summarize(ITEMS, "en", "Is the buyer exempt?")
    assert result["mode"] == "ai" and result["summaryRefs"] == []
    assert not result["actions"] and not result["risks"]


def test_bounded_request_no_metadata(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            assert request.full_url == semantic.ENDPOINT and timeout < 30
            messages = json.loads(request.data)["messages"]
            context = json.loads(messages[-1]["content"])
            assert "private reviewer" not in str(context)
            assert "secret.pdf" not in str(context)
            assert "@example.org" not in str(context)
            assert len(context["findings"]) <= semantic.MAX_ITEMS
            assert len(json.dumps(context["findings"])) <= semantic.MAX_CONTEXT
            payload = {"choices": [{"message": {"content": json.dumps(response("EMD is INR 5,000", [2]))}}]}
            return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setenv("GROQ_API_KEY", "placeholder")
    monkeypatch.setattr(semantic, "build_opener", lambda *_: Opener())
    result = semantic.summarize(ITEMS * 100, "en", "EMD for user@example.org?")
    assert result["mode"] == "ai"
    assert "of 200" in result["notice"]


def test_errors_do_not_leak(monkeypatch):
    def timeout(*args):
        raise TimeoutError("provider details")

    monkeypatch.setenv("GROQ_API_KEY", "placeholder")
    monkeypatch.setattr(semantic, "_groq", timeout)
    result = semantic.summarize(ITEMS, "en")
    assert result["mode"] == "local" and "provider details" not in str(result)


def test_invalid_inputs():
    with pytest.raises(ValueError):
        semantic.summarize(ITEMS, "en", "q" * 501)
    with pytest.raises(ValueError):
        semantic.summarize(ITEMS, "de")


def test_production_alias_targets_groq(monkeypatch):
    monkeypatch.setenv("Groq_API_Keys", "alias-placeholder")
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "another-placeholder")

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == semantic.ENDPOINT
            assert request.get_header("Authorization") == "Bearer alias-placeholder"
            payload = {"choices": [{"message": {"content": json.dumps(response())}}]}
            return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(semantic, "build_opener", lambda *_: Opener())
    assert semantic.summarize(ITEMS)["mode"] == "ai"
    monkeypatch.setenv("GROQ_API_KEY", "canonical")
    assert semantic._groq_key() == "canonical"


def test_missing_model_uses_available_groq_model(monkeypatch):
    calls = []

    class Opener:
        def open(self, request, timeout):
            assert request.full_url.startswith("https://api.groq.com/openai/v1/")
            if request.full_url.endswith("/models"):
                return io.BytesIO(b'{"data":[{"id":"openai/gpt-oss-20b","active":true}]}')
            calls.append(json.loads(request.data)["model"])
            if len(calls) == 1:
                raise semantic.HTTPError(request.full_url, 404, "missing", {},
                                         io.BytesIO(b'{"error":{"code":"model_not_found"}}'))
            reply = {"choices": [{"message":{"content":json.dumps(response())}}]}
            return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.delenv("GROQ_MODEL", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "placeholder")
    monkeypatch.setattr(semantic, "build_opener", lambda *_: Opener())
    assert semantic.summarize(ITEMS)["mode"] == "ai"
    assert calls == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_drop_only_unverified_supplementary_claims(monkeypatch):
    reply = response()
    reply["risks"] = [{"text":"Wrong fee of 12345", "refs":[2]}]
    mock_provider(monkeypatch, reply)
    result = semantic.summarize(ITEMS)
    assert result["mode"] == "ai" and not result["risks"]
    assert result["actions"] and "omitted" in result["notice"]
