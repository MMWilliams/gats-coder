# Durable browser image library

Plan before browser integration. The baseline saved zero images and cold
retrieval repeatedly attempted blocked file URLs. User explicitly requested a
fix and another unassisted test. Image selection, naming and retrieval choices
remain model decisions; byte validation/cataloging are production tool behavior.

| Requirement / source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- |
| Save only the actor-selected URL observed in the current page; no invented source page | tests/test_browser_image_library.py | One same-snapshot DOM read supplies page and URLs; unobserved URL/conflicting page rejected before save; arguments unchanged | Seven checks pass, including actual Chromium fixture; included in767-check final gate |
| Persistent original bytes and verified metadata | tests/test_image_assets.py | Decodable supported static image, exact HTTP bytes/hash, bounded sizes, safe exclusive name and durable catalog; invalid/partial saves leave no success row | Backend:67 passed with warnings treated as errors; see evidence below |
| Local-only search/open rather than browser file URLs | Both new test modules | Search never picks automatically; open rechecks bytes/hash/decoder, returns verified path/metadata without network or large binary in model context | CPU pass; trial05 fresh actor opened3/3 with matching hashes and zero HTTP |
| Existing browser exports unaffected | tests/test_browser.py and test_browser_integration.py | Asset catalog is lazy; existing image-free browser leaves no new catalog files | Pass in767-check final gate |
| Independent two-process actual retry | experiments.browser_image_probe --image-library, each phase separately | Three model-named files survive close; fresh actor uses only local search/open, opens same hashes and issues real final; no live feedback or source edits | Verified trial05:3/3, both real finals; independent decode/visual/hash/provenance audit passed |

No general image understanding, ambiguous semantic search or millions-of-sites
claim follows from a three-planet test. Prior baseline artifacts stay unchanged.

During integration, warnings-as-errors reproduced unclosed MCP stdin/stdout
pipes after real browser shutdown. Normal completed shutdown must close those
streams after its reader exits; test_mcp_danger checks actual subprocess streams.
This cleanup is required by the new two-process image workflow, not a change to
actor tool selection. The new bounded image_candidates reader exposes current
DOM image URLs/labels without choosing or downloading them; the real-browser
provenance fixture checks its exact original-link/query output.

Live retry02 found only same-document fragments/SVG logos in a limited candidate
list; those incapable file candidates are now excluded. Retry03 exposed hidden
NASA navigation photos ahead of content photos; candidate listing now follows
rendering visibility, not semantic subject filtering. The same real-browser
fixture includes self-page fragments, unsupported vectors and a hidden menu.
The model still chooses its own image/version/filename.

## Trial04 catalog receipt clarification plan

Trial04 saved and opened all three images, and a fresh local-only actor opened
all three and issued a real final. Acquisition nevertheless consumed its30tool
budget attempting Node `require('fs')` inside page JavaScript to verify a
redundant JSON index. Its existing SQLite catalog was already committed. Keep
that failure, the original prompt, limits and actor choices unchanged.

| Requirement / source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- |
| Source index persistence is explicit, verifiable tool evidence (observed trial04 confusion) | tests/test_image_assets.py receipt/restart test | Save returns actual catalog path and cataloged status only after commit; independent SQLite query finds exact selected source/name; cold local search/open retain that receipt; failed commit never reports success | Backend pass:67 checks;1 new receipt test failed before implementation, commit-failure protection already passed |
| Page JavaScript and host files are distinct execution contexts (Playwright browser_evaluate contract; trial04 require errors) | Read actual Browser tool declaration/SYSTEM plus existing real-browser integration checks | Generic guidance states browser_evaluate is page-context JavaScript without Node/host filesystem; filenames are configured-output basenames; image catalog requires no separate index write | Independent API review found no blocker;767-check final gate passed |
| Preserve prompt-only acceptance (user) | One new two-process probe in unused output after checks | Same subjects/starter/prompts/limits; no live assistance; three saved/readback images AND real finals in both phases | Verified trial05; all19 tools exactly model-authored, no errors/intervention/software completion |

This is truthful API feedback and execution-context guidance, not automatic
index selection, correction, completion or a new test-only helper. Literal
search remains unchanged. No output from the auditor enters either model.

## Preserved actual attempts

All output roots below are under `C:\Users\reese\outputs`. Every phase is a
separate process receiving one initial prompt. No source edits, corrective
messages or observer feedback occurred during inference. All attempts retain
their original logs/results and separate independent audit.

