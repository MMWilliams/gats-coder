"""Actual small local model acceptance check. Run from the repository root.

The model receives a task, not selectors, JavaScript, or a scripted solution.
Success is determined from exported file contents, never its completion claim.
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.browser_fixture import EXPECTED, serve
from ledger.browser import Browser, BrowserAgent, LocalOllama


def main():
    model = LocalOllama()
    model.preflight()
    with tempfile.TemporaryDirectory(prefix="ledger-browser-acceptance-") as output, serve() as url:
        with Browser(Path(output), headless=True) as browser:
            agent = BrowserAgent(model, browser, max_tools=20)
            reply = agent.ask(
                f"Open {url}. Use the Region form to show North inventory. "
                "Extract the displayed table into a dataset with columns name, region, price "
                "(price as a number). Remove duplicate names and sort by price ascending. "
                "Save both inventory.json and inventory.csv. Report the saved paths and row count.",
                progress=lambda message: print(message, flush=True))
            print(reply, flush=True)
            assert not agent.exhausted, "Model exhausted its tool budget"
            actual = json.loads((Path(output) / "inventory.json").read_text(encoding="utf-8"))
            assert actual == EXPECTED, f"Incorrect JSON records: {actual!r}"
            with (Path(output) / "inventory.csv").open(encoding="utf-8-sig", newline="") as file:
                actual_csv = list(csv.DictReader(file))
            assert actual_csv == [{"name": "Aspen", "region": "North", "price": "3"},
                                  {"name": "Cedar", "region": "North", "price": "12"}], actual_csv
            print(f"PASS: {model.model} independently browsed, filtered, extracted, sorted, deduplicated, and exported exact records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
