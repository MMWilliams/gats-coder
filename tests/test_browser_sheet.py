"""Check the local spreadsheet destination independently of any model."""
import json
from pathlib import Path

import pytest

from experiments.browser_e2e import serve_spreadsheet
from ledger.browser import Browser, runtime_ready

pytestmark = pytest.mark.skipif(
    not runtime_ready() or not (Path.home() / ".ledger/browser-spreadsheet-runtime/node_modules/jspreadsheet-ce").exists(),
    reason="optional local browser/spreadsheet demo runtimes not installed")


def test_dataset_typed_into_grid_and_saved_by_real_browser(tmp_path):
    server, thread = serve_spreadsheet(tmp_path)
    try:
        with Browser(tmp_path, headless=True) as browser:
            browser.call("browser_navigate", {"url": f"http://127.0.0.1:{server.server_port}"})
            empty = browser.call("browser_click", {"target": "#sort"})["text"]
            assert "Sorted 0 rows" in empty, empty
            browser.data.collect("demo", [
                {"title": "Zebra", "price_gbp": 12.5, "availability": "In stock"},
                {"title": "Alpha", "price_gbp": 3.25, "availability": "In stock"}])
            result = browser.call("data_fill", {"dataset": "demo", "target": "#paste"})
            assert not result["text"].startswith("TOOL ERROR")
            browser.call("browser_click", {"target": "#import"})
            browser.call("browser_click", {"target": "#sort"})
            browser.call("browser_click", {"target": "#save"})
            status = browser.call("browser_snapshot", {})["text"]
            assert "Saved 2 rows" in status, status
        saved = json.loads((tmp_path / "saved-sheet.json").read_text(encoding="utf-8"))
        assert [[r[0], float(r[1]), r[2]] for r in saved["rows"]] == [
            ["Alpha", 3.25, "In stock"], ["Zebra", 12.5, "In stock"]]
        assert all(any(e["kind"] == kind and e["trusted"] for e in saved["events"])
                   for kind in ("input", "import", "sort", "save"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
