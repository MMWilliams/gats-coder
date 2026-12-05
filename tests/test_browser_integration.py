"""Real Chromium + real MCP. No network sites, model, or browser mocks."""
import csv
import json

import pytest

from experiments.browser_fixture import EXPECTED, serve
from ledger.browser import Browser, runtime_ready, json_tool_schema

pytestmark = pytest.mark.skipif(not runtime_ready(),
                               reason="optional browser runtime: ledger browser --install")


def checked(browser, name, arguments):
    result = browser.call(name, arguments)
    assert not result["text"].startswith("TOOL ERROR"), result["text"]
    return result


def test_real_browser_form_extraction_tabs_screenshot_and_isolation(tmp_path):
    with serve() as url:
        with Browser(tmp_path, headless=True) as browser:
            scratch = browser.scratch
            proc = browser.server._proc
            # The product CLI uses the live MCP registry, not only the lab's
            # smaller tool list. Every offered tool must retain an action branch.
            branches = json_tool_schema(browser.tools)['oneOf']
            assert len(branches) == len(browser.tools) + 1
            assert {b['properties']['tool']['enum'][0] for b in branches[:-1]} == {
                t['function']['name'] for t in browser.tools}
            page = checked(browser, "browser_navigate", {"url": url})
            # Automatic snapshots must be inline, with live element targets.
            assert 'textbox "Search"' in page["text"]
            assert "[ref=" in page["text"]
            checked(browser, "browser_type", {"target": "#query", "text": "Asp"})
            checked(browser, "browser_click", {"target": "button"})
            page = checked(browser, "browser_snapshot", {})
            assert "Showing 1 rows" in page["text"]
            checked(browser, "browser_type", {"target": "#query", "text": ""})
            checked(browser, "browser_select_option", {"target": "#region", "values": ["North"]})
            checked(browser, "browser_click", {"target": "button"})
            collected = checked(browser, "data_extract", {"dataset": "inventory", "function":
                "() => Array.from(document.querySelectorAll('tbody tr')).map(r => ({name:r.cells[0].textContent, region:r.cells[1].textContent, price:Number(r.cells[2].textContent)}))"})
            assert json.loads(collected["text"])["rows"] == 3
            for filename in ("inventory.json", "inventory.csv"):
                saved = checked(browser, "data_export", {"dataset": "inventory", "filename": filename,
                    "columns": ["name", "region", "price"], "sort_by": "price", "unique_by": ["name"]})
                assert json.loads(saved["text"])["rows"] == 2
            assert json.loads((tmp_path / "inventory.json").read_text()) == EXPECTED
            with (tmp_path / "inventory.csv").open(encoding="utf-8-sig", newline="") as file:
                assert list(csv.DictReader(file)) == [
                    {"name": "Aspen", "region": "North", "price": "3"},
                    {"name": "Cedar", "region": "North", "price": "12"}]
            shot = checked(browser, "browser_take_screenshot", {"filename": "inventory.png", "scale": "css"})
            assert shot["images"]
            assert (tmp_path / "inventory.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            checked(browser, "browser_evaluate", {"function": "() => {document.cookie='session=private'; localStorage.setItem('test','private'); return true;}"})
            checked(browser, "browser_tabs", {"action": "new", "url": url + "/details"})
            tabs = checked(browser, "browser_tabs", {"action": "list"})
            assert "Details" in tabs["text"]
            assert "Ledger browser fixture" in tabs["text"]
            with pytest.raises(ValueError, match="Unknown browser tool"):
                browser.call("browser_run_code_unsafe", {"code": "() => process.env"})
            with pytest.raises(ValueError):
                browser.call("browser_snapshot", {"filename": "../outside.yml"})
        assert proc.poll() is not None
        assert not scratch.exists()
        assert sorted(p.name for p in tmp_path.iterdir()) == ["inventory.csv", "inventory.json", "inventory.png"]
        with Browser(tmp_path, headless=True) as browser:
            checked(browser, "browser_navigate", {"url": url})
            state = checked(browser, "browser_evaluate", {"function": "() => ({cookie:document.cookie, saved:localStorage.getItem('test')})"})
            assert '"cookie": ""' in state["text"]
            assert '"saved": null' in state["text"]
