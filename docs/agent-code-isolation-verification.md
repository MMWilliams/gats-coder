# Isolated Python executor verification

Scope: a new standalone executor for trusted software probes and eventually the
five `solve(payload)` engineering cases. This change does not integrate the
executor, enable catalog cases, run model-generated code, or change frozen
runtime04, actual04, or SMALL09 evidence. Job Objects remain process cleanup,
not filesystem/network isolation. No daemon starts, image pulls or installs.

The following matrix was recorded before implementation. Run from
`C:/Users/reese/gats-coder` using the existing test Python:

```powershell
& C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_capability_code_executor.py -W error
```

| Requirement or material risk | Source | Runnable check | Independent pass criterion | Result |
| --- | --- | --- | --- | --- |
| Cached image, Linux daemon, no host fallback | Parent executor contract; existing engineering availability gate | `test_preflight_*`, `test_invalid_*` | Exact pinned digest/image ID; missing/changed engine or image fails closed; no pull/start/host Python | Passed; real metadata and rejection checks |
| Least privilege and no secret/private mount | Parent contract; Docker inspect policy | `test_real_filesystem_environment_and_policy` | Only three staged public files mounted read-only; non-root/read-only/no-new-privileges/cap-drop; host/private canaries inaccessible, clean environment | Passed; actual writes/reads, environment and `/proc/self/status` |
| No network outside isolated container | Parent contract; Docker `none` network | `test_real_network_isolation` | Host listener observes zero connections; host-loopback/LAN/Internet/DNS/IPv6 attempts fail; no non-loopback route | Passed; IPv4/IPv6 off-link attempts return ENETUNREACH, DNS fails, only `lo` exists |
| Candidate results do not imply correctness | Existing private `solve(payload)` grading contract | `test_real_correct_and_wrong_candidates` | Correct fixed solver returns known outputs; wrong solver returns different outputs unchanged; executor receives no expected answers | Passed; actual known Decimal results and unchanged wrong strings |
| Wall timeout and descendant termination | Parent contract; existing post-stop grading invariant | `test_real_wall_timeout_and_descendants`, `test_real_normal_exit_terminates_background_descendant` | Bounded timeout; owned container independently inspected stopped before return; descendants cannot keep the container alive | Passed; actual timeout and normal-exit forks, independent removal query |
| Memory/PID/tmpfs/CPU resource bounds | Parent contract; cgroup/rlimit mechanisms | `test_real_resource_limits`, `test_real_memory_and_cpu_kernel_termination` | Effective cgroup/rlimit values match requested bounds; trusted allocation/fork/disk probes hit limits; CPU quota inspected | Passed; actual OOM/CPU kills, PID/tmpfs exhaustion; CPU bandwidth read from cgroup |
| Bounded stdout/stderr, strict JSON only | Parent stdout-only result contract | `test_real_output_limit`, `test_real_invalid_json` | Large output is cut off and container stopped; duplicate/nonfinite/malformed JSON rejected; no file/archive ingestion | Passed; both actual output streams, six actual malformed-result cases |
| Fail closed on policy mismatch, failed stop/cleanup | Inferred lifecycle risk: CLI exit is not container exit | focused lifecycle tests | No results without matching inspect identity/policy and stopped receipt; cleanup targets only owned run | Passed; real containers plus explicitly injected inspection/transport/cleanup failures |
| Existing code cases remain unavailable | Parent explicitly excludes integration | `test_existing_engineering_cases_remain_unavailable` | Five engineering cases still unavailable; no harness/browser/model edits | Passed |

Initial host metadata: Docker Desktop 4.55.0, Linux Engine 29.1.3,
WSL2 kernel 6.6.87.2; cached `python:3.11-slim` reports Python 3.11.15,
image ID and RepoDigest
`sha256:cdbd05fb6f457ca275ff51ce00d93d865ca0b6a25f5ffb08262d94f6835771e5`.
Metadata is not containment proof. Actual execution evidence appears below.

