# Local browser practice lab

The expanded outreach instance for this session is running at
**http://127.0.0.1:8878/** with data in
`%USERPROFILE%\.ledger\browser-lab-outreach`. It was initialized from a consistent
copy of the existing eight rounds. The original port 8877 process remains intact
after automatic review blocked its restart command. Start the separate instance
with `--port 8878 --data-dir "$env:USERPROFILE\.ledger\browser-lab-outreach"`.

The lab gives Ledger synthetic work through a randomized browser interface:
sign in, read chats, enter and correct requests, search inventory, book
appointments, and send results to the right conversation. All assets, task
data, inference and memory stay on this computer. It has no external accounts,
people, analytics, CDN scripts, or cloud model fallback.

Start it from the repository root using the Python environment with Ledger:

```powershell
& "$env:USERPROFILE\.ledger\venv\Scripts\python.exe" -m experiments.browser_lab.server
```

Open **http://127.0.0.1:8877/** for the operator dashboard. Open **/arena** to
try the current task yourself. The login credentials are synthetic and shown
on the page. **Start practice** starts a separate local model worker and a
visible Chromium window. Choose a bounded number of rounds or continuous
practice; **Stop** requests a stop after the current model/browser action.
Closing the browser ends the worker with an error; closing the server stops
serving tasks. Leave the server running for continuous practice.

The default model is `qwen3.5-9b-uncensored:latest`, served by local Ollama.
The earlier 8B trials failed; their logs remain available for comparison.
The worker never receives the server's answer key. Its available actions are
click, type, select, observe, reload, remember and recall. A fixed observer
reads rendered text, labels and options, then assigns temporary control
references. The model cannot execute JavaScript, access files, call task APIs,
or browse to external destinations through these actions. Form and chat
writes use normal browser input. A separate supervisor evaluates actual
stored records and messages and advances to a new round.

Refresh selects a fresh presentation seed without resetting the task. Use
`/arena?seed=123` to replay a presentation. The random seed space and shuffled
controls create many variations of this application; this is not evidence of
reliable control across millions of unrelated websites.

Persistent local data lives in `%USERPROFILE%\.ledger\browser-lab`:

- `lab.sqlite3`: rounds, synthetic messages, records, grades and events.
- `memory.sqlite3`: exact incoming messages, cited facts, task state and observed reference data, separated by site, task and contact.
- `runs/`: model choices, browser observations, trusted input events, grades
  and screenshots for each practice run.
- `training-status.json` and `training-worker.log`: current worker progress.

The guarded worker stores exact message revisions and only accepts literal fact
values supported by their cited source. Retrieval searches relevant fields and
source text, with explicit conflict and correction history. Old notes remain
readable but are not promoted into verified facts. Source support records what
was said; it does not establish that a source is true. The memory task keeps
its earlier messages available in the same conversation; persistence across
restarts is tested separately. This is repeated practice and evaluation with
saved experience, **not weight updates or automatic model fine-tuning**.
Accepted plans and unresolved errors are stored separately from customer facts.
`send_result` copies only the model-selected reply values and observed record ID
through the same recipient/delivery checks, without paraphrasing. Uncertain
delivery is reconciled before retrying; unresolved attempts do not click Send
again. A saved-but-unsent task after restart still needs UI revalidation.
See [memory verification](browser-memory-verification.md) for tests and live-run
results. Software tests do not establish complete model autonomy.
There is no application topic filter, but a model's name does not prove how it
will respond to every request. The local lab does not establish anonymity for
future browsing on public sites.

Six scenarios in the original training cycle:

| Scenario | Required result |
| --- | --- |
| Intake | Read chat, create exact request, reply with saved ID and item |
| Lookup | Find two catalog items and send their stock and shelf locations |
| Correction | Update an existing request without creating a duplicate |
| Appointment | Save the requested date/time and send its confirmation |
| Routing | Follow one chat's instructions and reply to the right same-name contact |
| Memory | Retain sourced delivery preferences and reuse them in a later request |

The operator dashboard also offers **Directory greetings**, an opt-in outreach
workflow for normal Ledger chat. It has a public paginated directory and a
separate authenticated chat page. Contacts use synthetic `.test` addresses.
Search chat by the complete email address, then open the selected conversation.
The header and composer show the recipient email to distinguish repeated names.

Choose a directory difficulty on the operator dashboard:

| Difficulty | People | Directory pages | Chat-only contacts | Earlier messages per chat |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 6 | 3 | 2 | 0 |
| Small | 12 | 4 | 4 | 3 |
| Medium | 30 | 6 | 10 | 10 |
| Large | 100 | 14 | 25 | 25 |

Scaled directories include company, role and region data. Duplicate listings,
repeated names and similar email addresses test collection and recipient
accuracy. Conversation history shows at most 20 messages per page with explicit
older/newer controls. Refresh changes the presentation while keeping task data.

Start `ledger` and send one request, for example:

> Visit every page of http://127.0.0.1:8878/directory and collect the names and
> emails first. Then open http://127.0.0.1:8878/chat, search each unique email,
> and send exactly "Hello, good evening." once to each person. Use the practice
> account displayed on the site if needed. Report the actual results.

The legacy **Start practice** worker supports the original six scenarios and is
disabled for directory greetings. Directory trials use the normal chat/browser
agent, with limits fixed before each run and independent grading after it stops.
The 100-person site is a UI capacity exercise; current action budgets cannot
complete 100 individual conversations in one request. Site tests do not prove
autonomous outreach success. See the [directory baseline](browser-directory-greetings-verification.md)
and [progressive scale evidence](browser-outreach-scale-verification.md).

Useful next challenges include changing instructions mid-task, approvals
before consequential actions, unavailable stock and alternatives, paginated
spreadsheet exports, invoice reconciliation, duplicate-submit recovery,
session expiry, interrupted drafts, keyboard-only navigation, and misleading
page text that attempts to redirect the agent away from its authorized task.

See [verification evidence](browser-lab-verification.md). Failures are retained
as failures, including early completion claims or incorrect recipients.
