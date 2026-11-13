"""Voice for the unified session: speak to it, hear the outcome.

No new Python dependencies -- the same "shell out to a real tool" pattern
the LLM backends use. ffmpeg records, whisper.cpp transcribes locally,
piper speaks. Speech engines run locally; transcripts follow the normal
request routing and the user's chosen chat/coding backend.

Two rules the design is built around:

1. **Voice never approves a gate.** "yes" is the most mis-transcribed word
   there is, and here it can push a branch or open a pull request. When the
   session asks for confirmation, this module hands the keyboard back.
2. **Never read code aloud.** The terminal keeps the full detail; the
   spoken channel gets a summary, because a diff read out is noise.
"""

from __future__ import annotations

import os
import ipaddress
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
import urllib.request

from . import ui

HOME_DIR = Path.home() / ".ledger"


# -- locating the tools ------------------------------------------------------

def _first_existing(*paths):
    for p in paths:
        if p and Path(p).is_file():
            return str(p)
    return None


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def find_player() -> list[str] | None:
    if shutil.which("ffplay"):
        return [shutil.which("ffplay"), "-nodisp", "-autoexit",
                "-loglevel", "quiet"]
    if sys.platform == "darwin" and shutil.which("afplay"):
        return [shutil.which("afplay")]
    if shutil.which("aplay"):
        return [shutil.which("aplay"), "-q"]
    return None


def find_whisper() -> tuple[str | None, str | None]:
    """(binary, model). Env overrides win, then ~/.ledger/whisper."""
    exe = os.environ.get("LEDGER_WHISPER_BIN") or shutil.which("whisper-cli")
    if not exe:
        exe = _first_existing(
            HOME_DIR / "whisper" / "Release" / "whisper-cli.exe",
            HOME_DIR / "whisper" / "whisper-cli.exe",
            HOME_DIR / "whisper" / "whisper-cli",
            HOME_DIR / "whisper" / "build" / "bin" / "whisper-cli")
    model = os.environ.get("LEDGER_WHISPER_MODEL")
    if not model:
        models = HOME_DIR / "whisper" / "models"
        found = list(models.glob("ggml-*.bin")) if models.is_dir() else []
        def rank(path):
            for index, prefix in enumerate(('ggml-tiny.en', 'ggml-tiny', 'ggml-base.en', 'ggml-base')):
                if path.name == prefix + '.bin' or path.name.startswith(prefix + '-'):
                    return index, path.stat().st_size, path.name
            return 10, path.stat().st_size, path.name
        found.sort(key=rank)
        model = str(found[0]) if found else None
    return exe, model


def find_piper() -> tuple[str | None, str | None]:
    """(binary, voice model)."""
    exe = os.environ.get("LEDGER_PIPER_BIN") or shutil.which("piper")
    model = os.environ.get("LEDGER_PIPER_VOICE")
    if not model:
        voices = HOME_DIR / "voices"
        found = sorted(voices.glob("*.onnx")) if voices.is_dir() else []
        model = str(found[0]) if found else None
    return exe, model


# -- microphone --------------------------------------------------------------

