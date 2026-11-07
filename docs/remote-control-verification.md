# Ledger Remote verification

User goal: private remote desktop/browser control with local models, resilient context, a polished mobile UI, and deployment on the existing Linode.

Architecture: the Windows agent makes outbound HTTPS requests. Linode persists opaque AES-GCM envelopes. Independent controller/agent tokens are stored as hashes on Linode; encryption keys stay with paired clients. Local configuration is sealed with Windows DPAPI. Remote input requires an explicit approval tied to a current observation. Tasks are durably accepted before relay acknowledgment; interrupted work pauses rather than silently restarting actions.

| Requirement / risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Role separation, origin checks, encrypted durable queue | User privacy/security and no lost requests | `python -m pytest tests/test_remote_relay.py -q` | Unauthorized requests denied; leases redeliver; IDs prevent duplicate execution | Pending |
| Encryption integrity and durable local receipt/outbox | User privacy/security; network retries | `python -m pytest tests/test_remote_agent.py -q` | Wrong keys/AAD fail; no plaintext in DB; duplicate receipt does not run twice; interrupted task paused | Pending |
| Desktop mutations require fresh observation and approval | Desktop agent trust boundary | Same agent tests | Stale/unapproved actions cannot invoke adapter | Pending |
| Current browser tool menu fits small model | Actual 41-tool runtime exceeds old 28-tool fixture | Agent's small-local-profile gate | Fresh request admitted within fixed context; legacy/pinned readback gates retained | Pending |
| Pairing, encrypted actions, lock and responsive UI | User remote UI request | `node tests/test_remote_ui.mjs` plus browser checks | Wire excludes plaintext; all actions function; no overflow at mobile/desktop | Pending |
| Real deployment and local connection | User Linode deployment request | HTTPS health/auth checks and encrypted observe roundtrip | Server healthy; unauthenticated API denied; actual local agent delivers encrypted screenshot | Pending |

No native desktop clicks or text are executed by verification without a specific operator-approved action. A model's completion statement is reported as a claim; UI/browser observation supplies the evidence.

## Current result: partially verified; worker activation blocked

- Context profile: 247 main and 350 supplemental checks passed (overlapping suites; do not add as unique coverage), final focused 18 passed. See browser-small-context-verification.md.
- Relay + worker unit/ASGI checks: `tests/test_remote_agent.py tests/test_remote_relay.py`: 37 passed, no warnings or skips, 2026-11-07.
- UI: `node --test tests/test_remote_ui.mjs`: 3 passed; real Chromium against a mock encrypted relay. Desktop/mobile saved previews are in C:/Users/reese/outputs/ledger-remote-ui. Connected fixture is simulated.
- Linode release 122 deployed at https://ledger.66-175-212-149.sslip.io. HTTPS root/assets/health return200, anonymous status401, paired controller status correctly reports agent offline. CSP is present.
- Worker has NOT been installed, registered, or started. No native input was tested on the user's desktop. No branch merge occurred.

Blocking gaps: BrowserAgent catches ordinary Exceptions from tools, so remote cancellation/approval denial must use a host-control path that cannot become a model-visible recoverable tool error. Stop after ambiguous browser mutation failures and preserve the encrypted writeahead marker. Add crash-boundary and actual worker-to-relay delivery tests. Verify Windows focus/geometry/pixel guards and keyboard injection on a controlled local fixture before enabling the scheduled agent. Whole-screen fingerprint currently fails closed on normal screen animation; this needs a usable target-scoped design with equivalent stale-target protection.

Privacy scope: HTTPS plus AES-GCM hides payloads from ordinary relay storage/logs. The self-hosted web server supplies browser JavaScript and therefore remains a software-trust boundary; a compromised UI delivery origin could steal the pairing key. This is not a claim of protection from a malicious server operator. Local SQLite payloads are encrypted with a key whose configuration is DPAPI-sealed; metadata/task states remain visible. Pairing codes grant control and should only be displayed to the local user.
