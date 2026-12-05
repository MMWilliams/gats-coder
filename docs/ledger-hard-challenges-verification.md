# Reliability fixes and harder challenges, 2026-11-04

The last frozen browser trial (SMALL12) failed: no greetings were delivered,
47 successful notebook writes repeated intent, and the provider rejected
32,951 prompt tokens against a 32,768-token context. Saved outcomes, rather
than the actor's claims, remain the acceptance authority.

## Verification matrix established before implementation

| Requirement or material risk | Source | Runnable check (repository cwd) | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Measured provider pressure triggers bounded recovery | SMALL12 provider rejection; docs/browser-provider-context-preflight.md | Provider-budget and recovery regression suites, followed by the frozen full 12-person browser trial | Regression blocks the known unsafe request; real trial delivers every required greeting exactly once with a truthful final report | Software checks pass; actual SMALL13 failed0/12 despite successful recovery checkpoint, no HTTP overflow |
| Recovery preserves authorship, selected source integrity and caller scope | Existing checkpoint/readback contracts | Recovery tests plus existing source/controller/context suites | Only a valid model-authored sole checkpoint retires history; pinned reads remain required; no host-selected facts or arguments | Final519 browser gate passes; SMALL13 checkpoint and unread pins independently replayed |
| New provider code is sealed in the browser evidence | Existing fingerprints/full immutable runtime manifest invariant | `C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_provider_seals.py` | The actual provider-budget module's SHA256 occurs in the probe's source hashes | Before:1failed, `outputs/ledger-provider-seals-baseline-20261104.xml`; after:1passed, `outputs/ledger-provider-recovery-20261104-01/source-seals.xml` |
| Harder engineering cases execute through verified isolation | docs/agent-code-integration-plan.md | Coding integration suites and actual frozen model trials | Every grading API uses the pinned container, private expected results stay parent-only, complete code readback is required, and no host fallback exists |179 integration checks +46 worker checks pass; five actual candidates graded after stop. Three semantic passes, zero full workflow passes |
| Legacy browser and tool-only workflows remain compatible | Existing transport, checkpoint and capability contracts | Affected legacy suites selected after owners identify final edits | Relevant tests execute with no failures or unexplained skips |519 final browser checks,179 coding/legacy checks,46 worker checks; zero skips. Counts overlap; don't sum them |

The provider and coding owners maintain their more detailed fail-first matrices.
Model runs are sequential. Each actual run receives one public prompt without
live hints or grading. The actor and browser/container stop before private
grading, followed by an independent audit. No old trial is retried or regraded.
Passing software checks alone does not prove that the local model completes a
workflow; a failed real trial stays a failed trial.

The first assembled browser gate is retained as
`outputs/ledger-provider-recovery-20261104-01/browser-assembled-first.xml`:
503 passed /13 failed. All failures were in a collector-only scripted provider
fixture that omits token usage and uses an API Browser double without context
maintenance. That fixture was explicitly isolated from provider-capacity
testing; all its original outcome and side-effect assertions remain required.
Real provider-budget/recovery integration checks remain separate mandatory gates.

Coding integration's assembled gate passed179 checks without skips. An additional
unchanged executor rerun passed47 checks but missed its existing total CPU-test
lifecycle threshold once (5.0378 seconds versus <5). The unchanged targeted repeat
passed. Both results are retained; this is not a clean all48 rerun or a guarantee
of total container lifecycle latency. Kernel CPU termination and owned container
stop/removal were observed; the final owned-container inventory was empty.

## Frozen actual trials

SMALL13 used `outputs/ledger-frozen-runtime-20261104-08` (113 files), the same
complete12-person prompt/seed/task budgets and non-thinking actor profile. One
request, no help, one post-stop grade. It ended in58.896s,89actor requests and
89dispatches, with0/12 greetings. A model-authored checkpoint at request4 retained
three exact directory sources; the actor then made85 identical successful empty
`work_read(limit=5,key='page-4')` calls and never used `work_source`. All29,810
retained source characters remain unread. The second epoch exhausted its two
recovery attempts after80 actual output tokens; no provider overflow or model
completion claim occurred. This is a bounded, truthful task failure, not success.

Five engineering trials used the separate114-file runtime09, explicit verified
container profile, native non-thinking model and one public prompt each. Money,
ingest and schema each produced model-authored code passing all three private
validation inputs. Units crashed by treating the list input as a dictionary;
upsert returned multiple versions per ID and failed all three inputs. All five
saved sources were read back. None passed the full workflow: money returned
Markdown instead of the required JSON final report; the other four exhausted the
32,768 cumulative token budget before a final report was accepted. Those guards
are post-response accounting, not a guarantee against spending beyond the limit.

Artifacts: `outputs/ledger-directory-greetings-20261103-13` and
`outputs/ledger-capability-code-actual-20261104-01`. Independent audit files are
complete within each cohort; every original file and timestamp is unchanged. Neither cohort was retried or regraded.
The code wrapper's compact `token_usage:null` rows selected the wrong summary
key; use each immutable result's `usage` and raw provider trace instead. The
wrapper remains sealed and unchanged.

Overall acceptance: **failed verification** for autonomous task completion.
The software fixes are implemented and tested; end-to-end reliability remains
unproved. Next fixes should narrow source-only readback to the relevant reader,
add explicit model-selected finalization, and give coding tasks a bounded isolated
tool for testing public inputs without exposing private expectations.

Audit seals:
- Browser13:025429a731faa198c3fc26bc5eeea58bd5e228843383e62bc6450819146acc13; all44 original files preserved.
- Code01:8bdf702f817e0e9173a88d2b693af12eace35742c90b0f8bc195b97e16804a1c;566 evidence checks, all92 original files preserved.

Code raw totals are45 requests,161088 prompt+10424 output=171512 tokens,46 tools.
Maximum individual request was7036 tokens. The audit used no reruns, runtime
imports, grader calls or container execution. Lifecycle ordering is supported by
frozen control flow and stop/removal receipts; cross-guest/host timestamps cannot
prove ordering because of clock skew, and no separate actor OS timestamp receipt
was captured. No tests, model workers or owned code containers remain active.