def list_input_devices() -> list[str]:
    """Names ffmpeg will accept for -i, best effort per platform."""
    ff = find_ffmpeg()
    if not ff or sys.platform != "win32":
        return []
    proc = subprocess.run([ff, "-hide_banner", "-list_devices", "true",
                           "-f", "dshow", "-i", "dummy"],
                          capture_output=True, text=True, errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    return re.findall(r'"([^"]+)"\s*\(audio\)', out)


def _mic_args(device: str | None) -> list[str]:
    system = platform.system()
    if system == "Windows":
        dev = device or (list_input_devices() or [None])[0]
        if not dev:
            raise RuntimeError("no microphone found (ffmpeg -list_devices)")
        return ["-f", "dshow", "-i", f"audio={dev}"]
    if system == "Darwin":
        return ["-f", "avfoundation", "-i", f":{device or '0'}"]
    return ["-f", "pulse", "-i", device or "default"]


class Recorder:
    """Push-to-talk capture straight to the 16 kHz mono WAV whisper wants."""

    def __init__(self, device: str | None = None, max_seconds: int = 120):
        self.ffmpeg = find_ffmpeg()
        if not self.ffmpeg:
            raise RuntimeError("ffmpeg is required to record audio")
        self.device = device
        self.max_seconds = max_seconds

    def record(self, out_wav: Path, stop_signal) -> Path:
        """Record until `stop_signal()` returns (it blocks, e.g. waiting on
        Enter), then close the file cleanly."""
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               *_mic_args(self.device),
               "-t", str(self.max_seconds),
               "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True)
        try:
            stop_signal()
        finally:
            try:
                # 'q' is ffmpeg's clean stop: it finalises the WAV header.
                proc.communicate(input="q", timeout=10)
            except Exception:
                proc.kill()
                proc.wait(timeout=5)
        return out_wav


# -- speech to text ----------------------------------------------------------

_TIMESTAMP = re.compile(r"^\s*\[[\d:.\s\->]+\]\s*")
_NON_SPEECH = re.compile(
    r"[\(\[](BLANK_AUDIO|blank_audio|music|silence|inaudible|sound)"
    r"[^\)\]]*[\)\]]", re.IGNORECASE)


class WhisperCppSTT:
    """Local transcription via the whisper.cpp CLI. Nothing leaves the box."""

    id = "whisper.cpp"

    def __init__(self, binary: str | None = None, model: str | None = None,
                 threads: int | None = None):
        found_bin, found_model = find_whisper()
        self.binary = binary or found_bin
        self.model = model or found_model
        if not self.binary or not self.model:
            raise RuntimeError(
                "whisper.cpp not found: set LEDGER_WHISPER_BIN and "
                "LEDGER_WHISPER_MODEL, or install into ~/.ledger/whisper")
        self.threads = threads or max(2, (os.cpu_count() or 4) // 2)

    def transcribe(self, wav: Path) -> str:
        proc = subprocess.run(
            [self.binary, "-m", self.model, "-f", str(wav), "-nt",
             "-t", str(self.threads)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(f"whisper failed: {proc.stderr.strip()[:300]}")
        lines = [_TIMESTAMP.sub("", ln).strip()
                 for ln in proc.stdout.splitlines()]
        text = " ".join(ln for ln in lines if ln)
        text = _NON_SPEECH.sub("", text)      # tags are not words
        return re.sub(r"\s+", " ", text).strip()


# -- text to speech ----------------------------------------------------------

class PiperTTS:
    """Local neural speech. Needs a .onnx voice in ~/.ledger/voices."""

    id = "piper"

    def __init__(self, binary: str | None = None, model: str | None = None):
        found_bin, found_model = find_piper()
        self.binary = binary or found_bin
        self.model = model or found_model
        self.player = find_player()
        if not self.binary or not self.model:
            raise RuntimeError(
                "piper not found: install piper-tts and put a voice in "
                "~/.ledger/voices (or set LEDGER_PIPER_VOICE)")
        if not self.player:
            raise RuntimeError("no audio player found (install ffmpeg)")

    def synthesize(self, text: str, out_wav: Path) -> Path:
        """Generate a local WAV without opening an audio device."""
        import wave
        out_wav = Path(out_wav)
        if out_wav.exists():
            raise ValueError('Speech output already exists; choose a new path')
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        process = subprocess.run([self.binary, '-m', self.model, '-f', str(out_wav)],
                                 input=text, capture_output=True, text=True, timeout=120)
        if process.returncode != 0 or not out_wav.is_file():
            raise RuntimeError('Local speech synthesis failed')
        try:
            with wave.open(str(out_wav), 'rb') as audio:
                if audio.getnframes() == 0:
                    raise ValueError('Empty speech audio')
        except (wave.Error, EOFError, ValueError) as exc:
            raise RuntimeError('Local speech synthesis returned invalid audio') from exc
        return out_wav

    def speak(self, text: str):
        if not text.strip():
            return True
        try:
            with tempfile.TemporaryDirectory(prefix='ledger-say-') as folder:
                tmp = self.synthesize(text, Path(folder) / 'speech.wav')
                return subprocess.run([*self.player, str(tmp)],
                                      capture_output=True, timeout=300).returncode == 0
        except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
            return False


def _local_voice_url(value):
    try:
        parts = urlsplit(value)
        host = '127.0.0.1' if parts.hostname == 'localhost' else parts.hostname
        if (parts.scheme not in ('http', 'https') or not host
                or not ipaddress.ip_address(host).is_loopback or parts.username is not None
                or parts.password is not None or parts.path not in ('', '/')
                or parts.query or parts.fragment or any(c.isspace() or ord(c) < 32 for c in value)):
            raise ValueError()
        port = parts.port
        if port is not None and not 1 <= port <= 65535:
            raise ValueError()
        if ':' in host:
            host = '[' + host + ']'
        return parts.scheme + '://' + host + (':' + str(port) if port is not None else '')
    except (TypeError, ValueError):
        raise ValueError('Speech services must use a loopback HTTP(S) origin without credentials') from None


class _NoSpeechRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        raise ValueError('Speech service redirects are disabled')


class VoiceForgeTTS:
    """Speak in a voice we own outright, served by a warm local daemon.

    voiceforge mints identities in its own VITS speaker space and verifies
    them against every real speaker in the corpus, so this is the one engine
    here whose output carries no licence question and no third party's voice
    actor. It also watermarks by default, which is the EU AI Act Article 50
    marking obligation rather than a nicety.

    Deliberately over HTTP and not by import. voiceforge needs torch and a
    CUDA context and LEDGER has no dependencies at all; keeping the boundary
    at loopback means neither project constrains the other's environment, and
    voiceforge stays independently runnable and independently testable. Start
    it with:

        conda run -n voiceforge python -m runtime.speak_server

    If it is not running we raise, and resolve_tts falls through to piper and
    then to the OS voice. A missing daemon must never mean a silent agent.
    """

    id = "voiceforge"

    def __init__(self, url: str | None = None, voice: str | None = None):
        self.url = _local_voice_url(url or os.environ.get("LEDGER_VOICEFORGE_URL")
                                    or "http://127.0.0.1:8124")
        self.voice = voice or os.environ.get("LEDGER_VOICEFORGE_VOICE")
        self.player = find_player()
        if not self.player:
            raise RuntimeError("no audio player found (install ffmpeg)")
        info = self._get("/health", timeout=2)
        if not info.get("ok"):
            raise RuntimeError(f"voiceforge daemon at {self.url} is not ready")
        self.detail = f"voiceforge {info.get('voice') or 'base'}"

    def _get(self, path: str, timeout: float = 2.0) -> dict:
        import json as _json
        import urllib.request
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoSpeechRedirect()).open(self.url + path, timeout=timeout) as r:
                return _json.loads(r.read().decode("utf-8"))
        except Exception as exc:                      # noqa: BLE001
            raise RuntimeError(
                f"voiceforge daemon not reachable at {self.url}: {exc}") from exc

    def speak(self, text: str):
        if not text.strip():
            return True
        import json as _json
        import urllib.request
        payload = {"text": text}
        if self.voice:
            payload["voice"] = self.voice
        tmp = Path(tempfile.gettempdir()) / f"ledger-vf-{os.getpid()}.wav"
        try:
            request = urllib.request.Request(
                self.url + "/speak",
                data=_json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"})
            with urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoSpeechRedirect()).open(request, timeout=120) as response:
                audio = response.read()
            if len(audio) > 44:
                tmp.write_bytes(audio)
                played = subprocess.run([*self.player, str(tmp)],
                                        capture_output=True, timeout=300)
                return getattr(played, 'returncode', 0) == 0
            return False
        except (OSError, subprocess.SubprocessError, ValueError):
            return False
        finally:
            tmp.unlink(missing_ok=True)


class SapiTTS:
    """Zero-install Windows fallback: the built-in speech synthesiser."""

    id = "sapi"

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("SAPI is Windows-only")
        self.powershell = shutil.which("powershell") or "powershell"

    def speak(self, text: str) -> bool:
        if not text.strip():
            return True
        safe = text.replace("'", "''")
        script = ("Add-Type -AssemblyName System.Speech; "
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.Speak('" + safe + "')")
        try:
            process = subprocess.run([self.powershell, "-NoProfile", "-Command", script],
                                     capture_output=True, timeout=300)
            return process.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False


class NullTTS:
    id = "off"

    def speak(self, text: str) -> None:
        return


def resolve_tts(kind: str = "auto"):
    """voiceforge -> piper -> sapi -> silent, unless one is demanded.

    voiceforge leads the auto chain because it is the only engine whose
    identity we own and can ship commercially, and because it watermarks.
    It is also the only one that can be absent, so the chain matters: a
    daemon that is not running must degrade to piper, never to silence.
    """
    kind = (kind or "auto").lower()
    if kind in ("off", "none"):
        return NullTTS()
    if kind in ("voiceforge", "vf"):
        return VoiceForgeTTS()
    if kind == "piper":
        return PiperTTS()
    if kind == "sapi":
        return SapiTTS()
    for factory in (VoiceForgeTTS, PiperTTS, SapiTTS):
        try:
            return factory()
        except Exception:
            continue
    return NullTTS()


# -- what is worth saying out loud -------------------------------------------

_SKIP_LINE = re.compile(
    r"^\s*(?:[\\/]|[A-Za-z]:[\\/]|\$|>|#|\||[-+]{3}|@@|\d+\s*\|)")
_PATHY = re.compile(r"(?:[A-Za-z]:[\\/]|/)[^\s]{8,}")
# Code read aloud is noise: keywords, calls, and operator soup all disqualify
# a line from the spoken channel while the terminal still shows it in full.
_CODEY = re.compile(
    r"[{}<>;=]{2,}|::|-->|\w+\([^)]*\)"
    r"|\b(?:def|class|import|from|return|elif|lambda|assert)\b")


def spoken_summary(text: str, limit: int = 260) -> str:
    """Condense terminal output into something worth hearing.

    Paths, diffs, command lines and decision tables are for the eyes. This
    keeps the prose and the verdicts.
    """
    plain = ui.plain(text or "")
    kept: list[str] = []
    for raw in plain.splitlines():
        line = raw.strip()
        if not line or _SKIP_LINE.match(line) or _CODEY.search(line):
            continue
        had_path = bool(_PATHY.search(line))
        line = _PATHY.sub("", line)
        # Status glyphs and arrows are shorthand for the eye. Speech needs
        # words -- and both the unicode and the ASCII fallbacks appear,
        # depending on the console the output was rendered for.
        line = re.sub(r"^\s*[+x*]\s+", "", line)
        line = re.sub(r"->|→", " then ", line)
        line = re.sub(r"[·•▌◀✓✗●]", " ", line)
        line = re.sub(r"\s+", " ", line).strip(" -")
        # A line that was mostly a path ("journal C:\...") is a path line;
        # its leftover label is not worth hearing.
        if had_path and len(line.split()) <= 2:
            continue
        if len(line) < 3:
            continue
        kept.append(line)
        if sum(len(k) for k in kept) > limit:
            break
    out = ". ".join(kept)
    out = re.sub(r"\.\s*\.", ".", out)
    return out[:limit].strip()


# -- the session front end ---------------------------------------------------

LISTEN_HINT = "press Enter to talk (or just type)"

# Consecutive silent/failed listens before voice input stands down. Without
# a ceiling a dead microphone traps the session in a retry loop with no way
# out but Ctrl+C -- the opposite of hands-free.
MAX_EMPTY_LISTENS = 3


class VoiceSession:
    """Wraps the session's input and output so speech is additive: you can
    always type instead, and confirmations always come from the keyboard."""

    def __init__(self, stt, tts, recorder, editor=None, output=print,
                 speak_replies: bool = True):
        self.stt = stt
        self.tts = tts
        self.recorder = recorder
        self.editor = editor
        self.output = output
        self.speak_replies = speak_replies
        self.listening = True      # cleared if the microphone keeps failing

    # -- input ---------------------------------------------------------------
    def listen(self) -> str:
        wav = Path(tempfile.gettempdir()) / f"ledger-ear-{os.getpid()}.wav"
        self.output(ui.accent("  * recording - press Enter to stop"))

        def wait_for_enter():
            # OSError too: stdin may be closed or redirected, and a
            # recorder that raises there would look like a broken mic.
            try:
                input()
            except (EOFError, KeyboardInterrupt, OSError):
                pass

        try:
            self.recorder.record(wav, wait_for_enter)
            self.output(ui.dim("  transcribing..."))
            text = self.stt.transcribe(wav)
        except Exception as exc:
            self.output(ui.bad(f"  voice input failed: {exc}"))
            return ""
        finally:
            wav.unlink(missing_ok=True)
        if text:
            self.output(ui.accent("> ") + text)
        else:
            self.output(ui.dim("  heard nothing"))
        return text

    def read(self, prompt: str = "") -> str:
        # A prompt means the session is ASKING something -- a gate or a
        # confirmation. Those are keyboard-only, on purpose.
        if prompt and prompt.strip() and prompt.strip() not in (">", "❯"):
            self.output(ui.warn(prompt.strip()) + ui.dim("  [keyboard]"))
            try:
                return input("> ")
            except (EOFError, KeyboardInterrupt):
                return "n"
        empties = 0
        while True:
            typed = (self.editor.read(prompt) if self.editor
                     else input("> " + LISTEN_HINT + ": "))
            if typed.strip() or not self.listening:
                return typed
            spoken = self.listen()
            if spoken.strip():
                return spoken
            empties += 1
            if empties >= MAX_EMPTY_LISTENS:
                self.listening = False
                self.output(ui.warn(
                    f"  voice input is not producing anything {ui.DASH} switching to "
                    "typing. Check `ledger doctor`, then restart to retry."))
                return ""

    # -- output --------------------------------------------------------------
    def write(self, text: str) -> None:
        self.output(text)
        if not self.speak_replies:
            return
        summary = spoken_summary(text)
        if summary:
            try:
                self.tts.speak(summary)
            except KeyboardInterrupt:
                pass


class VoiceControls:
    """Session-scoped, independent local input and final-response speech.

    Constructing this controller does not open a device, load a model or contact
    a speech service. Only the user-enabled direction creates its dependencies.
    All prompts requesting a decision remain on the typed input path.
    """
    def __init__(self, *, input_factory=None, tts_factory=None):
        self._input_factory = input_factory or (lambda: VoiceSession(
            WhisperCppSTT(), NullTTS(), Recorder(), speak_replies=False))
        self._tts_factory = tts_factory or (lambda: resolve_tts('auto'))
        self._input_session = None
        self._tts = None
        self._input = input
        self._output = print
        self._redact = lambda text: text
        self.input_enabled = False
        self.responses_enabled = False

    def bind(self, input_fn, output_fn, *, redact=None):
        self._input, self._output = input_fn, output_fn
        if redact is not None:
            self._redact = redact
        if self._input_session is not None:
            self._bind_input_session()

    def _safe_output(self, text):
        self._output(self._redact(str(text)))

    def _bind_input_session(self):
        # Keep one typed input path, including the existing line editor/history
        # protection. The voice session may consult it but never recurse into us.
        self._input_session.editor = SimpleNamespace(read=self._input)
        self._input_session.output = self._safe_output
        self._input_session.speak_replies = False

    def attach(self, session, *, input_enabled=True, responses_enabled=True):
        """Adapt the existing --voice startup without speaking output twice."""
        self._input_session = session
        self._tts = session.tts
        self.input_enabled = bool(input_enabled)
        self.responses_enabled = bool(responses_enabled)
        self._bind_input_session()

    def _enable_input(self):
        if self._input_session is None:
            self._input_session = self._input_factory()
        self._bind_input_session()
        self._input_session.listening = True
        self.input_enabled = True

    def _enable_responses(self):
        if self._tts is None:
            self._tts = self._tts_factory()
        if getattr(self._tts, 'id', None) == 'off':
            raise RuntimeError('no local text-to-speech engine is available')
        self.responses_enabled = True

    def status(self):
        ear = getattr(getattr(self._input_session, 'stt', None), 'id', '')
        mouth = getattr(self._tts, 'id', '')
        return ('Voice input: ' + ('on' if self.input_enabled else 'off')
                + (f' ({ear})' if self.input_enabled and ear else '')
                + '; voice responses: ' + ('on' if self.responses_enabled else 'off')
                + (f' ({mouth})' if self.responses_enabled and mouth else '') + '.')

    def command(self, line):
        parts = str(line).split()
        if not parts or parts[0].lower() not in {'/voice-input', '/voice-response'}:
            return None
        name = parts[0].lower()
        if len(parts) > 2 or len(parts) == 2 and parts[1].lower() not in {'on', 'off', 'status'}:
            return f'usage: {name} [on|off|status]'
        mode = parts[1].lower() if len(parts) == 2 else None
        if mode == 'status':
            return self.status()
        is_input = name == '/voice-input'
        enabled = self.input_enabled if is_input else self.responses_enabled
        requested = not enabled if mode is None else mode == 'on'
        if requested:
            try:
                self._enable_input() if is_input else self._enable_responses()
            except Exception as exc:
                if is_input:
                    self.input_enabled = False
                else:
                    self.responses_enabled = False
                direction = 'input' if is_input else 'responses'
                return f'Voice {direction} unavailable: {self._redact(str(exc))}. Typing remains available.'
        elif is_input:
            self.input_enabled = False
            if self._input_session is not None:
                self._input_session.listening = False
        else:
            self.responses_enabled = False
        return self.status()

    def read(self, prompt='> '):
        # Gates and other questions cannot be answered by a possibly mistaken
        # transcript. Hidden credentials never enter this input/output adapter.
        if prompt and prompt.strip() and prompt.strip() not in ('>', '\u276f'):
            return self._input(prompt)
        if self.input_enabled:
            try:
                value = self._input_session.read(prompt)
                if not getattr(self._input_session, 'listening', True):
                    self.input_enabled = False
                return value
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception:
                self.input_enabled = False
                self._safe_output('Voice input failed; continuing with typing.')
        return self._input(prompt)

    def on_completion(self, kind, status, text):
        """Speak task-end facts; this never grades or changes task state."""
        if not self.responses_enabled:
            return
        summary = spoken_summary(self._redact(str(text)))
        prefixes = {
            ('browser', 'returned'): 'Browser run returned. Ledger reports: ',
            ('browser', 'error'): 'Browser run failed: ',
            ('browser', 'cancelled'): 'Browser run was cancelled. ',
            ('change', 'passed'): 'Change task passed its checks. ',
            ('change', 'failed'): 'Change task failed its checks. ',
            ('change', 'error'): 'Change task stopped with an error. ',
            ('change', 'cancelled'): 'Change task was cancelled. ',
            ('chat', 'error'): 'The answer failed: ',
            ('chat', 'cancelled'): 'The answer was cancelled. ',
        }
        prefix = prefixes.get((kind, status), '')
        if not prefix and not summary:
            return
        try:
            if self._tts.speak((prefix + summary)[:340]) is False:
                raise RuntimeError('speech output unavailable')
        except KeyboardInterrupt:
            return
        except Exception:
            self.responses_enabled = False
            self._safe_output('Voice response failed; continuing with text.')

    def close(self):
        self.input_enabled = self.responses_enabled = False
        for component in (self._input_session, self._tts):
            close = getattr(component, 'close', None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass


def diagnostics() -> list[tuple[str, str, bool]]:
    """(label, detail, ok) rows for `ledger doctor`."""
    rows = []
    ff = find_ffmpeg()
    rows.append(("voice: recorder",
                 ff or "ffmpeg NOT FOUND (needed to record)", bool(ff)))
    exe, model = find_whisper()
    rows.append(("voice: speech-to-text",
                 f"whisper.cpp + {Path(model).name}" if exe and model
                 else "not installed (see: ledger voice --setup)",
                 bool(exe and model)))
    pexe, pmodel = find_piper()
    # voiceforge first, because that is the auto order. Reported by asking the
    # daemon rather than by looking for a binary: it is a service, and a
    # service that is installed but not running is not a voice.
    try:
        detail, ok = VoiceForgeTTS().detail, True
    except Exception:
        if pexe and pmodel:
            detail, ok = f"piper {Path(pmodel).stem}", True
        elif sys.platform == "win32":
            detail, ok = "piper voice missing; falling back to Windows SAPI", True
        else:
            detail, ok = "no text-to-speech found", False
    rows.append(("voice: text-to-speech", detail, ok))
    if sys.platform == "win32":
        devices = list_input_devices()
        rows.append(("voice: microphone",
                     devices[0] if devices else "no input device found",
                     bool(devices)))
    return rows
