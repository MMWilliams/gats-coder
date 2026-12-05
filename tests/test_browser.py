"""Privacy boundaries, lossless datasets, and bounded native tool calling."""
import csv
import io
import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from ledger.browser import (BrowserAgent, Datasets, LocalOllama, local_url,
                            safe_filename)


@pytest.mark.parametrize("url", ["https://example.com", "http://192.168.1.1:11434",
    "http://127.0.0.1.evil.test", "file:///tmp/model", "http://user@127.0.0.1",
    "http://@127.0.0.1", "http://127.0.0.1/v1", "http://127.0.0.1?key=x",
    "http://0.0.0.0:11434", "http://[::ffff:192.168.1.1]"])
def test_reject_nonlocal_or_ambiguous_origins(url):
    with pytest.raises(ValueError):
        local_url(url)


def test_loopback_origin_normalized():
    assert local_url("http://localhost:11434/") == "http://127.0.0.1:11434"
    assert local_url("http://[::1]:11434") == "http://[::1]:11434"


@pytest.fixture
def http_service():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            seen.append((self.path, dict(self.headers), json.loads(body)))
            if self.path == "/redirect":
                self.send_response(307)
                self.send_header("Location", "/stolen")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", seen
    server.shutdown()
    server.server_close()
    thread.join()


def test_local_transport_ignores_proxy_and_credentials_and_refuses_redirect(http_service, monkeypatch):
    origin, seen = http_service
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-send-this")
    client = LocalOllama(base_url=origin)
    assert client.request("/ok", {"prompt": "private text"}) == {"ok": True}
    assert not any(k.lower() in ("authorization", "proxy-authorization") for k in seen[0][1])
    assert "do-not-send-this" not in str(seen)
    with pytest.raises(RuntimeError, match="redirects are disabled"):
        client.request("/redirect", {"prompt": "private text"})
    assert [entry[0] for entry in seen] == ["/ok", "/redirect"]


@pytest.mark.parametrize("info", [
    {"details": {"format": "gguf"}, "remote_host": "https://cloud.example", "capabilities": ["tools"]},
    {"details": {"format": "gguf"}, "remote_model": "cloud", "capabilities": ["tools"]},
    {"details": {}, "capabilities": ["tools"]},
    {"details": {"format": "gguf"}, "capabilities": ["completion"]},
])
def test_preflight_fails_closed_for_cloud_or_incompatible_models(info):
    client = LocalOllama()
    client.request = lambda *args: info
    with pytest.raises(RuntimeError):
        client.preflight()


def test_native_tools_and_no_thinking_payload():
    client = LocalOllama()
    seen = []
    client.request = lambda path, payload: (seen.append((path, payload)) or {
        "message": {"role": "assistant", "content": "ok"}})
    schema = [{"type": "function", "function": {"name": "example", "parameters": {"type": "object"}}}]
    client.chat([{"role": "user", "content": "hello"}], schema)
    assert seen[0][0] == "/api/chat"
    assert seen[0][1]["tools"] == schema
    assert seen[0][1]["think"] is False
    assert seen[0][1]["stream"] is False


def test_invalid_native_tool_arguments_recover_on_same_local_model():
    client = LocalOllama()
    seen = []

    def request(path, payload):
        seen.append(payload)
        if "tools" in payload:
            error = urllib.error.HTTPError(client.base_url, 500, "error", {},
                io.BytesIO(b'{"error":"llama-server returned invalid tool call arguments"}'))
            raise RuntimeError("Local Ollama returned HTTP 500") from error
        return {"message": {"content": '{"tool":"browser_snapshot","arguments":{}}'}}

    client.request = request
    tools = [{"type": "function", "function": {"name": "browser_snapshot", "parameters": {"type": "object"}}}]
    reply = client.chat([{"role": "system", "content": "stay local"}, {"role": "user", "content": "look"}], tools)
    assert reply["tool_calls"][0]["function"]["name"] == "browser_snapshot"
    assert client.json_tools
    branches = seen[-1]["format"]["oneOf"]
    assert len(branches) == 2
    assert branches[0]["properties"]["tool"]["enum"] == ["browser_snapshot"]
    assert branches[0]["properties"]["arguments"] == tools[0]["function"]["parameters"]
    assert set(branches[1]["properties"]) == {"answer"}
    assert "tools" not in seen[-1]
    assert all(p["model"] == client.model for p in seen)


@pytest.mark.parametrize("name", ["../escape.json", "C:\\escape.json", "a/b.csv", "/a.csv",
    "a:stream.json", "NUL.csv", "CON", "a.csv.", "a.csv ", "", ".hidden"])
def test_filename_cannot_escape_or_address_device(name):
    with pytest.raises(ValueError):
        safe_filename(name)


def test_dataset_sort_dedupe_columns_and_exact_json_csv(tmp_path):
    data = Datasets(tmp_path)
    data.collect("items", [{"name": "Zoe", "price": 12, "id": 1},
                           {"name": "Amy", "price": 3, "id": 2}])
    data.collect("items", [{"name": "Zoe", "price": 12, "id": 1}], append=True)
    result = data.export("items", "items.json", columns=["name", "price"],
                         sort_by="price", unique_by=["id"])
    expected = [{"name": "Amy", "price": 3}, {"name": "Zoe", "price": 12}]
    assert result["rows"] == 2
    assert json.loads((tmp_path / "items.json").read_text()) == expected
    data.export("items", "items.csv", columns=["name", "price"], sort_by="price", unique_by=["id"])
    with (tmp_path / "items.csv").open(encoding="utf-8-sig", newline="") as file:
        assert list(csv.DictReader(file)) == [{"name": "Amy", "price": "3"}, {"name": "Zoe", "price": "12"}]
    with pytest.raises(FileExistsError):
        data.export("items", "items.json")
    assert json.loads((tmp_path / "items.json").read_text()) == expected


