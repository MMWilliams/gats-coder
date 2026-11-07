# Browser terminal protocol verification

Scope: implement the existing `task_finish-v1` design after SMALL18 selected an
unbounded answer string and repeated plans until the output cap. No new unattended
model trial runs before these behavior fixes and software checks. This experiment
does not prove better action selection, source readback or truthful completion.

The public terminal summary bound is1024 Unicode characters: a concise status
report can reference larger saved artifacts. Both transports validate this bound
without truncation. Schema minLength/maxLength constrain size; local validation
also rejects whitespace-only summaries. We deliberately avoid adding general
regex support: the pinned [llama.cpp schema converter](https://github.com/ggml-org/llama.cpp/blob/b10969/grammars/README.md#L175)
has pattern limitations, and the current tool-schema compiler rejects that keyword.

| Requirement / risk | Source | Runnable check | Explicit pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Explicit terminal decision preserves authorship | agent-terminal-tool-design.md; user no live help requirement | New test_browser_terminal_protocol.py native/JSON scripted integrations | Sole registered finish appends exact original call/ID/raw JSON and issued receipt; returns typed decision; no extra model request or synthetic assistant final | Pass;74 focused and1076 assembled |
| Bounded summary and strict status | SMALL18 output loop; public interface above | New broker/schema tests at1024/1025, Unicode, blank, extra fields | Native and JSON local validation agree; no truncation, argument repair or hidden outcome inference | Pass;56 broker plus native/JSON bounds |
| No effects from mixed finish/action turn | Existing design; ordered batch invariant | Finish before/after a browser write; malformed and over-budget cases | Entire mixed batch rejects before any dispatch, all call responses/IDs and attempts retained | Pass;including mixed/sole malformed-call regressions |
| Receipts cannot be forged or replayed | Existing exact-receipt design | Broker identity/mutation/argument/new-request tests; ordinary tool returns finish-shaped text | Only own registered broker's exact successful receipt terminates; webpage/tool text never terminates | Pass;including redaction integrity |
| Resource guards still apply | Existing max_tools/provider admission; probe deadline | Last tool slot, over-limit, before_tool_dispatch exception and provider token/length errors | Allowed final slot works; no terminal call dispatch after limits/guard failure; malformed capped reply remains an error with zero actions | Pass;core and profile guard cases |
| Context/readback contracts preserved | Existing pinned-source/controller rules | Empty forbidden reader menu and provider-recovery integrations | Terminal registration cannot turn an otherwise forbidden menu into admission; finish does not credit or bypass readback | Pass;empty required menus and existing pin contracts |
| Legacy callers unchanged | Current614 gate; normal CLI and capability runner consumers | Existing browser, chat and capability runner suites plus opt-in tests | Legacy answer schema/history/return semantics preserved; opt-in unexpected text is visible protocol failure | Pass;1076 assembled including existing capability worker |
| No inferred completion callback | User prompt-only trial boundary; design | Opt-in with check_complete callback | Reject combination before side effects; legacy callback unchanged | Pass;opt-in rejection and legacy callback |

Run from `C:/Users/reese/gats-coder` using
`C:/Users/reese/miniconda3/python.exe -B -m pytest -q ... --tb=short -W error`.
Preserve fail-first/final XML in new `outputs/ledger-terminal-*-20261104-01`
directories; never overwrite SMALL17/18 results or earlier gates. Root owns
browser.py; collaborators own the new broker module, new tests and chat/probe
wiring. Requirements were recorded before root behavior edits; final evidence follows.

Actual model trials, model weights/settings, private grading fixtures, code
executor behavior, mobile UI and speech are excluded from this change. Existing
independent outcomes still decide truth; a typed completed claim may fail them.


The production change is limited to browser.py, browser_chat.py, cli.py, the
directory collector and new browser_terminal.py. Normal chat selects
`browser.completion_protocol="task_finish-v1"`; the collector has the matching
explicit option. Default legacy behavior and the router remain unchanged. The
capability evaluation worker still uses legacy finals; its opt-in setup, worker
and metrics integration remain separate backlog work.

Component evidence, all with warnings as errors:

- Broker:56 fail-first cases before the missing module was implemented;56 final
  passes. See [broker verification](browser-terminal-contract-verification.md).
- Core:26 failures/16 passes before the Agent API; reviewer regressions reproduced
  receipt redaction, malformed mixed/sole calls and shared-provider mode leakage
  before their fixes. Final74 focused and452 affected checks pass. The public
  full28-tool menu plus terminal tool retains ordinary initial admission, and
  native-parser fallback retains the terminal-only JSON contract. See
  [protocol verification](browser-terminal-protocol-verification.md).
- Profile:23 failures/3 passes before wiring. Additional failures caught normal
  and internal cleanup evidence loss, malformed post-stop envelopes and wrapper
  observer exceptions. Final229 affected checks pass, including35 new cases with
  actual loopback HTTP/SQLite. A completed claim with zero outreach still fails
  the original one post-stop grade. See
  [profile verification](browser-terminal-profile-verification.md).

The cleanup regression checks require detached terminal-only evidence before the
Agent is discarded, cleanup even when the observer raises, observer unregister
on close, and no observer execution in legacy mode. Normal chat retains no added
fact snapshot across private clear. Each terminal attempt keeps its original call
and an accepted or explicit error receipt. Nonterminal dispatch is reconciled
separately; no broker result fabricates a UI action or readback credit.

Root's final assembled gate passed **1076 tests**, zero failures/errors/skips,
exit0, in288.12seconds (JUnit suite287.998). It includes34 test modules covering
the prior614-check gate, all165 new terminal cases, normal chat/CLI/login/privacy,
probes and the existing capability model runner. Counts above overlap; do not sum
them. Evidence directory:
`C:/Users/reese/outputs/ledger-terminal-agent-20261104-01`.
`gate-command-v2.json` records the exact working directory and argv used. XML
`browser-final.xml` SHA256:
`3fc20853f741e47f72de7b863673f0b64d44f38cefbc61b7ea3526181090dbb4`.

`gate-before-v2.json` and `gate-after-v2.json` prove unchanged bytes for115 runtime
files and36 test inputs (34 modules, the public saved-menu fixture and conftest)
through the assembled gate. The five production paths above are the only runtime
delta from frozen13. An initial before-capture was preserved before the final
wrapper review correction; no tests or inference ran from its command. Distinct
v2 receipts bind the actual final run. Independent source review found no remaining
blocker on these exact bytes. No existing test assertion or historical trial was
modified.

Conclusion: the software contracts above are verified. No new unattended model
trial ran, no model weights/settings changed, and no new autonomous success is
claimed. SMALL18 remains0/12. A fresh frozen trial must establish whether the new
protocol improves action selection and successful completion; larger cohorts
remain deferred.
