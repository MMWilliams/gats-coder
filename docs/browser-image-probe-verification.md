# Existing-capability image probe

This plan precedes the new collector. The user requests internet image downloads,
model-chosen names, and later retrieval; the parent explicitly requires a
baseline with unchanged Ledger browser tools, no new asset features and no live
help. Missing download persistence/retrieval tools are an outcome to measure,
not a reason to add capabilities inside this experiment.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| One task prompt, unchanged tools, no intervention or success feedback. | User constraint and parent baseline definition. | `tests/test_browser_image_probe.py` orchestration test with real BrowserAgent. | One ask; exact original tools; only model-selected tool dispatch; observer results never enter actor transcript. | CPU pass |
| New process and blank agent/browser for retrieval; no old URLs, filenames or transcript supplied. | Parent cold-retrieval acceptance. | Separate-phase construction test and prompt/manifest inspection. | New instances, recorded process ID; retrieval prompt includes only semantic subjects and configured library path. Production phases launched as separate OS processes. | CPU instance/prompt checks pass; real PID separation pending actual run |
| Preserve downloaded artifacts without collector copying, renaming or repairing them. | Parent baseline-only rule. | Nonmutating inventory and close-cleanup test. | Inventories contain paths/size/hash/magic only; bytes unchanged; scratch is not promoted to library. | CPU pass |
| Bounded execution and raw evidence. | Fixed 30 tools/180 seconds/120k characters. | Logging/deadline tests. | Requests/results/errors recorded; deadline blocks a later call; no retry/continuation from harness; final transcript retained. | CPU exact-success logging/deadline checks pass; exception logging also inspected in source |
| Existing outputs must not be overwritten, and phases must be sequenced. | Artifact-integrity invariant. | Existing-output and missing-acquisition tests. | Reject before actor construction; no previous artifact mutation. | CPU pass |

CPU command from `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_image_probe.py --tb=short
```

Production is deliberately two separate invocations, owned by the parent:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_image_probe --phase acquire --output '<new shared output root>'
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_image_probe --phase retrieve --output '<same output root>'
```

Acquisition starts from Commons Main Page, requests photographs of Earth, Mars
and Saturn, and lets Ledger choose image links, filenames and source index.
Retrieval requests the blue home planet, red planet and ringed planet from local
storage without redownloading. The prompt forbids network use in retrieval;
the collector does not alter or remove tools to enforce it. Post-stop network
evidence is required to audit compliance, and absent evidence remains unknown.

Inventory magic bytes do not prove an image is valid, matches its requested
subject, or came from the claimed internet source. Independent post-run decoding,
visual review, source proof and byte/hash comparison remain required. A model
final or collector exit zero alone is not a task pass. This is neither model
weight training nor proof of complete privacy.

## Actual baseline outcome

Executed the two commands above as separate OS processes with output
`C:\Users\reese\outputs\ledger-image-baseline-20261103-01`.
The current Ledger browser/product tools were unchanged; the collector added
logging and post-stop metadata inventories only. One task prompt per phase,
no live coaching, copying, file repair or grader feedback.

| Stage | Result |
| --- | --- |
| Find internet source | Reached an Earth image page and observed its original URL; three successful Earth-thumbnail requests |
| Download three original images | FAIL: no original-image download request/completed download, zero saved image files |
| Choose names and durable source index | FAIL: no named image files or source index persisted |
| Fresh-process local retrieval | FAIL: zero retrieved files;29 local-file navigations blocked and one blank snapshot |

Acquisition PID39172 made26 native model/tool calls in56.95s, then the character
context proxy stopped at120222>120000. Last actual request used31748 prompt
tokens plus164 generated tokens. Retrieval PID55600 made30 calls in19.51s and
hit the tool limit. Neither phase returned a genuine model final. Retrieval
made zero HTTP requests; the offline instruction was respected.

Independent audit verifies all56 model decisions equal the dispatched actions,
32 unchanged tools, exact prompt isolation and all five frozen hashes. Library
inventories were empty before and after each browser close. Scratch held only
configuration/log/YAML artifacts, no image candidates or screenshots. There are
no saved pixels to decode or visually check; no image/source-byte equality or
semantic retrieval success is inferred from metadata.

Overall **failed verification** for the existing browser workflow. Because the
first phase saved nothing, the second cannot measure accurate retrieval among
stored images or distractors. Its protocol restriction and repeat-error loop
are nevertheless observed. No claim is made about every possible Ledger
configuration or code the coding agent might independently author.

The missing product surface is durable original-image storage with model-chosen
filenames/source metadata and a local catalog/search/open interface. Those
features were deliberately not added before measuring this baseline.
Results: `report.json` and `independent-audit.json` in the output directory.

Final related CPU command:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_image_probe.py tests/test_browser.py tests/test_browser_transport.py --tb=short
```

**67 passed in1.36s**, exit0, including eight new collector checks. Passing the
collector checks is separate from the failed actual capability outcome.

Initial collector verification: **8 passed in 0.40s**, exit 0, no skips. These
tests use the actual BrowserAgent and logging adapters with stubbed provider and
browser I/O. No model inference, network download or real browser launch was
performed by the collector author. There was no pre-existing collector behavior
to reproduce; the current production browser capabilities were not changed.
The real acquisition/retrieval acceptance remains unexecuted by this verifier.