def test_csv_formulas_neutralized_without_corrupting_json_or_numbers(tmp_path):
    data = Datasets(tmp_path)
    rows = [{"=header": "  =SUM(1,2)", "n": -12, "other": "\t@evil"}]
    data.collect("items", rows)
    data.export("items", "formulas.csv")
    with (tmp_path / "formulas.csv").open(encoding="utf-8-sig", newline="") as file:
        assert list(csv.reader(file)) == [["'=header", "n", "other"], ["'  =SUM(1,2)", "-12", "'\t@evil"]]
    data.export("items", "formulas.json")
    assert json.loads((tmp_path / "formulas.json").read_text()) == rows


def test_dataset_rejects_invalid_rows_without_destroying_previous_data(tmp_path):
    data = Datasets(tmp_path)
    data.collect("rows", [{"x": 1}])
    for rows in ("bad", [1], [{"nested": {"x": 1}}], [{"x": float("nan")} ]):
        with pytest.raises(ValueError):
            data.collect("rows", rows)
    assert data.rows["rows"] == [{"x": 1}]
    with pytest.raises(ValueError):
        data.export("rows", "out.csv", sort_by="missing")
    assert not (tmp_path / "out.csv").exists()


def test_browser_input_serializes_rows_without_model_transcription(tmp_path):
    data = Datasets(tmp_path)
    data.collect("rows", [{"name": "A, B", "price": 12}, {"name": "=formula", "price": 3}])
    assert data.delimited("rows") == "name\tprice\nA, B\t12\n'=formula\t3\n"
    assert data.delimited("rows", columns=["price"], include_headers=False) == "12\n3\n"
    with pytest.raises(ValueError):
        data.delimited("rows", columns=["missing"])


def tool(name, arguments=None):
    return {"function": {"name": name, "arguments": arguments or {}}}


def test_native_tool_loop_recovers_and_delivers_images():
    replies = iter([{"tool_calls": [tool("bad")]}, {"tool_calls": [tool("shot")]}, {"content": "done"}])
    seen, called = [], []

    def chat(messages, tools):
        seen.append(json.loads(json.dumps(messages)))
        return next(replies)

    def call(name, arguments):
        called.append(name)
        if name == "bad":
            raise ValueError("stale target")
        return {"text": "screenshot", "images": ["image-base64"]}

    model = SimpleNamespace(chat=chat, vision=True)
    browser = SimpleNamespace(call=call, tools=[{"schema": "present"}])
    agent = BrowserAgent(model, browser)
    assert agent.ask("look") == "done"
    assert called == ["bad", "shot"]
    assert "stale target" in seen[1][-1]["content"]
    assert seen[2][-1]["images"] == ["image-base64"]
    assert not agent.exhausted


def test_batch_and_repeated_calls_cannot_exceed_limit():
    called = []
    model = SimpleNamespace(vision=False, chat=lambda *args: {
        "tool_calls": [tool("x"), tool("x"), tool("x")]})
    browser = SimpleNamespace(tools=[], call=lambda *args: (called.append(args) or {"text": "ok"}))
    agent = BrowserAgent(model, browser, max_tools=2)
    assert "task may be incomplete" in agent.ask("do work")
    assert len(called) == 2
    assert agent.exhausted
    assert "action not executed" in agent.messages[-1]["content"]


def test_context_limit_does_not_silently_drop_user_request():
    model = SimpleNamespace(chat=lambda *args: pytest.fail("must not send oversized context"))
    agent = BrowserAgent(model, SimpleNamespace(tools=[]), context_chars=10)
    assert "Context limit" in agent.ask("keep this task")
    assert agent.messages[-1]["content"] == "keep this task"


def test_old_snapshots_compact_but_user_instructions_and_recent_state_survive():
    agent = BrowserAgent(SimpleNamespace(), SimpleNamespace(tools=[]))
    agent.messages += [{"role": "user", "content": "Keep every title exactly"}]
    snapshot = "### Page\n- Page URL: https://example.com\n### Snapshot\n- status [ref=e1]: Save failed\n" + "x" * 4000
    agent.messages += [{"role": "tool", "content": snapshot, "images": ["pixels"]} for _ in range(3)]
    agent._compact_observations()
    assert agent.messages[1]["content"] == "Keep every title exactly"
    assert "Save failed" in agent.messages[2]["content"]
    assert len(agent.messages[2]["content"]) < 1000
    assert "images" not in agent.messages[2]
    assert agent.messages[-1]["content"] == snapshot
    assert agent.messages[-1]["images"] == ["pixels"]


def test_cli_browser_is_explicit_and_ignores_cloud_defaults():
    from ledger.cli import build_parser
    args = build_parser().parse_args(["browser", "--headless", "--ask", "hello"])
    assert args.base_url == "http://127.0.0.1:11434"
    assert args.model == "qwen3.5-9b-uncensored:latest"
    assert not hasattr(args, "backend")