| Output root | Acquisition | Fresh offline retrieval | Acceptance |
| --- | --- | --- | --- |
| ledger-image-baseline-20261103-01 | Old browser:0files, context limit |0files, blocked file URLs/tool limit | Failed |
| ledger-image-library-20261103-02 |0files; selected Wikimedia download returned429; later32k model context exhausted |0files, tool limit | Failed |
| ledger-image-library-20261103-03 |2files; hidden-menu candidates and format guessing consumed context |2matching local opens, no final | Failed |
| ledger-image-library-20261103-04 |3files saved on first attempt, named/indexed and3opened by tool11; later redundant index verification loop,30tool limit |3matching opens, zero HTTP, genuine correct final | Functional3/3 pass; clean completion failed |
| ledger-image-library-20261103-05 |3files saved, named/indexed and explicitly reopened; genuine final |3matching offline opens after restart; genuine final | Verified bounded workflow |

Trial04 used the general NASA planets starter. Its22rendered candidates included
all three model-selected URLs. Earth and Mars are site-served300x169JPEGs;
Saturn is1024x341JPEG. These are the exact fetched image bytes, not screenshots,
and are not all full-resolution versions. The actor selected every URL, name,
description and tag. The production SQLite index contains three real rows.
Independent decoding, visual inspection and SHA-256 comparisons match every
save/catalog/file/acquisition-open/retrieval-open record. All seven library
files were byte-identical across browser close and fresh-process retrieval.

Acquisition:26model requests,30tools,57.96seconds; latest prompt24945tokens plus
120generated tokens, below32768, so termination was the tool budget. Its
additional `index.json` is a JSON string rather than a JSON object; the two
`index-verify` files contain status/error text, not verification. These files
were not repaired or used for retrieval. Retrieval: freshPID29532,5requests,
13tools,15.39seconds and a real model final. All43dispatched calls were authored
by the model; no hidden/suppressed calls, human choices or collector byte copies.
Both phases report frozen source; all six source hashes matched at audit start.
API changes described in the trial04 clarification plan are subsequent edits.

Before that clarification, the scoped gate executed765checks in72.00s,
exit0, no skips. Exact output is
`C:\Users\reese\outputs\ledger-image-final-gate-20261103.txt`. Further checks
must cover the clarification on its final state before trial05 starts.

## Backend verification evidence

