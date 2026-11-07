from copy import deepcopy
import io
import json
import time
from types import SimpleNamespace
import urllib.error
import urllib.request

import pytest

from ledger.browser import Browser, BrowserAgent, LocalOllama, runtime_ready
from experiments.browser_transport_diagnostic import (
    ARMS, Fixture, LoggedModel, PrimitiveBrowser, TITLE, evaluate, tools,
)


def correct_state():
    return {"cards": [{"id": "CARD-a1b2c3", "title": TITLE}],
            "messages": [{"recipient": "Casey", "text": "Saved CARD-a1b2c3."}],
            "events": [{"kind": "save"}, {"kind": "send"}]}


def test_clean_pass_requires_real_work_and_model_final():
    state = correct_state()
    assert evaluate(state, "model_final", "Finished")["clean_pass"]
    for stop in ("resource_limit", "time_limit", "model_or_service_error"):
        result = evaluate(state, stop, "Stopped")
        assert result["application_pass"] and not result["clean_pass"]
    assert not evaluate(state, "model_final", "")["clean_pass"]


@pytest.mark.parametrize("fault", [
    "wrong_title", "duplicate_card", "duplicate_message", "no_card",
    "no_message", "fabricated_id", "partial_id", "wrong_recipient", "send_before_save",
])
def test_evaluation_rejects_original_failure_modes(fault):
    state = correct_state()
    if fault == "wrong_title":
        state["cards"][0]["title"] = "Other title"
    elif fault == "duplicate_card":
        state["cards"].append(deepcopy(state["cards"][0]))
    elif fault == "duplicate_message":
        state["messages"].append(deepcopy(state["messages"][0]))
    elif fault == "no_card":
        state["cards"] = []
    elif fault == "no_message":
        state["messages"] = []
    elif fault == "fabricated_id":
        state["messages"][0]["text"] = "Saved CARD-invented"
    elif fault == "partial_id":
        state["messages"][0]["text"] = "Saved CARD-a1b2c3-extra"
    elif fault == "wrong_recipient":
        state["messages"][0]["recipient"] = "Other person"
    elif fault == "send_before_save":
        state["events"].reverse()
    assert not evaluate(state, "model_final", "Finished")["clean_pass"]


