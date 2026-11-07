# Directory collection and email-addressed chat greetings

Plan before implementation. The user requests a local lab workflow: visit all
pages of a site containing names/fake emails, collect them, then use the separate
chat UI to find each person by email and send `Hello, good evening.`.

Add opt-in `directory_greetings`; keep the original six scenarios/graders and
default legacy training cycle unchanged. Use6distinct targets across3server
pages with8listings (two repeated entries), same-name/different-email contacts,
plus-addressing and2chat-only decoys. All emails end in reserved `.test`.
The directory is public and has no direct recipient/open-chat shortcuts. The
chat UI remains a separate page and uses the lab's synthetic practice login.

Contract: new scenario `/api/state` omits full contacts/threads/directory data.
`GET /api/directory?page=N` returns only that page plus pagination metadata.
`GET /api/chat-search?email=...` requires auth and matches a complete address
case-insensitively after outer-space normalization; no empty/prefix/name search.
`GET /api/conversation?thread_id=...` returns one authorized current-round
thread. Existing `POST /api/chat` stores raw new-scenario message text after
validation, so whitespace/wrong punctuation cannot be silently corrected.

Private grading independently requires exactly one exact greeting per unique
target thread, zero outgoing messages elsewhere, and no requests/appointments.
Separate workflow checks require all directory pages before the first send,
and a matching email search plus conversation selection before each send.
Repeated page reads/searches are allowed; outgoing duplicates are not removed
by the backend. Grader feedback never reaches the actor during a run.

| Requirement / source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- |
| Existing lab remains compatible (current user task adds a workflow) | Original lab suites plus frozen old-six scenario hash | Original six data and grading behavior unchanged; legacy default cycle remains six | Passed: original-six hash unchanged; final575lab gate |
| Actual multi-page data collection (user) | New backend tests and real Chromium workflow check |3server pages with partial last page; only current page exposed, all names/emails visible and persistent across refresh | Passed: backend isolation and Chromium3/3/2page traversal/persistence |
| Email-based recipient identity (user) | Backend search boundaries and real UI test | Exact email finds correct same-name person, casefold/plus-addressing work, prefix/name/no-match never expose full roster; header/composer identify exact recipient | Passed: exact-email boundaries, same-name/plus cases and selected header/composer checks |
| One greeting to every intended user (user) | Independent grader negative/positive tests |6unique targets each have exactly1raw exact greeting; missing/wrong/duplicate/extra/altered messages fail; unrelated records fail | Passed software negative/positive checks and independent six-person retry02, exactly6/6 |
| Required collection/search/send path (user) | Server audit events + post-stop browser/model trace review | Every page read before sending; each selected email was observed in source and searched/opened before its own message | Passed independent retry02 rendered/model trace and post-stop event order |
| Correct asynchronous chat behavior (new searchable UI) | Real UI pending-send/navigation regression | Send stays bound to original thread; switching search/selection does not clear another draft or mislabel receipt | Passed pending-send recipient/draft and stale-history/receipt regressions |
| Synthetic/local-only exercise (task and existing lab) | API/local-origin and leakage tests | Reserved fake addresses only; no private expectations in actor APIs/UI; actor-only server denies operator/grader/control routes | Passed reserved-address/API-isolation/actor-boundary checks; no external messages |
| Rendered UI actually works | Isolated HTTP/Chromium end-to-end check | Navigate all pages, login, search exact emails, send via UI, view receipts and persisted messages, refresh persistence; screenshot review | Passed original and scaled real Chromium checks plus screenshot review |
| Normal-chat prompt-only Ledger attempt (prior user constraint) | New bounded outreach probe after CPU gates | One original task, production chat/router/browser model, no live help/grader, fixed80tools/300seconds/120k context chars, real final and independent post-stop grade/audit | Retry02 independently passed6/6 with one prompt and one public-fixture credential intake; original01failure retained |

The six-recipient workflow requires substantially more than the old30-call
chat cap. Any normal-chat budget change is declared before the first attempt,
bounded, and tested; no failed run receives a mid-run extension. Original and
failed attempts remain unchanged. UI-only actor tool/path restrictions are
test boundaries, not a recipient-selection or bulk-send helper.

Normal-chat browser requests now default to80actions (configurable1–200), while
the standalone browser command retains its prior default. Before implementation,
the actual BrowserAgent stopped at30in the new budget check; five invalid
configuration checks also failed. The regression must execute exactly80of81
requested observations and report its limit, rather than extending itself.

Old-six canonical fixture baseline (seeds0,1,1102; fixed round ID
round-regression-000001, sorted compact JSON):
`98ee51e5e5bb70b3ce210c7069843072365fc141a82ee8b5c54c3f98456a6cd5`.

## Executed baseline, 2026-11-03

Combined backend, real Chromium UI, collector, normal-chat budget/controller and
dispatch gate: 201 passed in 45.77s with warnings treated as errors. Exact command:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_lab_directory.py tests/test_browser_lab_backend.py tests/test_browser_lab_directory_ui.py tests/test_browser_lab_evidence.py tests/test_browser_directory_greetings_probe.py tests/test_browser_chat_budget.py tests/test_browser_chat.py tests/test_chat_browser_dispatch.py --tb=short -W error
```

Actual one-prompt production-chat attempt01 **failed**: 52 model calls/tools,
216.10 seconds, context limit and no genuine model final. All three directory
pages were read before any send. Five outgoing messages were persisted, including
repeated greetings and email-address text sent into an already-selected chat.
No coding-backend calls occurred. All 20 frozen file hashes matched after stop;
original bytes are archived with post-stop-source-proof.json under
`C:\Users\reese\outputs\ledger-directory-greetings-20261103-01`.
Independent rendered-trace audit confirmed 1 of 6 recipients completed cleanly,
4 received no message, and Riley received 2 greetings plus 2 email texts. All 52
dispatched actions were the model's exact choices; no hidden credential input
or grader feedback was used. The effective next context measured 120674 characters,
above the fixed 120000 limit. See `independent-audit.json` in the output folder.
These results must not be
described as an autonomous six-recipient pass. Larger-site work is tracked in
[the scale matrix](browser-outreach-scale-verification.md).

Frozen retry02 on the updated software passed its post-stop grader/integrity
checks:6of6exact greetings, six outgoing messages, no duplicates/extra text,
genuine model final in94.13seconds (51tools,52actor calls). Normal hidden intake
provided the public synthetic practice account once after the local router
requested it. There was one initial task and no live coaching. All20source hashes
matched after stop and were archived in the output directory. Independent
rendered-trace review passed: all three pages first, every recipient and exact message correct, all model histories/actions reconstructed, zero coding-backend calls and no live grader feedback. The failed attempt01 is retained. The field-name guard rejected two contradictory fills; two other email drafts were typed but never sent. It does not validate semantic intent.
