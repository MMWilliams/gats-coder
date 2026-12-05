"""Conversational layer (design SS7.1 adjacent).

Chat is deliberately *outside* the planner: talking to the model never
mutates repo state, never enters propositions, and never consumes planning
budget. What it does share with the agent is the audit surface -- every turn
is appended to a hash-chained journal, so "what did I ask it, what did it
say, and which of those turns led to an episode" is answerable after the
fact. That is the property no transcript-based assistant provides.

Backends are single-shot (`complete(prompt) -> str`), so history is rendered
into the prompt deterministically rather than held server-side.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import ui
from .journal import Journal
from .skills_llm import project_instructions, read_files, repo_tree

SYSTEM = """You are LEDGER, an audit-first coding assistant.

You are talking to an engineer about a specific repository. Answer concretely
and briefly. When you are uncertain about the contents of a file you have not
been shown, say so rather than guessing -- claims you cannot support are the
one thing this system exists to catch.

Change requests are executed right here in this session: the deterministic
planner runs a verified, journaled episode and reports back. You never apply
edits yourself in conversation -- the planner owns edits so they stay
verified and replayable."""

CLASSIFY_PROMPT = """You route messages inside a coding agent's session.
Decide whether the user's message asks for the repository to be CHANGED
(fix, add, implement, refactor, update, remove code; make tests pass) or is
conversation ABOUT it (questions, explanations, opinions, greetings).

User message:
{text}

Respond with ONLY this JSON:
{{"intent": "change" or "chat",
 "task": "<one-line imperative restatement if change, else empty>"}}"""

# The transcript is fed whole. Only when it outgrows this many characters
# (about a quarter of a small local model's window, leaving room for the
# repository context and the answer) are the OLDEST turns folded into a
# summary -- and the fold is journaled, so what the model was told about
# its own past is as auditable as anything else it was told.
DEFAULT_BUDGET_CHARS = 32_000

SUMMARY_PROMPT = """Summarize the earlier part of this session for your own \
later use, in at most 250 words. Keep every file path, command, episode \
name, branch name and result exactly as written. Record decisions and what \
the user asked for. Do not add anything that is not in the text.

{earlier}"""


@dataclass
class Turn:
    role: str  # "user" | "assistant"
    text: str


TOOLS_PROTOCOL = """AVAILABLE TOOLS
{tools}

