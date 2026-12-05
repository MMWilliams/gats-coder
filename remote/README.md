# Ledger Remote

Run `ledger-remote` in PowerShell on the Windows desktop, then scan the private terminal QR with your phone camera. Or open **https://ledger.66-175-212-149.sslip.io** and paste the displayed connection code into **Connect a desktop**. Pairing keys stay in the browser tab's session storage; **Lock** clears them. Keep the QR and code private: they grant control of this device.

The `LedgerRemoteAgent` scheduled task runs as the signed-in Windows user and reconnects on logon. It makes outbound HTTPS requests. No inbound desktop port is opened. The stable runtime is under `~/.ledger/remote/runtime`, independent of the development worktree. `ledger-remote -Stop` stops the current worker; closing the web tab does not stop a task already running. Use the UI's Stop control to cancel that task.

Choose Desktop or Browser, describe the task, and review proposed input in the approval panel. A screenshot refresh only observes the desktop. Desktop input supports the primary display and current foreground window; use keyboard shortcuts to switch applications. Custom editors may pause when their target cannot be identified reliably. The desktop must be unlocked; secure desktops are not controlled.

When the desktop model reports that it finished, the task stays paused for you to inspect the actual result. A report or plan performs no input. The controlled browser fixture passed, but reliable multi-step desktop control **failed verification**: the current 9B model may propose repeating input already sent. Approve each action only after inspecting the actual screenshot and expected next step. The desktop typing-and-submit fixture remains unfinished; see the verification record below.

Browser mode uses isolated Chromium. Sign in locally or with a site's phone/QR flow. Password entry into a protected credential prompt is not yet exposed through this remote UI. Never confuse a model report with verification of a real-world outcome. The UI preserves this distinction and retains paused work for review.

## Local jobs, drafts and sign-ins

`ledger-remote -Setup` activates everything below in one step at the PC. It deploys the relay only when its served UI differs from this build. It opens Google's app-password page and stores the password at a hidden prompt, and opens TextFree for a one-time sign-in. It runs each pending job once so you can see the output, then enables `jobs.json`. It ends with the usual pairing QR. Each part checks its own state first, so re-running it is safe.

- `~/.ledger/remote/data/jobs.json` lists scheduled local jobs: `[{"name", "cwd", "argv", "at": ["08:00", "18:00"], "timeout"}]`. The worker runs each job once for its latest due slot that day, catching up after downtime, and records the slot before running so a crash never repeats it. A failed job becomes a notice.
- Jobs hand results to the phone by writing JSON files to `~/.ledger/remote/data/outbox/`. Each file name becomes one fixed task, so a re-written draft can't create a second task. Kinds: `notice` (title, body, optional image), `email` (from, to, subject, body, optional in_reply_to/references/receipt_log) and `browser` (title, task). Malformed files move to `outbox/rejected/`.
- Email and browser items arrive as **Ready for your review** tasks. Start opens the approval panel with the exact recipient, subject and body. Gmail SMTP sends only after Approve; a failure after approval is recorded as uncertain and never resent automatically. Browser items still ask for every click and keystroke.
- Gmail access uses an app password sealed in Ledger's vault: `python -m ledger setup --key gmail` (hidden prompt), run from the runtime directory. `ledger/mailbox.py` reads over IMAP and sends over SMTP.
- The remote browser keeps one persistent Chromium profile (`data/browser-profile`). Sign in once at the PC with `ledger-remote -SignIn https://messages.textfree.com` while no browser task is running. Every other Ledger browser stays isolated.

## Continuity and privacy

- The original task and exact input receipts are encrypted in the local SQLite store. Inputs have a writeahead record: an interrupted action is reported as uncertain, not automatically repeated.
- Cancellation stops subsequent input after an in-flight local model request returns. It does not undo earlier input.
- Context pressure pauses work with its state retained. The small-model profile uses a bounded output allowance and space for the next observation, rather than increasing the model's context cap or removing tool schemas. Each desktop decision includes the original request once, only the newest screenshot, and up to six exact previously executed action/result exchanges. Older receipts remain available through a history tool. Historical input is evidence of progress, not an instruction to repeat it.
- Commands and previews are AES-GCM encrypted before passing through Linode. The relay stores ciphertext and delivery metadata; model inference runs on local Ollama. Separate agent/controller tokens are hashed on Linode. Local configuration is Windows DPAPI sealed.
- The UI delivery origin remains trusted software: a compromised server serving malicious JavaScript could steal a browser's pairing key. Local browser notebook/export artifacts follow Ledger's existing local-storage behavior; the remote job/outbox encryption does not imply that every browser export is encrypted.

## Development and deployment

`remote/provision.py` reuses the sealed configuration and applies server role hashes without printing secrets. The service is `app.main:app` with persistent DB `/srv/teqri/sites/ledger/data/remote.sqlite3`. Deploy through `teqri-cloud/scripts/deploy-ssh.sh --site ledger --repo <this remote directory> --kind service --svc-app app.main:app`.

Verification commands and evidence are in [the remote-control verification record](../docs/remote-control-verification.md). `remote/verify_live.py` checks an encrypted real desktop screenshot without saving or printing it. `remote/verify_live.py --browser` runs the local model against an isolated harmless loopback page and approves only that exact navigation. Desktop completion uses the registered `task_finish-v1` broker; its terminal decisions remain paused model reports, and legacy free-text answers are rejected. The launcher uses Windows Terminal's documented [`--size` option](https://learn.microsoft.com/en-us/windows/terminal/command-line-arguments) so the QR has room to display.
