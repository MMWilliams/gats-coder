# iPhone layout and keyboard containment

Plan before mobile implementation. User requires an iPhone-first interface with
no horizontal scrolling and editable fields/composer kept on screen while the
keyboard is open. This update targets the current local lab site (operator,
login, paginated directory, both chat workflows, forms and data panels).
The separate hardest-task work remains open; its detailed prior handoff is
archived in `docs/browser-hard-task-handoff-20261104.md` and listed in
`.claude/TODO.md`.

Observed baseline at320x568: document/body scrollWidth340; rich directory table
extends to590px. Existing mobile styles intentionally use a horizontal thread
carousel, small11pxinputs and fixed table minimum widths. No VisualViewport
keyboard handling exists.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| No horizontal page/panel scrolling | User request; observed320overflow | tests/test_browser_lab_mobile_ui.py viewport matrix | doc and each visible panel/table/list scrollWidth <= available width+1px; all content reflows, no clipped controls or horizontal carousels | Passed at six portrait/landscape sizes in Chromium; actual WebKit phone case also passed |
| Rich content fits | User more data/chat usage | Long emails/names/messages/IDs, table/card randomized layouts | Long strings wrap; table rows become labelled mobile cards; no columns/values hidden to fake a pass | Passed long-content, table/card and legacy-view cases |
| Keyboard and composer containment | User request | Actual focused chat field with simulated VisualViewport shrink/pan; bounds before/after orientation | Textarea and Send button fully inside visible viewport including offsetTop; no data/focus loss; restores normal layout on close | Passed three Chromium keyboard geometries and actual WebKit with simulated inset; physical keyboard unverified |
| Other forms remain editable | User request | Login, request/search fields at phone sizes + focused-field visible bounds | Fields remain reachable vertically and inside visible viewport; no fixed minimum widths; text inputs>=16px, primary touch controls>=44px | Passed focused login, legacy forms, search and composer checks |
| Accessibility and safe areas | Inferred iPhone Safari requirements | Meta/CSS review + browser UI checks | viewport-fit=cover and safe-area padding; pinch zoom remains enabled; labels remain associated/available; no maximum-scale/user-scalable=no | Passed source and browser checks; physical safe-area behavior unverified |
| Existing behavior | Existing exact-send/form/persistence contracts | Directory+scale+evidence real Chromium suites and JS syntax | No recipient/draft/history/data behavior regressions; desktop layouts still pass | Passed 17 existing UI regressions; node --check exited 0 |
| Rendered visual review | User-facing interface | Saved portrait/landscape/keyboard screenshots and inspection | Controls/readability within viewport; no obscured composer or overlapping floating notice | Passed saved directory, portrait and landscape viewport review; bounds and hit tests retained |

Target widths320,375,390,430 and landscape844+; vertical scrolling remains
available. Native single-line input value/caret scrolling is not document/panel
horizontal scrolling. CSS must reflow content rather than simply hiding overflow.
Use VisualViewport height/offset for focused composer docking and input visibility,
dynamic viewport units and safe areas; keep browser zoom available.

Chromium mobile emulation and a VisualViewport-shaped keyboard resize establish
geometry/reaction, not physical iPhone Safari keyboard behavior. Try installed
WebKit only if usable without changing the pinned runtime; report any uncovered
physical-device check honestly. No Ledger inference or live lab data mutation
is needed for this layout change.

Final results, 2026-11-04: **29 distinct browser UI cases passed**, consisting
of 12 mobile cases and 17 existing regressions. The full union first passed
28 cases in 101.16s; one additional landscape keyboard parameter then passed
with its related case in 6.83s. With production static files unchanged, all
12 final mobile cases passed again in 43.77s. An artifact-only four-case
capture run passed in 14.22s and saved viewport screenshots before full-page
captures, which can distort the position of fixed elements.

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_lab_mobile_ui.py tests/test_browser_lab_directory_ui.py tests/test_browser_lab_scale_ui.py tests/test_browser_lab_evidence.py --tb=short -W error
node --check experiments/browser_lab/static/app.js
```

Viewport sizes: 320x568, 375x667, 390x844, 430x932, 844x390 and 956x440.
Keyboard geometries: visible heights 300, 330 and 190px; the 390px-wide
case also pans the visible viewport down 80px. The existing installed WebKit
27.2 engine passed a real browser run using that same simulated viewport
inset. No runtime/browser download was required. This does not establish
physical iPhone, Safari chrome, OS keyboard or hardware safe-area behavior.

Preserved artifacts are under
`C:\Users\reese\outputs\ledger-mobile-ui-20261103-01`: `report.json`,
31 screenshots, WebKit reports and post-capture control bounds. Root reviewed
the WebKit directory and keyboard viewport captures and the Chromium
landscape keyboard capture. The textarea and Send button remain inside the
declared visible viewport with 16px text input and successful hit tests.
Do not reuse the retained pytest basetemp directories; choose default or fresh
temporary paths for future runs.

The first responsive pass still had nested overflow from inherited table
nowrap rules. Those rules were corrected to wrap content. Focused login fields
also needed keyboard-inset document padding to scroll into the reduced visible
viewport; the original bounds assertions were retained. No task logic, model
action or grader was changed to obtain the layout result.

Read-only HTTP checks confirmed that port 8878 serves the final index, CSS and
JavaScript byte-for-byte from disk (all HTTP 200). `live-static-proof.json`
records those checks; the existing server was not restarted and lab data was
not changed. Browser checks establish the tested layout contract; a physical
iPhone check remains open before claiming universal device behavior.
