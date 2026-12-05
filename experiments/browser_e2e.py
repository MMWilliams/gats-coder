"""Public website -> local model -> real browser data entry -> saved spreadsheet.

The operator supplies no scrape selectors or row contents to the model. The
destination's JS evaluation is disabled during the run: data enters through its
textbox and click handlers. The verifier parses the source independently after
the model finishes and checks every saved cell and trusted UI event.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger.browser import Browser, BrowserAgent, LocalOllama, DEFAULT_MODEL

SOURCE = "https://books.toscrape.com/"


class ReferenceParser(HTMLParser):
    """Independent source-of-truth extraction, never provided to the model."""
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.field = [], None, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "article" and "product_pod" in classes:
            self.row = {}
        if self.row is not None:
            if tag == "a" and "title" in attrs:
                self.row["title"] = attrs["title"]
            if "price_color" in classes:
                self.field = "price_gbp"
            if "availability" in classes:
                self.field = "availability"

    def handle_data(self, text):
        if self.row is not None and self.field and text.strip():
            self.row[self.field] = self.row.get(self.field, "") + text.strip()

    def handle_endtag(self, tag):
        if tag == "p":
            self.field = None
        if tag == "article" and self.row is not None:
            self.row["price_gbp"] = float(self.row["price_gbp"].replace("\u00a3", ""))
            self.rows.append(self.row)
            self.row = None


def serve_spreadsheet(output):
    assets = Path.home() / ".ledger/browser-spreadsheet-runtime/node_modules"
    if not (assets / "jspreadsheet-ce/dist/index.js").is_file():
        raise RuntimeError("Install the demo UI: npm install --prefix ~/.ledger/browser-spreadsheet-runtime jspreadsheet-ce@5.0.4")
    html = Path(__file__).with_name("browser_spreadsheet.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self.send(200, html, "text/html; charset=utf-8")
            allowed = {"/vendor/" + p: assets / p for p in (
                "jspreadsheet-ce/dist/index.js", "jspreadsheet-ce/dist/jspreadsheet.css",
                "jsuites/dist/jsuites.js", "jsuites/dist/jsuites.css")}
            if self.path in allowed:
                kind = "text/javascript" if self.path.endswith(".js") else "text/css"
                return self.send(200, allowed[self.path].read_bytes(), kind)
            self.send(404, b"Not found", "text/plain")

        def do_POST(self):
            if self.path != "/save" or int(self.headers.get("Content-Length", 0)) > 100_000:
                return self.send(400, b'{"error":"Invalid request"}', "application/json")
            try:
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                rows = payload["rows"]
                if not isinstance(rows, list) or not rows or any(len(row) != 3 for row in rows):
                    raise ValueError("Expected three-column spreadsheet rows")
                # This server only persists what the browser's grid submitted.
                # It does not scrape, fix rows, fill cells, or sort on the model's behalf.
                (output / "saved-sheet.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                with (output / "books.csv").open("w", encoding="utf-8-sig", newline="") as file:
                    writer = csv.writer(file)
                    writer.writerow(["title", "price_gbp", "availability"])
                    writer.writerows(rows)
                self.send(200, json.dumps({"rows": len(rows)}).encode(), "application/json")
            except Exception as exc:
                self.send(400, json.dumps({"error": str(exc)}).encode(), "application/json")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


class RecordedBrowser(Browser):
    def __init__(self, output, destination, **kwargs):
        super().__init__(output, **kwargs)
        self.destination = destination
        self.at_destination = False
        self.actions = []

    def call(self, name, arguments):
        if self.at_destination and name in ("browser_evaluate", "data_extract"):
            raise ValueError("For this browser-entry acceptance run use page controls; JavaScript at the spreadsheet is disabled")
        if name == "browser_navigate":
            self.at_destination = arguments.get("url", "").startswith(self.destination)
        if name == "browser_tabs":
            raise ValueError("Use the current tab for this acceptance run")
        result = super().call(name, arguments)
        self.actions.append({"tool": name, "arguments": arguments,
                             "result": result["text"][:20000]})
        (self.data.output / "actions.json").write_text(json.dumps(self.actions, ensure_ascii=False, indent=2), encoding="utf-8")
        return result


def verify_saved(output, expected):
    path = output / "saved-sheet.json"
    if not path.is_file():
        return "No saved spreadsheet file exists. Inspect the page's status and correct the failed entry/save operation."
    saved = json.loads(path.read_text(encoding="utf-8"))
    actual = [[r[0], float(r[1]), r[2]] for r in saved["rows"]]
    if len(actual) != len(expected):
        return f"Saved row count is {len(actual)}, but the source contains {len(expected)} records."
    differences = [name for index, name in enumerate(("title", "price_gbp", "availability"))
                   if [r[index] for r in actual] != [r[index] for r in expected]]
    if differences:
        return f"Saved columns do not match the source in ascending price order: {', '.join(differences)}. Full source values are required."
    for required in ("input", "import", "sort", "save"):
        if not any(e["kind"] == required and e.get("trusted") for e in saved["events"]):
            return f"Missing actual browser interaction: {required}."
    if not (output / "spreadsheet.png").is_file():
        return "The requested screenshot spreadsheet.png is missing."
    return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / "saved-sheet.json").exists():
        raise RuntimeError("Choose a fresh output directory for each independent run")
    model = LocalOllama(args.model)
    model.preflight()
    server, thread = serve_spreadsheet(output)
    destination = f"http://127.0.0.1:{server.server_port}"
    request = (f"Visit {SOURCE} and scrape all 20 books on its first page. "
               "Use full titles, numeric GBP prices, and availability; name the columns "
               "title, price_gbp, availability. Store the rows in a dataset. "
               f"Then navigate the current tab to {destination}. Enter the dataset into "
               "the Spreadsheet data textbox using data_fill with those columns in that order "
               "and a header row. Click Import rows, Sort by price ascending, and Save spreadsheet. "
               "Use browser controls to enter data; do not use JavaScript to alter the spreadsheet. "
               "Confirm the saved row count and take a screenshot named spreadsheet.png.")
    with urllib.request.urlopen(SOURCE, timeout=30) as response:
        source_html = response.read().decode("utf-8")
    reference = ReferenceParser()
    reference.feed(source_html)
    assert len(reference.rows) == 20, "Source page no longer contains the expected 20 demo records"
    expected = [[row["title"], row["price_gbp"], row["availability"]]
                for row in sorted(reference.rows, key=lambda row: row["price_gbp"])]
    try:
        with RecordedBrowser(output, destination, headless=args.headless) as browser:
            agent = BrowserAgent(model, browser, max_tools=35,
                check_complete=lambda: "20 rows match the source, are sorted by price, and were entered and saved through the browser; screenshot saved."
                if not verify_saved(output, expected) else None)
            try:
                feedback = []
                next_request = request
                for attempt in range(1, 4):
                    reply = agent.ask(next_request, progress=lambda line: print(f"attempt {attempt}: {line}", flush=True))
                    print(reply, flush=True)
                    failure = verify_saved(output, expected)
                    feedback.append({"attempt": attempt, "failure": failure})
                    (output / "verifier-feedback.json").write_text(json.dumps(feedback, indent=2), encoding="utf-8")
                    if not failure:
                        break
                    print(f"VERIFIER REJECTED: {failure}", flush=True)
                    shot = output / "spreadsheet.png"
                    if shot.exists():
                        shot.rename(output / f"attempt-{attempt}-spreadsheet.png")
                    # Start the correction with the original task plus only
                    # observed failure evidence, never reference rows/selectors.
                    agent.messages = agent.messages[:1]
                    next_request = request + "\nIndependent verification failed: " + failure + "\nThe browser and datasets still exist. Correct the result and save again."
                assert not failure, failure
            except RuntimeError as exc:
                if hasattr(exc.__cause__, "read"):
                    (output / "local-service-error.txt").write_bytes(exc.__cause__.read())
                raise
            finally:
                (output / "actions.json").write_text(json.dumps(browser.actions, ensure_ascii=False, indent=2), encoding="utf-8")
            # This opt-in demonstration stores public-data evidence. Normal
            # ledger browser sessions still do not save conversations/actions.
            (output / "reply.txt").write_text(reply, encoding="utf-8")
            assert not agent.exhausted, "Model exhausted its task budget"
        saved = json.loads((output / "saved-sheet.json").read_text(encoding="utf-8"))
        actual = [[row[0], float(row[1]), row[2]] for row in saved["rows"]]
        assert actual == expected, "Saved browser grid differs from independently parsed website"
        events = saved["events"]
        for required in ("input", "import", "sort", "save"):
            assert any(event["kind"] == required and event.get("trusted") for event in events), f"Missing trusted browser event: {required}"
        assert (output / "spreadsheet.png").is_file(), "Model did not save the requested screenshot"
        report = {"verified": True, "source": SOURCE, "model": model.model,
                  "utc": datetime.now(timezone.utc).isoformat(), "rows": 20,
                  "price_total_gbp": round(sum(row[1] for row in expected), 2),
                  "all_cells_match_source": True, "trusted_browser_input": True,
                  "trusted_import_sort_save_clicks": True, "output": str(output)}
        (output / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report), flush=True)
        return 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    raise SystemExit(main())
