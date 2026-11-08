# Local browser sessions

Start with the normal Ledger session:

```powershell
ledger
```

Describe the task in chat. No browser subcommand, `--login` or `--ask` flag is
required for the normal workflow:

- "Open https://example.com/login, sign in and read my account summary."
- "Find a public Earth photograph, save it with a descriptive filename and tags, then verify the saved file."
- "Retrieve my saved Earth photograph and report its verified path and source."
- "Open this chess website and play a full game against the computer."
- "Fix the failing login test in this repository."

A local model routes each request to browser work, code changes or conversation.
Browser work stays with the local browser agent; code changes and ordinary
questions use your separately configured backend. A request to fix browser or
login code remains a coding task. The router sees your request and session
state, not page content. Browser requests, page results and browser tool history
do not enter the main coding/Q&A conversation or its configured provider.
If local browser routing is unavailable, browser requests stop before acting;
ordinary coding and questions can still use the configured backend.

Normal chat allows up to 1000 browser tool actions per request. The optional
`browser.max_tools` configuration accepts an integer from 1 to 1000. Reaching the
limit reports an incomplete task; the agent does not extend its own budget.
The standalone browser command keeps its separate 30-call default.

For long tasks, the local agent can explicitly save facts and progress with
`work_store`, retrieve small pages with `work_read`, and inspect recent registered
or saved evidence with `work_source`. Each literal field names its real redacted
UI source. Omitting the field's optional quote cites that exact model-supplied
value; a longer quote must contain the value exactly. Separately observed cells
cannot be joined into an invented quotation. The original raw bytes remain
immutable. A versioned canonical view uses the same control-reference removal
as historical snapshots, so quotations copied from that view remain traceable.
`work_source` defaults to raw text; `view: "canonical"` retrieves the historical
view, with separate raw and view hashes. Stored notes and statuses remain model
claims, not independent proof.
The notebook does not discover missing contacts, choose recipients, send messages
or suppress duplicates. Only model-chosen writes persist data in
`browser-work.sqlite3` in the browser output directory; uncited UI stays in memory.

An explicit `work_checkpoint` call saves the model's summary and next step, then
allows old reasoning/tool groups to retire while preserving the original request,
recent complete UI exchanges and the notebook. Generic context reminders appear
after large page results or eight UI observations. At the maintenance threshold,
browser actions pause until an explicit sole checkpoint retires history. After
two invalid notebook writes during maintenance, another write requires a
successful `work_source` read or an explicit checkpoint. Reading evidence does
not resume paused browser actions. The model chooses what to remember and writes
its own summary and next step. Maintenance admits only one browser-close attempt,
including failed calls; repeated closes cannot consume the remaining task budget
as successful no-ops. Actual session cleanup remains available independently.
The browser task has its own scope; automatic
discovery of an old notebook in a fresh chat session is not implemented. Supplied
credentials and browser authentication are never restored from it.

