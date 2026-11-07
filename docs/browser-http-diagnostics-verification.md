# Operator-only local HTTP diagnostics

Scope: preserve bounded future HTTP error detail for operator investigation while
keeping the existing model/user errors, native fallback and private credential
boundary. No inference, Docker workload, retries, grading or old-result changes.
The source-checkpoint implementation remains owned by the other agents.

The matrix below is recorded before implementation. From
`C:/Users/reese/gats-coder`, use the existing test Python:

```powershell
& C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_browser_http_diagnostics.py -W error
```

| Requirement/risk | Source | Runnable check | Independent pass criterion | Result |
| --- | --- | --- | --- | --- |
| Retain future actual HTTP400/500 details | SMALL10 missing response bodies; source-checkpoint plan | fake-local HTTP tests | Unicode diagnostic marker retained only in operator events, exact status and bounded UTF-8 body | Passed |
| Credential privacy before memory/disk logs | Existing SessionCredentials/Journal contract | credential/encoding/truncation tests | Raw/escaped/URL/HTML known values and a capture-boundary secret prefix absent from in-memory and persisted diagnostics | Passed; six exact cut-boundary cases |
| No model/tool/user error leakage | User no-help criterion; existing LocalOllama public error | actual BrowserAgent fake-HTTP failure | Same RuntimeError/string/cause; no body in normal transcript, tool calls, display/stdout or follow-up requests | Passed |
| Preserve native500 to JSON fallback | Existing LocalOllama.chat contract | fake500 then fake400/success | Native parser still reads exact body; same number/order of requests; subsequent JSON diagnostic independent | Passed; marker beyond cached prefix also works |
| Preserve chained HTTPError readers | Existing capability worker and browser probes | prefix/remainder and capability regression | Original cause/read semantics survive logging; helper never consumes a second time | Passed; capability worker left unchanged |
| Fail closed without redaction/capture | Inferred logging privacy/error-path risk | helper malformed/read/redactor failure tests | No raw detail without explicit masking policy; generic metadata only on failure; original public exception preserved | Passed |
| Existing behavior and evidence | Frozen05/SMALL10 immutable; shared browser ownership | focused existing generic browser/probe/capability suites | No unrelated browser/controller changes; old error causes stay unknown | Passed for HTTP scope; one independently established prior test-fixture omission repaired |

Design API to verify: `operator_http_diagnostic(error, redact=...,
protected_values=...)` is an explicit operator-only extraction, never model/tool
feedback. `LocalOllama.request` continues raising its legacy RuntimeError with the
original HTTPError as cause. Capturing a bounded prefix must replay it to legacy
`cause.read()` consumers rather than consuming their fallback evidence. Only known
credential masking is claimed; logs remain local operator evidence, not a proof
that arbitrary diagnostic prose contains no sensitive information.

## Implemented boundary

The HTTPError branch in `LocalOllama.request` caches at most 4097 raw bytes and
keeps the same `RuntimeError`, public message and original HTTPError cause. A
prefix reader replays those bytes to legacy `cause.read()` users, including native
tool-parser fallback and the existing capability worker. The cache is private
exception state, not a provider response or tool result. A response-only weakref
finalizer closes the socket when the exception is collected, without retaining
the exception itself or preventing its still-live readers from accessing data.

`operator_http_diagnostic(error, *, redact=None, protected_values=())` returns
`None` for non-HTTP exceptions. Otherwise it supplies status/scope metadata and,
only with an explicit masking callable and valid capture, at most4096 UTF-8 bytes
of sanitized detail. Missing capture/policy, read failure, bad masking or remaining
known values withhold the body. Exceptions from reading/masking are identified by
type only; their messages and response headers are not logged. No secondary body
read occurs during extraction.

Before masking, truncated diagnostic text drops any suffix matching a prefix of
a known private variant. UTF-8 decoding defers incomplete tail characters, and
casefold comparison also protects lowercase URL hex variants. This prevents a cut
secret from surviving a full-value-only redactor. Tests cut through raw, JSON,
URL, lowercase URL, HTML and multibyte forms and require the exact unchanged safe
prefix. Masked text is UTF-8 bounded again before publication.