def test_fixture_has_no_success_guard_or_deduplication():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with Fixture() as fixture:
        def post(path, data):
            request = urllib.request.Request(fixture.url.replace("/arena", path),
                data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
            with opener.open(request) as response:
                return json.load(response)
        first = post("/save", {"title": TITLE})
        second = post("/save", {"title": TITLE})
        assert first["id"] != second["id"]
        post("/send", {"text": first["id"]})
        post("/send", {"text": first["id"]})
        state = fixture.snapshot()
        assert len(state["cards"]) == len(state["messages"]) == 2
        assert [e["kind"] for e in state["events"]] == ["save", "save", "send", "send"]
        assert not evaluate(state, "model_final", "Finished")["clean_pass"]


@pytest.mark.parametrize("arm", ARMS)
def test_arm_handoff_preserves_or_explicitly_drops_reasoning(tmp_path, monkeypatch, arm):
    original = {"role": "assistant", "content": "", "thinking": "Own model state",
                "reasoning_content": "Provider state",
                "tool_calls": [{"function": {"name": "browser_snapshot", "arguments": {}}}]}
    monkeypatch.setattr(LocalOllama, "chat", lambda *args: original)
    client = LoggedModel(tmp_path, time.monotonic() + 10, arm)
    actual = client.chat([], tools())
    if arm == "legacy_drop_thinking":
        assert "thinking" not in actual and "reasoning_content" not in actual
    else:
        assert actual == original
    assert "thinking" in original
    assert json.loads((tmp_path / "agent-responses.jsonl").read_text())["message"] == actual
    assert client.json_tools == (arm == "preserved_json")


def test_http_error_logging_does_not_consume_fallback_stream(tmp_path, monkeypatch):
    body = io.BytesIO(b'{"error":"invalid tool call arguments"}')
    error = urllib.error.HTTPError("http://127.0.0.1:11434/api/chat", 500, "error", {}, body)
    def failure(*args):
        raise RuntimeError("Local service error") from error
    monkeypatch.setattr(LocalOllama, "request", failure)
    client = LoggedModel(tmp_path, time.monotonic() + 10, "preserved_native")
    with pytest.raises(RuntimeError):
        client.request("/api/chat", {"messages": []})
    assert body.tell() == 0
    assert json.loads((tmp_path / "model-calls.jsonl").read_text())["http_status"] == 500


def test_expired_action_and_unknown_tools_do_not_reach_browser(tmp_path):
    calls = []
    browser = SimpleNamespace(call=lambda *args: calls.append(args))
    backend = PrimitiveBrowser(browser, "http://127.0.0.1:1234/arena", tmp_path, deadline=0)
    assert "BudgetExpired" in backend.call("browser_click", {"target": "d1"})["text"]
    backend.deadline = float("inf")
    assert "Unknown tool" in backend.call("fill_plan", {})["text"]
    assert "URL outside" in backend.call("browser_navigate", {"url": "http://example.com"})["text"]
    assert not calls


def test_actual_agent_uses_one_prompt_and_only_model_final(tmp_path):
    requests = []
    replies = iter([
        {"role": "assistant", "thinking": "Read current page",
         "tool_calls": [{"function": {"name": "browser_snapshot", "arguments": {}}}]},
        {"role": "assistant", "thinking": "I have inspected the result", "content": "Finished"},
    ])
    def chat(messages, contract):
        requests.append(deepcopy(messages))
        return next(replies)
    backend = SimpleNamespace(tools=tools(), call=lambda *args: {"text": '{"observation":{"text":"Saved and sent"}}'})
    agent = BrowserAgent(SimpleNamespace(chat=chat, vision=False), backend, max_tools=12)
    assert agent.check_complete is None
    assert agent.ask("Do the visible task") == "Finished"
    assert len(requests) == 2
    assert [m["content"] for m in agent.messages if m["role"] == "user"] == ["Do the visible task"]
    assert requests[1][2]["thinking"] == "Read current page"
    assert agent.messages[-1]["thinking"] == "I have inspected the result"


def test_real_chromium_fixture_save_send_and_stable_controls(tmp_path):
    if not runtime_ready():
        pytest.skip("Optional browser runtime is not installed")
    with Fixture() as fixture, Browser(tmp_path, headless=True) as browser:
        backend = PrimitiveBrowser(browser, fixture.url, tmp_path)
        initial = json.loads(backend.call("browser_navigate", {"url": fixture.url})["text"])["observation"]
        refs = {c["label"]: c["ref"] for c in initial["controls"]}
        assert TITLE in initial["text"] and len(refs) == 4
        backend.call("browser_snapshot", {})
        assert not fixture.snapshot()["events"]
        backend.call("browser_type", {"target": refs["Card title"], "value": TITLE})
        saved = json.loads(backend.call("browser_click", {"target": refs["Save card"]})["text"])["observation"]
        card = fixture.snapshot()["cards"][0]
        assert card["id"] in saved["text"] and card["title"] == TITLE
        assert refs == {c["label"]: c["ref"] for c in saved["controls"]}
        backend.call("browser_type", {"target": refs["Message"], "value": "Saved " + card["id"]})
        delivered = json.loads(backend.call("browser_click", {"target": refs["Send message"]})["text"])["observation"]
        assert "You: Saved " + card["id"] in delivered["text"]
        assert evaluate(fixture.snapshot(), "model_final", "Finished")["clean_pass"]
        assert {t["function"]["name"] for t in backend.tools} == {
            "browser_navigate", "browser_snapshot", "browser_type", "browser_click"}
