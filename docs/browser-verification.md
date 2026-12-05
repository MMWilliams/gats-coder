# Local browser verification

Scope: `ledger browser` is a local-model browser session, outside the deterministic
coding planner. Existing coding commands and their audit contracts stay intact.

Commands below run from `C:\Users\reese\gats-coder`. For pytest use
`C:\Users\reese\miniconda3\python.exe`; the installed Ledger venv has no pytest.
For model experiments use `C:\Users\reese\.ledger\venv\Scripts\python.exe`.
Browser integration additionally requires
`ledger browser --install`; live-model checks require local Ollama and
`qwen3.5-9b-uncensored:latest`.

| Requirement or material risk | Source | Runnable check | Explicit pass criterion | Result/evidence |
| --- | --- | --- | --- | --- |
| Local inference with no cloud fallback, proxy forwarding, or redirects | User privacy request; inferred endpoint leakage risk | `python -m pytest -q tests/test_browser.py` | Non-loopback endpoints and nonlocal models rejected before prompts; requests do not follow redirects/use environment proxies; no API keys sent | Passed in the 61-test focused run below |
| Browser controls work through real MCP and Chromium | User browser-control request; existing `ledger/mcp.py` stdio contract | `python -m pytest -q tests/test_browser_integration.py tests/test_browser_sheet.py` | Real navigation, form entry, click, JS extraction, tabs, and isolated session teardown succeed; spreadsheet saves exact sentinel rows with trusted input/import/sort/save events | Passed in the final 61-test focused run |
| Organize/export scraped data accurately and locally | User scrape/organize request; inferred path/overwrite and spreadsheet injection risks | `python -m pytest -q tests/test_browser.py tests/test_browser_integration.py` | Exact fixture records exported as JSON/CSV; sorting/deduplication work; traversal/overwrites refused and spreadsheet formulas neutralized | Passed in the final 61-test focused run |
| Native model tool loop recovers from errors and has bounded work | Existing tool-loop contract; small-model reliability risk | `python -m pytest -q tests/test_browser.py` | Tool schemas supplied; errors become observations; exact call limit enforced; exhaustion reported rather than success | Unit checks passed; live native parser recovery remains unreliable. New optional completion callback needs a focused regression check |
| Actual installed local model can complete a browser request | User small uncensored model request | `python experiments/browser_smoke.py` | Model navigates local fixture, extracts records, produces exact validated export without operator help | Passed with the 9B model in 13 calls on an earlier revision; not rerun after sampling/DOM metadata changes. Installed CLI also returned Example Domain in visible and headless modes |
| Local vision receives actual browser pixels | User browser-control request; inferred screenshot delivery risk | `python experiments/browser_vision_smoke.py` | Actual screenshot recognized as red square on the left and blue circle on the right | Passed with the 9B model on an earlier revision; rerun after final model-loop edits |
| Real website to browser spreadsheet, end to end | User follow-up: scrape a website and enter data into a spreadsheet through the browser | `python experiments/browser_e2e.py --model huihui_ai/qwen3-abliterated:8b --output <new-output-directory>` | Local model scrapes Books to Scrape, types a dataset into Jspreadsheet's local import UI, clicks import/sort/save, and saved cells match independent HTML parsing exactly | FAILED. Both 9B and 8B runs failed. Latest run has no saved sheet, incorrect price extraction and comma input into a tab-separated field. No verified workbook produced |
| Existing coding behavior remains compatible | Repository `.ledger/config.json` test command | `python -m pytest -q` | Existing suite passes; any skips/failures identified by test and reason | FAILED collection: 68 errors, with 67 reproduced on untouched HEAD. App-only suite: 657 passed, 4 failed, 1 skipped; missing pyflakes explains all 4 improve-test failures, one reproduced on untouched HEAD. Details below |

## Evidence as of 2026-11-02

Conclusion: **Failed verification**. Browser integration checks pass, but the
user's essential public-site-to-spreadsheet acceptance test has not passed.
Do not describe the workflow as complete or reliable on arbitrary sites.

Final focused command (exit 0, **61 passed in 16.58 seconds**):

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_mcp_danger.py tests/test_chat.py tests/test_cli.py --tb=short
```

The app-only suite (`python -m pytest -q tests --tb=short`) finished with
657 passed, 4 failed, 1 skipped before the last browser-loop refinements.
The four failures in `tests/test_improve.py` were:

- `test_audit_finds_every_kind_on_the_tree_it_was_given`
- `test_loop_commits_a_verified_fix_and_refuses_a_moved_bar`
- `test_a_fix_that_breaks_something_else_is_rolled_back`
- `test_a_fix_authored_by_claude_is_refused_even_if_correct`

The test interpreter lacks pyflakes, so expected undefined-name findings are
absent. The first failure was reproduced on the untouched HEAD archive at
`C:\Users\reese\AppData\Local\Temp\ledger-browser-baseline-l7y5band`.
The skipped `tests/test_llm_live.py` check requires the opt-in Claude backend;
it does not establish local browser behavior. No assertions were weakened.

Root-level collection also includes hardbench fixtures that disable zlib and
binascii or depend on isolated challenge modules and sympy. Baseline collection
evidence is `.ledger/browser-baseline-collection.txt` (98 collected, 67 errors).
This explains existing failures; it does not make the required gate green.

Failed public demo evidence is preserved under
`C:\Users\reese\outputs\ledger-browser-e2e-20261102*`.
The latest directory ends in `-final` but **is a failed run**, containing
`actions.json`, screenshots and `verifier-feedback.json`, with no
`verification.json` or valid saved sheet. The `-8b` directory contains a saved
sheet with abbreviated titles and wrong ordering; do not deliver it as correct.

The demo deliberately logs public data/actions. Ordinary `ledger browser`
sessions retain no transcript. The demo's source-reference rows never enter
the model prompt and never populate or correct the destination spreadsheet.

Manual review: check prompts/config for accidental repository-context inclusion,
provider fallback, content filters, persistent transcripts, and unsupported privacy
claims. No promise of anonymity, perfect action selection, or zero OS-level traces.
No actual adult-content generation is needed to test topic-neutral tooling.
