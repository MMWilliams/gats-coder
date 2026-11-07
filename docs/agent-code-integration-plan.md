# Isolated coding evaluation integration

Design only, 2026-11-04. The standalone executor passed48checks, including actual
kernel/filesystem/network/lifecycle probes, but no generated-code case is enabled.
This plan connects that executor to real Ledger evaluation without host fallback.
The ten browser/desktop adapters and full400trial comparison remain separate work.

Read-only host preflight confirmed Engine29.1.3/Desktop4.55, WSL2kernel6.6.87.2,
cgroupv2 and builtin seccomp. Cached image/RepoDigest remains
`sha256:cdbd05fb6f457ca275ff51ce00d93d865ca0b6a25f5ffb08262d94f6835771e5`.
No container workload, model inference, source edit or service start occurred
during this planning check. Future integration must refresh this metadata.

Use one owner for catalog/contracts/harness/model_runner/worker/CLI wiring and
a second for integration tests/review. Current engineering actions advertise
write_output with no artifact schema and write_code with no declaration; simply
changing availability would break contracts. The old _grade_code executes host
Python and must be replaced for EVERY grade()/run_reference()/CLI caller.

Add a parent-only grading adapter that passes candidate bytes and validation
inputs to IsolatedPythonRunner, never expected outputs. Compare returned actuals
against existing private expectations only after actor exit AND independently
confirmed container stop. Retain bounded operator receipts/stdout/stderr and
distinguish execution/infrastructure failure from an actual wrong answer. Missing
or unverified isolation must never fall back to host Python.

Expose engineering read/write_code tools, a fixed solution.py resource and public
Python3.11/stdlib solve(payload) contract. Publish UTF8-byte-bounded code atomically,
return changed:false for identical bytes, and require actual complete readback
after changed publication. Use bounded source pages/coverage so BrowserAgent's
18ktool-response clipping cannot falsely count an entire large file as delivered.
Do not choose tiny artificial source limits merely to fit these five easy cases.
Remove unusable engineering write_output; legacy25tool-only cases stay unchanged.

Pin an explicit optional isolated-code profile at freeze: executor/driver hashes,
local Docker endpoint and executable hash, exact image/RepoDigest, daemon/kernel/
cgroup/security metadata and Limits. Revalidate before actor launch and private
execution. Worker receives neither Docker/private profile nor hidden validation
inputs/expectations. Code-enabled setups may support30cases after proof; whole400
execution_ready remains false while ten UI/desktop cases lack real adapters.

| Requirement/risk | Source | Runnable integration check to add | Pass criterion | Status |
| --- | --- | --- | --- | --- |
| Private truth stays independent | Existing five engineering fixtures | New test_capability_code_integration.py with real containers | All five generic solvers pass n/n+7/n+23 inputs; wrong/hardcoded-visible-only/boolean/rounding/order cases fail; expected outputs never reach runner | Pending |
| Actual Ledger protocol | Existing worker/native/JSON loop | Fake-local provider to real Ledger child | Authored code bytes/calls/IDs/final remain exact; no private feedback before exit | Pending |
| Public resources and seals | Existing bound tool/resource hashes | Manifest/config perturbation checks | Only declared files/runtime contract exposed; no hidden input/expected values in actor config | Pending |
| No permissive fallback | Verified executor invariant | Missing/mismatched image/daemon/profile tests | No actor or candidate launched on failed preflight; no host interpreter path exists | Pending |
| Lifecycle and error taxonomy | Existing post-stop grading rule | Syntax/timeout/OOM/output/stop/metadata failures | No successful grade without stop proof; infrastructure-ungraded distinguished from wrong values | Pending |
| Correct source readback | Existing write/read process criterion | Changed/no-op/Unicode/large paged source checks | Complete delivered source coverage required after changed write, no clipping credit | Pending |
| Every public grading caller isolated | Existing grade/run_reference/smoke paths | Direct APIs and CLI reference checks | All execute through same verified backend; scripted references stay labeled scripted_reference | Pending |
| Legacy compatibility | Existing117capability checks | Old25cases/schemas plus unsupported adapters | Existing outcomes/metrics/private expectations preserved; no fake UI substitutes | Pending |
| Actual model capability | User no-help requirement | New frozen engineering-money trial | One public prompt, exact raw code/tools/final retained, one private grade after all stops, independent audit; no source changes/hints | Pending |

Begin by reproducing host execution/unsupported engineering schema as failing
regressions. Keep model trials sequential with browser trials and retain every
failed cohort. No integration, availability flag or code-generation trial has
been implemented by this document. task_finish-v1 remains its own opt-in protocol
design; do not silently reparse an answer string as an action.