Directory, generic chat and login `LoggedModel` wrappers call this helper with
their existing `Journal.clean_text` and known variants before appending operator
events in memory or writing `model-calls.jsonl`. Normal errors, actor messages,
tool results, routing requests and user-visible strings receive no diagnostic
body. No body is treated as advice or retried; only the existing native500 parser
fallback remains. No browser controller, prompt, notebook, grading or availability
behavior was edited for this task.

## Verification evidence

Before implementation, the first nine checks produced **8 failures and1 pass**:
the actual HTTP400/500 operator diagnostic fields were absent; the existing
fallback-marker behavior already passed. Retained XML:
`C:/Users/reese/outputs/ledger-http-diagnostics-20261104-01-before.xml`.

An initial after-change `-W error` run exposed deferred unread HTTP socket cleanup.
The response-only finalizer fixed it; warnings were not suppressed. The next14
checks passed, then six specific boundary variants expanded the final HTTP set
to19 checks. All use fake local HTTP, not a real inference service.

Compatibility command:

```powershell
& C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_browser_http_diagnostics.py tests/test_browser.py tests/test_browser_chat_probe.py tests/test_browser_directory_greetings_probe.py tests/test_browser_login_probe.py tests/test_browser_transport_diagnostic.py tests/test_browser_image_probe.py tests/test_browser_lab_prompt_only.py tests/test_capability_model_runner.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-http-diagnostics-20261104-03-gate.xml
```

Result: **290 passed,1 failed in108.36 seconds**. The sole failure was an existing
directory observer expectation omitting `work_checkpoints:0`. Frozen05 and live
`summarize_work_calls` ASTs were identical (SHA256
`8729e2ca0f89959c11b28ee6dcbe217fc46f7aa238677ee569939c399805ff2d`),
and both existing tool-name sets contained the same five names, including
`work_checkpoints`. Root authorized adding only that zero count to the expected
dictionary; all prior count/claim/error/immutability assertions remain.

Final affected rerun, exit0:

```powershell
& C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_browser_http_diagnostics.py tests/test_browser_directory_greetings_probe.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-http-diagnostics-20261104-04-final.xml
```

**103 passed in70.37 seconds**, no errors/failures/skips; XML suite time70.295s.
This covers all19 HTTP checks and all84 directory-probe checks after the fixture
correction. Together with unchanged compatibility checks above,291 unique checks
passed for the HTTP change. Subsequent co-owner notebook changes require their
own final shared gate; this result does not silently certify later source edits.

Frozen HTTP-owner file hashes at handoff:

| File | SHA256 |
| --- | --- |
| `ledger/browser.py` (shared file including other owners' changes) | `da8027be8a1b764f2dbe94e3faedc7a5ef29f1a2ce82813c8effff304040aeb6` |
| `experiments/browser_directory_greetings_probe.py` | `400f0c90debd2967d395c6efe2ad279606698788b770b64cadaa47854e9843af` |
| `experiments/browser_chat_probe.py` | `c3975ff7474a9468f0ea83c3aba33982387392984861179d36ba6ac4e799066c` |
| `experiments/browser_login_probe.py` | `31cad1f5639f85754cf5a0a8b0596535cf757a53ac15d958eff5af4cbe0cf870` |
| `tests/test_browser_http_diagnostics.py` | `da8e7acce376245abd1d7e6d75ee60aaa194af76c96327c4e14c9c26b6ef4ea9` |
| `tests/test_browser_directory_greetings_probe.py` (one zero-count expectation) | `08e70ff3e9d26b29028b93580de96a756f4e9eb49966c70ac1378c3dba806148` |

Conclusion: **Verified for the scoped future HTTP diagnostics.** No inference,
Docker workload, old-result update, regrading or old frozen-source edit occurred.
Historical SMALL10 native500/JSON400 and pilot02 HTTP500 causes remain unknown;
new diagnostics cannot reconstruct bodies that were never retained.
