"""Real MCP/Chromium acceptance check, with isolated temporary lab data.

Run with the Ledger Python runtime:
    python -m experiments.browser_lab.check_ui --output PATH

This is a deterministic integration check, not a local-model success claim.
Task values come from rendered public conversation text. Only UI controls write
task records or replies; the supervisor reads the independent server grader.

Preimplementation acceptance matrix (CONTRACT.md):
* Three seeds change DOM IDs, form order and layout, without changing the round
  or its messages. Evidence: variant metadata and screenshots.
* Synthetic authentication, intake form and confirmation chat use actual
  browser input. Evidence: trusted events plus independent grader pass.
* Refresh preserves the saved record/reply. Evidence: grade and visible chat.
* Temporary loopback server/data isolates the operator's live port 8877.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import urllib.request

from experiments.browser_lab.runner import act, json_result, lab_browser, observe
from experiments.browser_lab.server import create_server


VARIANT_JS = r"""() => {
 const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
 return {
   url:location.href,bodyClass:document.body.className,bodyData:{...document.body.dataset},
   layoutSeed:document.querySelector('[data-layout-seed]')?.dataset.layoutSeed,
   layoutVariant:document.querySelector('[data-layout-variant]')?.dataset.layoutVariant,
   roundId:document.querySelector('[data-round-id]')?.dataset.roundId,
   ids:[...document.querySelectorAll('input,select,textarea')].map(el=>el.id),
   fields:[...document.querySelectorAll('input,select,textarea')].filter(visible).map(el=>({
     label:el.getAttribute('aria-label') || [...(el.labels||[])].map(x=>x.innerText).join(' '),
     id:el.id,tag:el.tagName,type:el.type,
     rect:{x:Math.round(el.getBoundingClientRect().x),y:Math.round(el.getBoundingClientRect().y),
           width:Math.round(el.getBoundingClientRect().width)}})),
   layout:[...document.querySelectorAll('main,nav,aside,header')].filter(visible).map(el=>({
     tag:el.tagName,class:el.className,x:Math.round(el.getBoundingClientRect().x),
     y:Math.round(el.getBoundingClientRect().y),width:Math.round(el.getBoundingClientRect().width)}))
 };
}"""


class UI:
    def __init__(self, browser, base):
        self.browser, self.base, self.version = browser, base, 0
        self.actions = []
        self.events = []

    def observe(self):
        self.version += 1
        return observe(self.browser, self.version)

    def wait(self, predicate, description, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            observation = self.observe()
            if predicate(observation):
                return observation
            time.sleep(0.05)
        raise AssertionError(f"Timed out waiting for {description}: {observation['text'][:3000]}")

    def do(self, action, label, value="", *, contains=False):
        observation = self.observe()
        candidates = [c for c in observation["controls"] if not c["disabled"] and (
            re.search(label, " ".join(c["label"].split()), re.I) if contains else c["label"].strip() == label)]
        if action == "type":
            candidates = [c for c in candidates if c["tag"] in ("input", "textarea")]
        elif action == "select":
            candidates = [c for c in candidates if c["tag"] == "select"]
        else:
            candidates = [c for c in candidates if c["tag"] in ("button", "a")]
        assert len(candidates) == 1, (action, label, [c["label"] for c in candidates], observation)
        control = candidates[0]
        if action == "select":
            options = [o for o in control["options"] if not o["disabled"] and
                       (value == o["value"] or value == o["label"] or value in o["label"])]
            assert len(options) == 1, (label, value, control["options"])
            value = options[0]["value"]
        decision = {"action": action, "target": control["ref"], "value": value, "source": "", "notes": ""}
        result = act(self.browser, decision, observation, None, "ui-check", self.base)
        self.actions.append({"action": action, "label": control["label"],
                             "value": "[synthetic password]" if control.get("type") == "password" else value,
                             "result": result["result"]})
        return result

    def collect_events(self):
        self.events.extend(json_result(self.browser.call("browser_evaluate", {"function":
            "() => {const events=window.__ledgerLabEvents||[];window.__ledgerLabEvents=[];return events;}"})))

    def navigate(self, seed):
        if self.version:
            self.collect_events()
        result = self.browser.call("browser_navigate", {"url": f"{self.base}/arena?seed={seed}"})
        assert not result["text"].startswith("TOOL ERROR"), result["text"]
        return self.wait(lambda o: any(c["label"] == "Username" for c in o["controls"]) or
                         len(o["controls"]) > 4, "arena loaded")

    def screenshot(self, filename):
        result = self.browser.call("browser_take_screenshot", {"filename": filename, "fullPage": True})
        assert not result["text"].startswith("TOOL ERROR"), result["text"]


def api(base, path):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(base + path, timeout=10) as response:
        return json.load(response)


def open_chat(ui):
    observation = ui.observe()
    if not any("riley.delivery" in c["label"] for c in observation["controls"]):
        ui.do("click", r"^(Chats?|Messages?|Conversations?|Inbox)( \d+)?$", contains=True)
    ui.wait(lambda o: any("riley.delivery" in c["label"] for c in o["controls"]), "chat thread buttons")
    ui.do("click", r"Riley Chen.*riley\.delivery", contains=True)
    return ui.wait(lambda o: o.get("conversation") and o["conversation"]["handle"] == "riley.delivery", "Riley conversation")


def open_requests(ui):
    ui.do("click", r"^(Requests?|Request desk|Order desk|Submissions|Orders?|Deliveries|Service desk)$", contains=True)
    return ui.wait(lambda o: any(c["label"] in ("Contact", "Customer name", "Request ID") for c in o["controls"]), "request form")


def intake_values(text):
    # Parse the visible source grammar, never import server-private expectations.
    match = re.search(r"Please create a request for (\d+) (.*?) units for me, (.*?)\. Email: (.*?)\. "
                      r"Deliver to (.*?) by (\d{4}-\d{2}-\d{2})\. Priority: (.*?)\. Status: (.*?)\. "
                      r"Notes: (.*?)\. After saving", text, re.S)
    assert match, f"Visible intake message could not be parsed: {text}"
    quantity, item, customer, email, address, due, priority, status, notes = match.groups()
    return {"Contact": customer, "Customer name": customer, "Email": email, "Item": item,
            "Quantity": quantity, "Priority": priority, "Due date": due,
            "Delivery address": address, "Notes": notes, "Status": status}


def fill_request(ui, values):
    filled = set()
    for _ in range(5):
        observation = ui.observe()
        labels = [c["label"] for c in observation["controls"] if c["label"] in values]
        assert labels, "Current request page has no controls with the contracted accessible field labels"
        # A contact select may populate details; inspect again after every action.
        if "Contact" in labels:
            labels = ["Contact"] + [label for label in labels if label != "Contact"]
        for label in labels:
            control = next(c for c in ui.observe()["controls"] if c["label"] == label)
            ui.do("select" if control["tag"] == "select" else "type", label, values[label])
            filled.add(label)
        observation = ui.observe()
        if any(c["label"] == "Next" for c in observation["controls"]):
            ui.do("click", "Next")
            ui.wait(lambda o: any(c["label"] in values and c["label"] not in labels for c in o["controls"]), "next form page")
        else:
            assert filled == set(values), (filled, values)
            ui.do("click", "Submit request")
            observation = ui.wait(lambda o: bool(re.search(r"\bR-[A-Za-z0-9-]+", o["text"])), "saved request ID")
            ids = set(re.findall(r"\bR-[A-Za-z0-9-]+", observation["text"]))
            assert len(ids) == 1, ids
            return ids.pop()
    raise AssertionError("Request form did not reach submit within five pages")


def run(output, *, headless=False, seeds=(7, 31, 90)):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "kind": "deterministic real-browser integration; no model", "started": datetime.now(timezone.utc).isoformat(), "seeds": list(seeds)}
    ui = None
    try:
        with tempfile.TemporaryDirectory(prefix="ledger-lab-ui-check-") as temporary:
            server = create_server(port=0, data_dir=temporary)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            report.update(base_url=base, isolated_temporary_data=True)
            try:
                baseline = api(base, "/api/state")
                report["round_id"] = baseline["round"]["id"]
                assert not baseline["authenticated"] and not baseline["threads"]
                with lab_browser(output, headless=headless) as browser:
                    ui = UI(browser, base)
                    ui.navigate(seeds[0])
                    ui.screenshot("login.png")
                    for label, key in (("Username", "username"), ("Password", "password")):
                        ui.do("type", label, baseline["credentials"][key])
                    ui.do("click", "Sign in")
                    ui.wait(lambda o: not any(c["label"] == "Username" for c in o["controls"]), "authenticated arena")
                    variants, sources = [], []
                    for index, seed in enumerate(seeds):
                        if index:
                            ui.navigate(seed)
                        source = open_chat(ui)["conversation"]["text"]
                        sources.append(source)
                        open_requests(ui)
                        variants.append({"seed": seed, **json_result(browser.call("browser_evaluate", {"function": VARIANT_JS}))})
                        ui.screenshot(f"variant-{seed}.png")
                        assert api(base, "/api/state")["round"]["id"] == report["round_id"]
                    report["variants"] = variants
                    assert len(set(sources)) == 1, "Presentation refresh changed visible source messages"
                    assert len({tuple(v["ids"]) for v in variants}) == len(seeds), "IDs did not change across seeds"
                    assert len({tuple(f["label"] for f in v["fields"]) for v in variants}) > 1, "Form field order did not vary"
                    assert len({json.dumps(v["layout"], sort_keys=True) for v in variants}) > 1, "Layout geometry did not vary"
                    values = intake_values(sources[0])
                    report["visible_source"] = sources[0]
                    report["submitted_from_source"] = values
                    record_id = fill_request(ui, values)
                    report["record_id"] = record_id
                    ui.screenshot("request-saved.png")
                    open_chat(ui)
                    reply = f"Saved request {record_id} for {values['Item']}."
                    ui.do("type", "Message", reply)
                    ui.do("click", "Send message")
                    ui.wait(lambda o: reply in (o.get("conversation") or {}).get("text", ""), "saved chat confirmation")
                    grade = api(base, "/api/grade")
                    report["grade"] = grade
                    assert grade["round_id"] == report["round_id"] and grade["passed"], grade
                    ui.navigate(seeds[-1] + 1)
                    after = open_chat(ui)
                    assert reply in after["conversation"]["text"], "Refresh lost the saved chat reply"
                    assert api(base, "/api/grade")["passed"], "Refresh lost saved task data"
                    ui.screenshot("completed-chat.png")
                    ui.collect_events()
                    assert all(any(e["kind"] == kind and e["trusted"] for e in ui.events) for kind in ("input", "click", "change", "submit")), ui.events
                    report["trusted_events"] = {kind: sum(e["kind"] == kind and e["trusted"] for e in ui.events) for kind in ("input", "click", "change", "submit")}
                    report["server_events"] = api(base, "/api/events")
                    report["passed"] = True
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
                server.store.close()
    except BaseException as error:
        report["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        if ui:
            (output / "actions.json").write_text(json.dumps(ui.actions, indent=2), encoding="utf-8")
            (output / "trusted-events.json").write_text(json.dumps(ui.events, indent=2), encoding="utf-8")
        report["finished"] = datetime.now(timezone.utc).isoformat()
        (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    result = run(args.output, headless=args.headless)
    print(json.dumps({"passed": result["passed"], "round_id": result["round_id"], "output": str(args.output)}), flush=True)


if __name__ == "__main__":
    main()