Container controls are based on [Docker run](https://docs.docker.com/reference/cli/docker/container/run/)
and the [none network driver](https://docs.docker.com/engine/network/drivers/none/).
These tests establish the stated boundaries on this host, not protection against
all container-kernel/daemon vulnerabilities or a compromised host administrator.

## API and result semantics

`IsolatedPythonRunner.preflight()` is metadata-only.
`run(candidate_bytes, input_payloads, limits=Limits())` accepts only UTF-8 candidate
bytes and canonical JSON inputs. The dedicated read-only mount contains exactly
`candidate.py`, `inputs.json` and the fixed `driver.py`. It never contains expected
answers, the repository, profile, credentials, parent private directory or Docker
socket. A separate empty Docker configuration and explicit local endpoint exclude
remote context overrides and proxy/environment injection. Image pulls are disabled.

The fixed driver calls `solve(payload)` for each input, redirects ordinary candidate
printing to stderr, and emits one JSON array on stdout. Host capture bounds both
streams while draining. Duplicate keys, nonfinite numbers, invalid UTF-8, trailing
content, wrong outer type or wrong result count are rejected. No candidate-created
file, symlink or archive is ingested. Values are never corrected or awarded credit.

An `Execution.ok` result establishes execution/protocol success only. A deliberately
wrong solver has `ok=True` and unchanged wrong results. Independent parent-private
grading remains necessary and is not integrated by this change. No expected-values
argument exists. Before returning any result, the executor verifies the created
container's full identity/policy, confirms its stopped state, removes only that
owned full ID, and independently queries its unique ownership label for absence.
Unconfirmed ownership/stop/cleanup withholds the result. Receipts retain the created
and stopped Docker inspect data, state, code/input/driver hashes and bounded stream
hashes; the stream hashes cover captured bytes, not uncaptured generated output.

## Actual evidence and final gate

Final command, exit 0:

```powershell
& C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_capability_code_executor.py -W error --basetemp=C:/Users/reese/outputs/ledger-code-isolation-20261104-03 --junitxml=C:/Users/reese/outputs/ledger-code-isolation-20261104-03.xml
```

This records the completed command. A future run must use a new absent basetemp
and XML path, because pytest clears a reused basetemp directory.

**48 passed in 32.69 seconds**, zero errors, failures or skips. The XML records
32.602 seconds for the test suite. Eighteen returned execution receipts, including
full created/stopped inspection snapshots and raw bounded stream data, remain
under `C:/Users/reese/outputs/ledger-code-isolation-20261104-03`.
Lifecycle failures deliberately have no returned receipt; the executable tests
assert actual creation, withheld results, and targeted cleanup/recovery.

Observed kernel behavior on the recorded host:

- A 32 MiB allocating process was OOM-killed: exit 137 and `OOMKilled:true`.
- A busy loop with per-process `RLIMIT_CPU=1` was killed with exit 137 in 1.783
  seconds including container lifecycle, without wall timeout or OOM.
- A PID limit of 8 allowed 7 children plus the parent, then `fork` failed.
- A 1 MiB `/work` tmpfs rejected a 2 MiB write. Both configured tmpfs mounts
  were writable within their intended scope; capacity exhaustion was tested on
  `/work` specifically.
- Kernel cgroup files reported memory 64 MiB, swap 0, pids 8 and CPU bandwidth
  `50000 100000`. The bandwidth quota was inspected, not throughput-benchmarked.
- Parent and background child were stopped on a 0.7-second host wall deadline;
  total lifecycle took 1.601 seconds. A normal parent exit also terminated its
  background descendant and returned within 0.953 seconds.
- Flooding either stdout or stderr triggered termination and retained at most
  1024 bytes per stream. The bounded host collector is not a claim that candidate
  generation stops at exactly the byte limit.
- Actual environment contained exactly PATH/LANG/HOME/TMPDIR. Host canary reads
  failed through Windows and three Linux host-drive spellings; read-only input
  and root writes failed while designated tmpfs writes succeeded.
- IPv4/IPv6 network attempts were denied, DNS failed, and the host listener saw
  zero connections. `/sys/class/net` contained only loopback.

The earlier 33-pass/two-error run used oversized pytest parameter IDs that exceeded
Windows filename limits before two tests could run. Explicit short IDs repaired
that test-fixture defect without weakening assertions. A subsequent 46-case run
passed, then final input-integrity checks added rejection of Python tuples and
non-string dictionary keys; the final 48-case run above covers the current source.
All older evidence directories are retained.

Independent read-only review caught and resolved attach-client exit handling,
CPU quota representability, actual mount-source verification and canonical-input
coercion edges. The reviewer found no remaining isolation/lifecycle blocker.
After all tests, no executor-labelled container remained; the two pre-existing
stopped, unrelated containers were preserved.

Final source SHA256:

- `code_executor.py`: `283eba11897c3d1e573e914ed4d6d22eb06c20f4aa667ad41a49180cea11ad21`
- `test_capability_code_executor.py`: `ef79c7450b7fe7b915987673406a7ca3e42ab2e4ae05ef48b4cac9b1ac8cba88`

Conclusion: **Verified for the standalone boundaries above on this host.** CPU
seconds are per process, CPU bandwidth applies to the cgroup, and the wall/output
watchdogs run in the host controller. This does not claim aggregate process-tree
CPU seconds, survival of an externally killed controller, arbitrary kernel-escape
protection, coding-task integration, or model capability. No model-generated
candidate, model inference, private grade, external benchmark or desktop adapter
was run. The five engineering cases remain unavailable pending parent integration
and separate frozen model evidence; the 48 checks do not enable them.