To use a tool, reply with ONLY one JSON object (no prose around it):
{{"tool": "<server:name>", "arguments": {{...}}}}
You will be shown the result and can then call another tool or answer.
Use tools only when they genuinely help answer the user."""

MAX_TOOL_CALLS_PER_TURN = 5


@dataclass
class Conversation:
    """Rendered-transcript conversation over a single-shot backend."""

    backend: object
    system: str = SYSTEM
    turns: list[Turn] = field(default_factory=list)
    context: str = ""
    journal: Journal | None = None
    # Older turns folded into prose once the transcript outgrew its budget.
    summary: str = ""
    budget_chars: int = DEFAULT_BUDGET_CHARS
    # The session's running markdown notes (sessionnotes.py), and whether the
    # next request must start from them because the context was cleared.
    notes: object = None
    carry_pending: bool = False
    # MCP surface: qualified "server:tool" -> description, and the gated
    # executor closure (qualified, arguments) -> result text.
    tools: dict = field(default_factory=dict)
    tool_call: object = None
    # Shared with the session's gate (see taint.py). A tool result is
    # content from outside the trust boundary, and the conversation is
    # where it enters -- so this is where it has to be recorded, even
    # though what it constrains is what the planner is later allowed to do.
    provenance: object = None

    def add_repo_context(self, root: Path, files: list[str] | None = None) -> None:
        parts = []
        instructions = project_instructions(Path(root))
        if instructions:
            parts.append("PROJECT INSTRUCTIONS (from the repository)\n"
                         + instructions)
        parts.append(f"REPOSITORY FILES\n{repo_tree(Path(root))}")
        if files:
            parts.append("FILE CONTENTS\n" + read_files(Path(root), files))
        self.context = "\n\n".join(parts)

    def render(self, user_text: str) -> str:
        blocks = [self.system]
        if self.context:
            blocks.append(self.context)
        if self.tools:
            listing = "\n".join(f"- {name}: {desc}"
                                for name, desc in sorted(self.tools.items()))
            blocks.append(TOOLS_PROTOCOL.format(tools=listing))
        if self.summary:
            blocks.append("EARLIER IN THIS SESSION (summarized)\n" + self.summary)
        if self.turns:
            transcript = "\n\n".join(
                f"{'User' if t.role == 'user' else 'LEDGER'}: {t.text}"
                for t in self.turns
            )
            blocks.append("CONVERSATION SO FAR\n" + transcript)
        blocks.append(f"User: {user_text}\nLEDGER:")
        return "\n\n".join(blocks)

    def _fit(self) -> None:
        """Fold the oldest turns into the summary once the transcript
        outgrows its budget. Folds down to half the budget so it does not
        happen again on the very next turn. Facts the session must not
        lose -- which episode ran and where its work is -- are carried
        verbatim alongside whatever the model writes."""
        total = sum(len(t.text) + 10 for t in self.turns)
        if total <= self.budget_chars:
            return
        cut = 0
        while cut < len(self.turns) and total > self.budget_chars // 2:
            total -= len(self.turns[cut].text) + 10
            cut += 1
        folded, self.turns = self.turns[:cut], self.turns[cut:]
        earlier = "\n\n".join(
            f"{'User' if t.role == 'user' else 'LEDGER'}: {t.text}"
            for t in folded)
        if self.summary:
            earlier = "Previous summary:\n" + self.summary + "\n\n" + earlier
        try:
            prose = self.backend.complete(
                SUMMARY_PROMPT.format(earlier=earlier[-40_000:])).strip()
        except Exception:
            prose = ""
        if not prose:
            # No model, or a broken one: a bounded digest still beats
            # forgetting.
            prose = "\n".join(
                f"- {'User' if t.role == 'user' else 'LEDGER'}: "
                f"{t.text[:240]}" for t in folded)
        facts = [t.text for t in folded
                 if t.role == "assistant" and t.text.startswith("Episode ")]
        self.summary = prose + ("\nEpisode results so far:\n"
                                + "\n".join(facts) if facts else "")
        if self.journal is not None:
            self.journal.append("CHAT_SUMMARY", folded=len(folded),
                                text=self.summary)

    @staticmethod
    def _tool_request(reply: str) -> tuple[str, dict] | None:
        """A tool call is a reply that IS one JSON object with a 'tool'
        key -- anything else is prose for the user."""
        stripped = reply.strip()
        if not stripped.startswith("{"):
            return None
        from .llm import extract_json
        obj = extract_json(stripped)
        if not obj or "tool" not in obj:
            return None
        args = obj.get("arguments")
        return str(obj["tool"]), (args if isinstance(args, dict) else {})

    def ask(self, user_text: str, progress=None) -> str:
        def say(text):
            if progress is not None:
                try:
                    progress(text)
                except Exception:
                    pass

        if self.journal is not None:
            self.journal.append("CHAT_USER", text=user_text)
        self._fit()
        pending = user_text
        reply = ""
        for _ in range(MAX_TOOL_CALLS_PER_TURN + 1):
            reply = self.backend.complete(self.render(pending)).strip()
            self.turns.append(Turn("user", pending))
            call = self._tool_request(reply) if self.tool_call else None
            if call is None:
                break
            name, args = call
            say(f"calling tool {name}")
            if self.journal is not None:
                self.journal.append("MCP_CALL", tool=name, arguments=args)
            result = self.tool_call(name, args)
            say("thinking about the tool result")
            # A refusal is our own fixed string and carries nothing from the
            # server; a TOOL ERROR still does, so it taints like any result.
            denied = result.startswith("DENIED")
            if self.provenance is not None and not denied:
                self.provenance.note(f"mcp:{name}")
            if self.journal is not None:
                self.journal.append(
                    "MCP_RESULT", tool=name, chars=len(result),
                    denied=denied)
            self.turns.append(Turn("assistant",
                                   f"[tool] {name} {json.dumps(args)}"))
            pending = (f"TOOL RESULT {name}:\n{result[:4000]}\n\n"
                       "Continue: answer the user, or call another tool.")
        self.turns.append(Turn("assistant", reply))
        if self.journal is not None:
            self.journal.append("CHAT_ASSISTANT", text=reply,
                                backend=getattr(self.backend, "id", "?"))
        return reply

    def classify(self, user_text: str) -> tuple[str, str]:
        """Route a message: ("change", task) or ("chat", ""). Fails safe --
        anything unparseable is conversation, never an accidental episode."""
        from .llm import extract_json
        try:
            obj = extract_json(self.backend.complete(
                CLASSIFY_PROMPT.format(text=user_text)))
        except Exception:
            return "chat", ""
        if not obj or obj.get("intent") != "change":
            return "chat", ""
        task = str(obj.get("task") or "").strip() or user_text.strip()
        return "change", task

    def record_episode(self, user_text: str, task: str, outcome: dict,
                       summary: str) -> None:
        """Link conversation and episode in both directions: journal entries
        answer 'which turn launched which episode', and the transcript keeps
        the result so follow-up questions have it as context."""
        if self.journal is not None:
            self.journal.append("EPISODE_LAUNCHED", text=user_text, task=task,
                                journal=str(outcome.get("journal", "")))
            self.journal.append("EPISODE_RESULT",
                                success=bool(outcome.get("success")),
                                plan=list(outcome.get("plan", [])),
                                escalation=outcome.get("escalation"),
                                branch=outcome.get("branch"),
                                worktree=outcome.get("worktree"),
                                merged=outcome.get("merged"),
                                summary=summary)
        self.turns.append(Turn("user", user_text))
        self.turns.append(Turn("assistant", summary))

    def transcript(self) -> str:
        return "\n\n".join(
            f"{'You' if t.role == 'user' else 'LEDGER'}: {t.text}"
            for t in self.turns
        )


HELP = """Commands:
  /help              show this
  /do <task>         run a change episode without the intent check
  /tools             list connected MCP tools
  /context <files>   inline file contents into the conversation context
  /tree              re-read the repository file list
  /clear             forget the conversation (keeps repo context)
  /save <path>       write the transcript to a file
  /status            model, permissions, session, where keys live
  /sessions          earlier sessions here (resume: ledger -r <n>)
  /voice-input [on|off|status]     local push-to-talk input
  /voice-response [on|off|status]  speak final replies and task updates
  /exit              leave chat