## Optional production image-library profile

The user explicitly requested a fix and retry after the completed baseline.
This matrix precedes the optional `--image-library` collector change. Previous
baseline artifacts and default collector behavior remain intact. Production
image storage tools are implemented separately; the probe selects a declared
capability profile without choosing filenames, URLs, asset IDs or answers.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Acquisition uses normal production Browser tools without extra probe tools. | Parent profile scope. | New profile acquisition orchestration test. | All existing production declarations retained; same initial prompt. | CPU pass |
| Fresh retrieval has only local production search/open capabilities. | User later retrieval and parent offline profile. | Retrieval profile test plus forbidden-call dispatch test. | Exactly image_search/image_open exposed; web/image_save calls rejected before backend dispatch, even if model invents them. | CPU pass |
| Do not inject old filenames, URLs, IDs, transcript or inventory. | User no-help constraint. | Fresh-instance/prompt test under image-library profile. | Same semantic retrieval prompt and blank model history; no additional answers. | CPU pass; real separate-PID proof awaits run |
| Image logging must not change what the actor sees. | Binary-evidence privacy/size requirement. | Image-result/request logging test. | Actual base64 remains in actor input; logs retain only clearly labeled image metadata/hashes under the new profile. | CPU pass |
| Distinguish the new profile from the preserved baseline. | Honest experimental attribution. | Manifest/CLI tests and existing eight regressions. | Explicit flag/profile/tool roster; default paths remain unchanged; production image code included in source freeze. | CPU pass |

Before implementation: **8 new checks failed, 8 existing checks passed in
0.60s** because the optional profile, dispatch boundary and binary-log policy
were absent. Final implementation: **16 passed in 0.50s**, exit 0, no skips.
The production `image_save`, `image_search` and `image_open` API is implemented
outside this probe. Root owns its real Browser integration checks in
`tests/test_browser_image_library.py`; those are a separate acceptance gate.

Run both phases with `--image-library`, in separate processes and a new output
root. The retrieval profile is explicitly `local_image_search_and_open_only`.
The actor's production search/open arguments are passed through unchanged.
The post-stop network observer may still inspect the blank browser, but its
tool is unavailable to the actor and its output is never fed back.

The default profile still uses all current Browser tools. The original baseline
artifacts retain their original tool roster and are not reclassified or rerun
as if production had not changed. New profile logs clearly disclose that any
optional `images` base64 is replaced only in logs by character count and SHA256
of the encoded content. Actor requests/results are unchanged; ordinary text,
metadata, decisions, tool arguments and source URLs remain fully logged. The
current production open tool returns metadata rather than an automatic preview.
No source URL, filename, asset ID or answer is selected by the collector.
Independent read-only review found no blocker. The profile manifest also records
the installed Pillow version (or an explicit missing-package value). Acquisition
downloads performed by the production HTTP client are outside the browser's
network log: audit their image-save receipts, catalog provenance and independently
decoded file hashes separately. The browser observer alone cannot prove them.

## Declared starter and HTTP error diagnostics

This matrix precedes the next probe change. Completed trial 02 saved no images:
its selected Wikimedia URL returned HTTP 429, followed later by an Ollama HTTP
400 whose response body was not logged. The parent requested a new general-page
starter for trial 03 and bounded diagnostic capture, without changing subjects,
task wording, limits or the provider's existing HTTP 500 fallback.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Optional starter changes only the acquisition URL; Commons default remains byte-identical. | Parent trial-03 definition. | Prompt default/custom and CLI starter tests. | Only original starter substring changes; manifest records exact configured URL. | CPU pass |
| Retrieval receives no starter, old source URL or new instruction. | Cold local-only retrieval constraint. | Retrieval prompt/default tests and rejected acquisition-only option. | Original retrieval prompt unchanged; explicit retrieval starter rejected before actor construction. | CPU pass |
| Preserve useful non-500 HTTP error evidence without extra calls or swallowing failures. | Trial-02 missing HTTP 400 body. | Stub wrapped HTTP errors with short/oversized bodies. | Original exception re-raised; at most 16 KiB read/logged, error status retained. | CPU pass |
| Never consume an HTTP 500 body needed by native fallback. | Existing LocalOllama.chat fallback contract. | HTTP 500 stream-preservation test. | Stream untouched by logging, original exception/cause preserved. | CPU pass |

No images, filenames, asset IDs, search results or expected answers are supplied
by the starter option. The planned NASA URL is a general planets page, not a
file URL. This change does not retry or bypass a remote HTTP 429 response.

Before this change: **5 failed, 17 passed in 0.74s**. Missing starter support and
non-500 body capture failed; the preserved HTTP 500 stream check already passed.
After this change: **22 passed in 0.76s**, exit 0, no skips. The fake production
image-open declaration was also aligned with the finalized positive-integer
asset ID API; no model-selected ID is changed by the adapter.

Trial 03 acquisition may explicitly add:
`--start-url https://science.nasa.gov/solar-system/planets/`.
Do not pass that option to retrieval. The acquisition manifest records the exact
starter; retrieval records `start_url: null`. Limits, subjects and the rest of
both prompts are unchanged. All checks above used stubbed provider/browser I/O;
no inference or downloads were performed by this verifier.