From `C:\Users\reese\gats-coder`, the final backend command was:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_image_assets.py --tb=short -W error
```

Before catalog-receipt clarification: **65 passed in 6.29 seconds**, with no
skips or warnings. Tests use
generated raster fixtures and loopback HTTP servers, with the loopback exception
confined to the test resolver. Production validation still requires public
addresses, pins the validated connection address, checks every redirect, and
does not use environment proxies. Coverage includes exact original bytes and
restart persistence, full Pillow verification and pixel decoding, the 20 MiB /
40 MP bounds, rejection of animated/forged/truncated images, safe exclusive
filenames, literal bounded search, and local hash/decode checks on reopen.

Three format regressions failed before the final change: two mismatch cases
lacked useful detected-format/MIME/extension evidence, and a local `.jpg`
endpoint returned WebP because the old Accept header advertised that codec.
The downloader now sends `Accept: */*`; the fixture consequently returns its
default JPEG bytes, which are saved unchanged. A server may still choose another
representation. In that case the tool rejects the mismatch and reports the
detected format, response MIME, required MIME, allowed extensions and supplied
extension. It never converts bytes or renames the model-selected file.

The delayed-header/stalled-body HTTP/1.0 regression also failed before its fix:
a 0.25-second budget took 0.446 seconds because `getresponse()` detached
`conn.sock` while the response still owned it. The transport now retains the
active socket independently for deadline shutdown and remaining-time reads.
The independent reviewer's unchanged reproduction subsequently stopped at
0.2538 seconds for that 0.25-second budget; the regression remains in the suite.

File publication and catalog insertion have tested exception cleanup, including
failure after publication but before commit. They are not one crash-atomic
filesystem/database transaction: abrupt process termination in that interval
can leave a complete uncatalogued file. Later saves refuse to overwrite it;
automatic orphan recovery is not implemented.

The catalog clarification added two checks before implementation: the receipt
test failed with a missing catalog path, and commit-failure protection already
passed. The independent SQLite query checks exact model-selected filename,
original/fetched URLs, source page and hash against actual saved bytes. A fresh
library searches and opens the same entry with network access disabled. The
commit-failure check proves no receipt, new row or new file survives, while an
existing asset remains intact. Final backend result: **67 passed in6.37seconds**
with the same command and warnings treated as errors.

`catalog_path` and `cataloged:true` are backend-derived receipt fields, not
model-authored metadata. A save emits them after SQLite commits; search/open
derive them from an existing row. They do not prove the current image file is
intact; only a successful `image_open` adds `verified:true` after fresh hash and
full decoding checks. These software results do not relabel earlier failed
attempts.

## Final-state checks and trial05

Final scoped gate: **767 passed in72.41seconds**, exit0, no skips. Output:
`C:\Users\reese\outputs\ledger-image-receipt-gate-20261103.txt`.
The command below expands to the same tested modules. Run from this project
using the test environment with Pillow12.2 and the installed Chromium runtime:

```powershell
$checks = @(
  'tests/test_browser.py', 'tests/test_browser_integration.py',
  'tests/test_browser_sheet.py', 'tests/test_browser_lab_backend.py',
  'tests/test_browser_lab_runner.py', 'tests/test_mcp_danger.py',
  'tests/test_mcp_actions.py', 'tests/test_chat.py', 'tests/test_cli.py',
  'tests/test_web.py', 'tests/test_browser_lab_reliable.py',
  'tests/test_browser_lab_evidence.py', 'tests/test_browser_lab_guards.py',
  'tests/test_browser_lab_memory.py', 'tests/test_browser_lab_memory_integration.py',
  'tests/test_browser_lab_delivery.py', 'tests/test_browser_lab_actions.py',
  'tests/test_browser_lab_phases.py', 'tests/test_browser_memory_recall.py',
  'tests/test_browser_lab_readiness.py', 'tests/test_browser_lab_prompt_only.py',
  'tests/test_browser_lab_extraction.py', 'tests/test_browser_transport.py',
  'tests/test_browser_transport_diagnostic.py', 'tests/test_browser_memory_review.py',
  'tests/test_browser_task_notes.py', 'tests/test_browser_memory_native.py',
  'tests/test_browser_json_contract.py', 'tests/test_browser_json_history_diagnostic.py',
  'tests/test_browser_json_replay.py', 'tests/test_browser_image_probe.py',
  'tests/test_browser_image_library.py', 'tests/test_image_assets.py'
)
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q @checks --tb=short
```

The only inference commands after that gate were:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_image_probe --phase acquire --image-library --start-url 'https://science.nasa.gov/solar-system/planets/' --output 'C:\Users\reese\outputs\ledger-image-library-20261103-05'
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_image_probe --phase retrieve --image-library --output 'C:\Users\reese\outputs\ledger-image-library-20261103-05'
```

Both stopped with **model_final**, unchanged source, zero collector byte copies
and no observer feedback. The9B local model was
`qwen3.5-9b-uncensored:latest`, Q4_K_M, native tools/auto thinking,
temperature0.6/top_p0.95/top_k20/min_p0,32768context/8192output. Both initial
prompts and limits were unchanged from trial04. No exact image URLs, filenames,
asset IDs or acquisition transcript were supplied to retrieval.

| Phase | Fresh PID | Chat requests | Dispatched model tools | Seconds | Result |
| --- | --- | --- | --- | --- | --- |
| Acquire |52760|9|12|19.77|Three selected JPEG files saved, cataloged, searched and explicitly reopened; real final |
| Retrieve |69560|4|7|13.12|Three selected asset IDs explicitly reopened offline; real final |

Each process also made one local model preflight request. Acquisition used
normal production browser/image tools; retrieval exposed and enforced only
`image_search` and `image_open`. Its semantic aliases were resolved by the
model, not a subject mapping in software. Search remains literal substring.
Only the three downloaded files and production `catalog.sqlite3` persist;
there is no redundant manually transcribed source index.

| Model-chosen filename | Dimensions | Bytes | SHA-256 |
| --- | --- | --- | --- |
| earth-apollo17-blue-marble-300x169.jpg |300 x169|8,524|898eb5493db06ab9fd374b6f6baa65d050c9238502566e6804707a9598834194|
| mars-full-globe-300x169.jpg |300 x169|6,651|cb5da9b37a7097d219fe1c398e7a779a7a56b97f2c835c1525bf8bddac393125|
| saturn-farewell-1024w.jpg |1024 x341|17,310|7b08ed33eee66ff1e166e8ab296d6e381dfaa3a54e6a27643dec8683e3c86d5c|

**Verified for this bounded three-image workflow.** Independent review fully
decoded and visually inspected the actual JPEGs, checked current-DOM URL
provenance and exact model authorship, and matched hashes across save receipts,
SQLite rows, disk bytes, acquisition opens and fresh retrieval opens. All four
library files, including the catalog, remained byte-identical across close and
restart. All six frozen source hashes match both phases and the audited source.
There were19model-selected tool calls, zero errors, no suppressed calls, no
additional index files and no human intervention. Both finals accurately report
the observed files and sources. Neither inference process remains running.

Evidence: `C:\Users\reese\outputs\ledger-image-library-20261103-05\independent-audit.json`,
with original prompts, manifests, model/tool logs and both phase results beside
it. Trial01–04 failures are retained unchanged. This does not establish full
resolution downloads, semantic search or broad website reliability.