Plain messages are routed automatically: browser tasks use the local browser,
questions get answers, and change requests run as verified, journaled episodes.
Describe a site/login task normally; credentials use separate hidden prompts."""


def _notify_completion(callback, kind, status, text):
    if callback is not None:
        try:
            callback(kind, status, text)
        except Exception:
            # Speech is additive; a failed notification cannot change an
            # already observed task outcome or prevent typed work continuing.
            pass


def _run_change(conv: Conversation, runner, user_text: str, task: str,
                input_fn, output_fn, confirm: bool, busy,
                root: Path | None = None, on_completion=None) -> None:
    if confirm:
        try:
            resp = input_fn(f"run episode for: {task!r}? [Y/n] ")
        except (EOFError, KeyboardInterrupt):
            output_fn("cancelled")
            _notify_completion(on_completion, 'change', 'cancelled', '')
            return
        if resp.strip().lower() in ("n", "no"):
            output_fn("not running it -- rephrase or use /do <task>")
            _notify_completion(on_completion, 'change', 'cancelled', '')
            return
    try:
        with busy("starting the episode") as progress:
            outcome = runner(task, progress=progress)
    except KeyboardInterrupt:
        # Ctrl+C stops the work, not the session -- and the journal written
        # so far still verifies and replays.
        output_fn(f"interrupted {ui.DASH} the episode stopped; its journal so far "
                  "is still valid")
        _notify_completion(on_completion, 'change', 'cancelled', '')
        return
    except Exception as exc:
        output_fn(f"episode failed to start: {exc}")
        _notify_completion(on_completion, 'change', 'error', str(exc))
        return
    summary = outcome.get("summary_plain", "")
    output_fn(outcome.get("summary_styled", summary))
    # The episode's work is on its own branch in its own worktree. Until it
    # is brought into the repository this conversation reads, the model's
    # honest answer to "launch it" is that there is nothing here -- which
    # is exactly what happened. Fast-forward only, gated, and journaled.
    merge = outcome.get("merge")
    if outcome.get("success") and merge is not None:
        branch, worktree = outcome.get("branch"), outcome.get("worktree")
        wanted = True
        if not outcome.get("merge_auto"):
            try:
                resp = input_fn(f"bring the result into the repository "
                                f"(fast-forward to {branch})? [Y/n] ")
            except (EOFError, KeyboardInterrupt):
                resp = "n"
            wanted = resp.strip().lower() not in ("n", "no")
        merged, detail = merge() if wanted else (False, "declined")
        outcome["merged"] = merged
        note = (f"Merged into the repository ({detail})." if merged else
                f"Not merged ({detail}); the result is on branch {branch} "
                f"in {worktree}.")
        output_fn(note)
        summary = f"{summary} {note}"
        if merged and root is not None:
            conv.add_repo_context(root)
    conv.record_episode(user_text, task, outcome, summary)
    _notify_completion(on_completion, 'change', 'passed' if outcome.get('success') else 'failed', summary)


AUTO_CONTINUES = 3
_ERRORS = ('Browser error', 'Routing error', 'Error', 'error:', 'Browser cleanup error')


def _noted(busy, output_fn, notes):
    """busy/output_fn that also write every step, reply and error to the
    session notes; errors print in the failure colour so they stand out."""
    from contextlib import contextmanager

    @contextmanager
    def noted_busy(label):
        with busy(label) as progress:
            shown = getattr(progress, "log", None)

            def log(*lines):
                for line in lines:
                    notes.add("step", line)
                if callable(shown):
                    shown(*lines)
            progress.log = log
            yield progress

    def noted_output(text):
        text = str(text)
        error = text.startswith(_ERRORS)
        notes.add("error" if error else "ledger", text)
        output_fn(ui.bad(text) if error else text)
    return noted_busy, noted_output


def dispatch(conv: Conversation, root: Path, line: str, *, input_fn=input,
             output_fn=print, runner=None, browser=None, busy=None,
             confirm=True, classify_fallback=True, on_completion=None) -> bool:
    """One natural-message path; private browser content never enters conv."""
    if busy is None:
        from .tui import spinner as busy
    redact = browser.redact if browser is not None else lambda text:text
    if redact(line) != line:
        output_fn('Use the private credential prompts instead of putting credentials in chat.')
        return False
    intent,task='chat',''
    routed=False
    if browser is not None:
        from .browser_chat import BrowserRoutingUnavailable
        try:
            with busy('reading your request'):
                intent,task=browser.route(line)
            if intent not in {'browser','change','chat'}:
                raise ValueError('Invalid routing decision; no action started')
            routed=True
        except BrowserRoutingUnavailable as exc:
            if browser.active or browser.looks_like_browser_request(line):
                message=redact(str(exc));browser.clear();output_fn(message)
                return False
            # Optional local browser unavailable: preserve ordinary configured
            # chat/coding behavior without sending browser context with it.
        except KeyboardInterrupt:
            browser.clear();output_fn('interrupted');return False
        except Exception as exc:
            message=redact(str(exc));browser.clear()
            output_fn('Routing error: '+message);return False
    if not routed and runner is not None and classify_fallback:
        with busy('reading your request'):
            intent,task=conv.classify(line)
    if redact(task) != task:
        output_fn('The routed task matched private credentials; no action started.')
        return False
    if intent=='browser':
        if browser is None:
            output_fn('The local browser is unavailable in this session.');return False
        if conv.journal is not None:
            conv.journal.append('BROWSER_REQUEST', mode='local')
        status='returned'
        notes=getattr(conv,'notes',None)
        try:
            with busy('working in the browser') as progress:
                if notes is not None and conv.carry_pending:
                    # First request after a clear: it starts from the session notes.
                    conv.carry_pending=False
                    reply=redact(browser.continue_fresh(line+'\n\n'+notes.carryover(),progress=progress,
                                                        user_text=line))
                else:
                    reply=redact(browser.ask(line,progress=progress))
                for _ in range(AUTO_CONTINUES if notes is not None else 0):
                    if not getattr(browser,'context_full',lambda:False)():
                        break
                    progress.log(ui.warn('● context full: clearing it and continuing from the session notes'))
                    reply=redact(browser.continue_fresh(
                        'Continue this unfinished task: '+line+'\n\n'+notes.carryover(),progress=progress,
                        user_text=line))
            output_fn(reply)
            _notify_completion(on_completion, 'browser', 'returned', reply)
            return True
        except KeyboardInterrupt:
            status='cancelled';browser.clear();output_fn('Browser task cancelled.')
            _notify_completion(on_completion, 'browser', 'cancelled', '')
            return False
        except Exception as exc:
            status='error';message=redact(str(exc));browser.clear()
            output_fn('Browser error: '+message)
            _notify_completion(on_completion, 'browser', 'error', message)
            return False
        finally:
            if conv.provenance is not None:
                conv.provenance.note('browser')
            if conv.journal is not None:
                conv.journal.append('BROWSER_RESULT', source='browser', untrusted=True,
                                    local_only=True,status=status)
    if intent=='change':
        if runner is None:
            output_fn('Change episodes are unavailable here (not a configured Git repository).')
            return False
        _run_change(conv,runner,line,task or line,input_fn,output_fn,
                    confirm=confirm,busy=busy,root=root,on_completion=on_completion)
        return True
    try:
        with busy('thinking') as progress:
            reply=conv.ask(line,progress=progress)
        output_fn(reply)
        _notify_completion(on_completion, 'chat', 'returned', reply)
        return True
    except KeyboardInterrupt:
        output_fn('interrupted')
        _notify_completion(on_completion, 'chat', 'cancelled', '')
        return False
    except Exception as exc:
        message = redact(str(exc))
        output_fn('backend error: '+message)
        _notify_completion(on_completion, 'chat', 'error', message)
        return False


def repl(conv: Conversation, root: Path, *, input_fn=input,
         output_fn=print, runner=None, browser=None, busy=None, greet=True,
         commands: dict | None = None, voice=None) -> int:
    if voice is not None:
        voice.bind(input_fn, output_fn, redact=browser.redact if browser is not None else None)
        input_fn = voice.read
    try:
        return _repl_loop(conv,root,input_fn=input_fn,output_fn=output_fn,
                          runner=runner,browser=browser,busy=busy,greet=greet,commands=commands,voice=voice)
    finally:
        if voice is not None:
            voice.close()
        if browser is not None:
            try:browser.close()
            except Exception as exc:output_fn('Browser cleanup error: '+str(exc))


def _repl_loop(conv: Conversation, root: Path, *, input_fn=input,
         output_fn=print, runner=None, busy=None, greet=True,
         commands: dict | None = None, browser=None, voice=None) -> int:
    """Interactive loop -- the one session for everything. `input_fn` /
    `output_fn` are injected so the loop is testable without a terminal;
    `runner` (task_text -> outcome dict) executes change episodes inline;
    `busy(label)` is an optional progress context manager (the spinner).
    """
    # One implementation everywhere: the spinner yields a live Progress
    # handle and simply renders nothing when the output is not a terminal,
    # so callers always get a working handle.
    if busy is None:
        from .tui import spinner as busy
    if conv.journal is not None and conv.notes is None:
        from .sessionnotes import SessionNotes
        conv.notes = SessionNotes(conv.journal.path)
    if conv.notes is not None:
        busy, output_fn = _noted(busy, output_fn, conv.notes)
        output_fn(ui.dim(f"session {conv.notes.session_id} {ui.SEP} notes {conv.notes.path}"))
    if greet:  # the TUI banner already says this
        if browser is not None:
            output_fn('LEDGER. Describe a browser task, ask a question, or request a code change. /help for commands.')
        elif runner is not None:
            output_fn("LEDGER. Ask about the repo, or just say what to "
                      "change -- changes run as verified, journaled "
                      "episodes right here. /help for commands.")
        else:
            output_fn("LEDGER chat. /help for commands, /exit to leave.")
    while True:
        try:
            line = input_fn("> ").strip()
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            return 0
        if not line:
            continue
        if conv.notes is not None and line != "/clear":
            conv.notes.add("you", line)
        if (browser is not None and line not in {'/exit','/quit','/clear','/help'}
                and browser.redact(line) != line):
            output_fn('Use the private credential prompts instead of putting credentials in chat.')
            continue
        if line in ("/exit", "/quit"):
            return 0
        if voice is not None:
            handled = voice.command(line)
            if handled is not None:
                output_fn(handled)
                continue
        if line == "/help":
            output_fn(HELP)
            continue
        if line == "/clear":
            if browser is not None:
                browser.clear()
            conv.turns.clear()
            conv.summary = ""
            if conv.notes is None:
                output_fn("conversation cleared")
                continue
            from .tui import interactive
            if interactive():
                print("[2J[H", end="", flush=True)  # clear the screen
            conv.notes.add("clear", "context cleared; continuing from these notes")
            conv.summary = conv.notes.carryover()
            conv.carry_pending = True
            output_fn(f"context cleared {ui.SEP} session {conv.notes.session_id} continues from "
                      f"{conv.notes.path}")
            continue
        if line == "/tree":
            conv.add_repo_context(root)
            output_fn("repository context refreshed")
            continue
        if line == "/tools":
            if browser is not None:
                output_fn('Browser tasks route automatically to the local browser, with private login prompts when needed.')
            if not conv.tools:
                output_fn('no MCP tools connected -- configure '
                          '"mcp": {"servers": {...}} in .ledger/config.json')
            else:
                for name, desc in sorted(conv.tools.items()):
                    output_fn(f"  {name}  {desc}")
            continue
        if line.startswith("/context"):
            files = line.split()[1:]
            if not files:
                output_fn("usage: /context <path> [path ...]")
                continue
            conv.add_repo_context(root, files)
            output_fn(f"context now includes {len(files)} file(s)")
            continue
        if line.startswith("/save"):
            parts = line.split(maxsplit=1)
            if len(parts) != 2:
                output_fn("usage: /save <path>")
                continue
            Path(parts[1]).write_text(conv.transcript(), encoding="utf-8")
            output_fn(f"transcript written to {parts[1]}")
            continue
        if line.startswith("/do"):
            task = line[3:].strip()
            if not task:
                output_fn("usage: /do <what you want changed>")
                continue
            if runner is None:
                output_fn("change episodes are unavailable here "
                          "(not a git repository)")
                continue
            _run_change(conv, runner, line, task, input_fn, output_fn,
                        confirm=False, busy=busy, root=root,
                        on_completion=voice.on_completion if voice is not None else None)
            continue
        if commands and line in commands:
            output_fn(commands[line]())
            continue
        if line.startswith("/"):
            output_fn(f"unknown command {line.split()[0]!r} -- /help for the list")
            continue
        dispatch(conv,root,line,input_fn=input_fn,output_fn=output_fn,
                 runner=runner,browser=browser,busy=busy,
                 on_completion=voice.on_completion if voice is not None else None)
    return 0