Follow-ups such as "read it again" can reuse the current browser. For an explicit
sign-in request, Ledger derives the origin from the supplied URL or the observed
current page, then asks for private credentials at hidden terminal prompts. If
the site is missing or ambiguous, it asks for one. The same origin reuses the
active credential session; a different sign-in origin starts a fresh restricted
browser and prompts again. See [provided credentials](#provided-credentials)
for the supported forms and restrictions.

In normal chat, `/clear` closes the browser, discards credential aliases and
clears conversation context. Known-value masking policies can remain until exit
to protect later pasted text, but cannot resolve credentials or fill fields.
Exit drops those policies. Resuming a session restores ordinary chat and the
untrusted-browser provenance marker, with no browser page history, authenticated
cookies or private credentials. Browser journal entries contain routing/status
metadata only, never the browser request, page result or tool transcript.

The [normal-chat verification record](browser-chat-verification.md) tracks checks
and actual trials for this workflow. The earlier public website-to-spreadsheet
model demonstration has **not passed** its independent row-by-row verifier;
see [verification evidence](browser-verification.md) before relying on unattended
tasks.

## Standalone browser command

`ledger browser` remains available for explicit browser options. The installed
command loads this source checkout.
On this machine the runtime is under `C:\Users\reese\.ledger\browser-runtime`;
the existing Ollama model is `qwen3.5-9b-uncensored:latest` (9B, Q4_K_M, about
6.5 GB on disk). `huihui_ai/qwen3-abliterated:8b` is also installed locally from
Ollama's model library. Neither requires a paid inference provider. Select it
with `--model huihui_ai/qwen3-abliterated:8b`. The default remains the 9B model;
neither model has completed the public spreadsheet acceptance check yet.

`ledger browser --attach [URL]` takes over a tab in your running, signed-in
Chrome instead of launching an isolated one. It needs the Playwright Extension
(Chrome Web Store id `mmlmfjhmonkocbjadbfplnigmagldckm`); Chrome shows its
connect page and you approve the connection there. With a URL, Ledger selects
the first open tab whose address contains it, or stops and lists the tabs;
without one, ask the model to find the tab. Ledger never closes your tabs on
exit. The task runs with every sign-in in that Chrome profile.

Further requests in either session:

- "Open this URL and summarize its table."
- "Filter the listings to North, collect every page, remove duplicate names,
  sort by price, and export listings.csv and listings.json."
- "Fill this search form, open the first result in another tab, and take a screenshot."

The browser opens when a tool first needs it. It is visible by default. To run a
single request without a window:

```powershell
ledger browser --headless --ask "Open https://example.com and tell me the page title"
```

In standalone `ledger browser`, `/tools` lists controls; `/clear` forgets
conversation history while retaining the current browser and in-memory datasets;
`/exit` closes the session. `--max-tools 60`
raises the default 30-call limit for a longer task. Reaching a limit reports an
incomplete task rather than claiming success. Context is bounded too; `/clear`
and a fresh description of the remaining work can continue a long session.

## Provided credentials

In normal `ledger` chat, ask to sign in and name the site. The hidden username
and password prompts appear once the request has a clear origin. Use those
prompts, not the chat input, editor or voice input, to supply the values.

The standalone command also accepts an explicit origin with `--login`:

```powershell
ledger browser --login https://example.com --ask "Open https://example.com/login and sign in with the provided credentials; verify the result."
```

Both inputs preserve leading and trailing whitespace. Hidden terminal input is
required; Ledger refuses an input method that would echo the values. Do not put
credentials in command arguments or task text. The first credential alias is
`login`. In the standalone command, repeat the flag for additional origins, which receive aliases
`login-2`, `login-3`, and so on. The model can list aliases and their origins;
it does not receive the supplied username or password.

Values remain in process memory for one browser session; this is not a
persistent password vault. Each alias binds to an exact origin (scheme, host
and port), supplied without a page path. HTTPS is required; HTTP is allowed only
for loopback applications such as `http://127.0.0.1:8080`. The browser snapshots
the supplied credential bundle at construction: later changes by an API caller
cannot alter an active binding or relax the restricted tool profile. Session
copies are cleared on close; this does not promise secure memory erasure.

The model chooses current snapshot references or unique observed selectors for a visible, editable username field
and password input in the same ordinary top-document POST form. The private
fill helper checks the origin, form destination and controls before filling
either field. Exact targets are bound to element/document identities before the
atomic fill; stale or replaced targets are rejected without choosing substitutes.
Its receipt reports filling only: the helper does not request
submission or verify authentication. The model must use ordinary UI controls
to submit and inspect the resulting page. Page scripts may react to filling,
so the receipt is not proof that the site remained unauthenticated or did not
submit itself. Third-party SSO, iframe login flows, MFA and CAPTCHA solving are
outside this capability.

A session with supplied credentials exposes UI tools only. Arbitrary JavaScript
evaluation, network and console inspection, screenshots/vision, PDFs, downloads,
and file/data/image exports are unavailable and rejected if called. Normal page
JavaScript and form requests still run. Navigation URLs must be absolute HTTP(S)
without userinfo or whitespace; script/data/file URLs are rejected before the
browser receives them. Sessions without credentials retain
their existing tool roster. This restriction prevents model-selected tools from
directly reading the private fields; it is not protection from a malicious
website authorized to receive the credentials.

Known literal, browser-normalized and common escaped values are redacted from text observations,
errors and model history; temporary textual MCP artifacts are scrubbed. The
destination site, local Chromium and Playwright MCP necessarily receive the
values. Arbitrary transformed echoes and OS/browser/runtime traces are outside
this protection. Very short or common values may mask unrelated text or cause
Ledger to refuse a model output that happens to match a credential. These
conservative checks do not establish general usability with such credentials.
See the scoped [login verification evidence](browser-login-verification.md)
for checks and actual trial outcomes.

## Data and files

The data and file tools below are available in sessions without provided
credentials. In normal chat, use `/clear` to close a credential session before
starting a separate browser task that needs these tools.

`data_extract` evaluates a page function returning rows and retains them directly
in memory, avoiding model transcription. Pagination uses `append`. `data_export`
can select columns, sort numerically or lexically, remove duplicates by selected
columns, and save JSON or CSV. Each dataset is bounded to 50,000 rows / 20 MB.
Extract smaller batches when necessary. Complex/virtualized pages may require
scrolling or pagination to expose records; only the extracted rows are exported.

`data_fill` serializes a stored dataset and enters it through browser controls
into a textbox or textarea, including a spreadsheet import field. Select the
correct columns, header setting, and tab/comma delimiter for the destination,
then use its import/save controls. Data is not transcribed through the model.
This capability has passed a real Jspreadsheet fixture test; planning those
steps reliably with the small models remains unfinished.

Exports default to `C:\Users\reese\Ledger Browser` here. Set `--output` to use
another directory. Exports never overwrite existing files. CSV string cells and
headers that resemble formulas are prefixed with an apostrophe for spreadsheet
safety; JSON preserves the original scalar values. Screenshots and explicitly
saved browser reports also go to the export directory. Automatic browser files
and downloads triggered through ordinary page links remain temporary and are
removed when the session closes. Images explicitly saved through `image_save`
use the persistent library described below.

The model gets browser, dataset and image tools. Arbitrary Node execution and
local-file uploads are not exposed. This does not prevent normal page JavaScript,
network requests, form submissions, or site state changes. Give specific tasks;
model-directed browser actions can make mistakes.

## Image library

Install the optional decoder in the Python environment that runs Ledger. From
the source checkout:

```powershell
python -m pip install -e ".[images]"
```

The `images` extra requires Pillow >= 12.2. Ordinary browser and dataset sessions
do not require it or create an image catalog. Image operations initialize the
library in the configured `--output` directory. Successfully saved original files
and `catalog.sqlite3` survive browser/process shutdown; keep the catalog together
with its image files for later retrieval.

| Tool | Behavior |
| --- | --- |
| `image_candidates` | Reads visible image URLs, labels, dimensions and image-file links from the current page. The model chooses a candidate; this tool does not download or select one. |
| `image_save` | Downloads the selected current-page URL under a model-chosen filename, description and optional tags. Records the actual source page, original/final URLs, timestamp, byte count, SHA-256, format and dimensions in the catalog. |
| `image_search` | Searches local filenames, descriptions and tags using a case-insensitive literal substring. An empty query lists catalog entries; results include the asset IDs needed for opening. |
| `image_open` | Reads a selected asset ID's local file, checks its SHA-256 against the catalog, fully decodes it and checks metadata. Returns the verified path, hash and dimensions without redownloading. |

The source index is committed automatically by `image_save`; no separate index
file needs to be created. A successful save receipt includes `catalog_path`
and `cataloged: true` after the SQLite commit. Assets returned by search and open
also identify their catalog this way. `cataloged` confirms that the asset has a
catalog row; it does not establish that its file is currently present or intact.
Use `image_open` for that check: it returns `verified: true` only after reading,
hashing and decoding the saved bytes. Search can therefore find a catalog entry
whose file has since been removed or changed; opening it reports the problem.

In normal `ledger` chat, ask "Find a public Earth photograph, save it with a
descriptive filename and tags, then verify the saved file." In a later session,
ask "Use the local image library to retrieve my saved Earth photograph and
report its verified path and source." The default library is `~/Ledger Browser`.

For an explicit folder, the standalone commands remain available. Run
acquisition and later retrieval with the same folder:

```powershell
ledger browser --output "$env:USERPROFILE\Ledger Images" --ask "Find a public Earth photograph. Save it with a descriptive filename and tags using the image library, then verify the saved file."
ledger browser --output "$env:USERPROFILE\Ledger Images" --ask "Use only local image_search and image_open to retrieve my saved Earth photograph and report its verified path and source."
```

The second command starts a fresh conversation. The durable catalog supplies
the saved names and sources. Search and open operate offline; the ordinary
browser session still exposes its other browser tools. `image_open` returns
verified metadata, not an automatic image preview. Searching alone does not
read or verify the saved file, and catalog descriptions are model-supplied.

Downloads must use public HTTP(S) URLs observed in the current page's DOM.
Copy the complete candidate URL, including query parameters. The save tool
records the actual current page as provenance and makes a separate public HTTP
request without browser cookies or environment proxies. Authenticated links,
rate limits and site defenses can prevent downloads even when the browser shows
an image.

Only static, single-frame JPEG, PNG, WebP and GIF are supported, with a maximum
of **20 MiB** and **40 million pixels** per image. The actual decoded format,
response MIME type and filename extension must agree. Choose a new descriptive
basename with the matching suffix; existing files are never overwritten.
Ledger does not automatically rename, convert or resize a rejected image.
The source site may offer thumbnails or several versions: there is no guarantee
of finding or saving full resolution, working on every site, or matching a
subject semantically. Hash/decode verification proves local file integrity;
it does not prove that the pixels depict the requested subject.

An abrupt process termination between publishing an image file and committing
its SQLite entry can leave a complete file that is absent from the catalog.
Later saves refuse to overwrite that file, and search will not discover it.
Automatic recovery of these uncatalogued files is not implemented.

## Privacy and verification boundaries

- Inference goes directly to numeric loopback with no environment proxies,
  provider API keys, HTTP redirects, remote endpoint, or cloud-model fallback.
  A locally installed GGUF model with tool support is required before prompts
  are sent. The local Ollama service itself must be trusted.
- No repository files, user Chrome profile, cookies from other sessions, or
  configured external MCP servers are loaded. The browser uses a temporary
  workspace and isolated storage; inherited Playwright MCP settings are removed.
- Normal chat journals store browser routing/status metadata and an untrusted
  browser provenance marker, without browser request/page/result text or tool
  transcripts. The standalone browser command creates no journal. Neither
  restores browser authentication or private credentials on resume.
  Explicit exports/screenshots and image-library files/catalog persist.
  Temporary files are deleted on normal close, which is not secure erasure;
  crashes, swap, terminal scrollback, backups,
  and OS/Ollama logs can leave traces outside this feature's control.
- Websites and their trackers still see browser requests and the connection IP.
  This is local inference and isolated browsing, not anonymity or offline browsing.
- Browser tools do not impose a topic/NSFW filter. A model's name cannot establish
  its refusal behavior, reliability, or suitability for every task. No guarantee
  of perfect control: CAPTCHAs, logins, anti-bot defenses, canvas interfaces, and
  model errors remain practical limits.
- This command is a model-driven tool loop, separate from Ledger's deterministic
  coding planner. Browser statements are not verified episode receipts.

Runtime: pinned `@playwright/mcp@0.0.84` (with its pinned Playwright dependencies).
`ledger browser --install` installs it under `~/.ledger/browser-runtime` and
installs the matching Chromium. Runtime execution uses the installed local Node
entry point, so it does not fetch packages during a browser session.

References: [Playwright MCP](https://playwright.dev/docs/getting-started-mcp),
[Ollama chat API](https://docs.ollama.com/api/chat), and
[Ollama privacy/local configuration](https://docs.ollama.com/faq).
Acceptance commands and results are in [browser-verification.md](browser-verification.md).

## Browser chess demonstration

An optional chess adapter lets the local model choose moves against the public
chessboard.js random computer. It reads the board and legal moves, then uses
real browser drags for each selected move. An independent rules library checks
the resulting position. A complete live game ended with White winning by
checkmate on move 45; [evidence and the run command](browser-chess-verification.md)
include the PGN, screenshot and verification details. This demonstrates the
chess adapter; the general website-to-spreadsheet model workflow remains unfinished.

You can also ask directly in normal `ledger` chat: "Open this chess website and
play a full game against the computer." That uses the general browser agent;
the adapter's completed game is separate evidence and does not establish that
every chess site or normal-chat request will succeed.
