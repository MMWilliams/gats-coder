# Independent voice input and responses

Plan before implementation,2026-11-03. User requests `/voice-input` and
`/voice-response`, local tiny speech transcription, local speech output, and
spoken updates as tasks finish only while responses are enabled. Existing
`--voice` enables both through an eager VoiceSession. Bare Ledger currently
cannot enable either direction, and response-only use incorrectly depends on
the microphone/STT stack.

Design: a reusable lazy VoiceControls session wraps normal typed input and final
response output; each toggle initializes only its own dependencies. Commands
accept on/off/status and bare command toggling, and are handled before model
routing. Typed input always works. Consent/credential prompts remain keyboard
only. Only completed assistant/browser/change outcomes enter speech; tool logs,
status commands, code, paths and private credential intake do not. Browser
returns are labelled reports, not independent verified success.

The installed whisper.cpp executable and base.en model remain intact. Prefer
tiny.en/tiny when locally installed, honour explicit model configuration, and
make the setup default tiny.en. Official primary file metadata:
https://huggingface.co/ggerganov/whisper.cpp/raw/main/ggml-tiny.en.bin
77,704,715bytes, SHA256
`921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f`.
The user explicitly requested tiny STT; only the data weights are downloaded,
not a new executable. No cloud STT/TTS or microphone/speaker use in automated tests.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Independent lazy controls | User slash commands | tests/test_chat_voice_controls.py | Bare chat toggles input/output independently; response-only never builds STT/recorder; commands never route to a model | Passed; actual cli.main([]) path and independent controller tests |
| Honest local speech | User privacy/local-model request | Voice tests and local loopback HTTP redirect/proxy test | No hosted fallback; unavailable dependency leaves typing usable; failures cannot claim speech enabled | Passed; remote origins rejected before IO, proxy bypass and redirect refusal checked with actual local HTTP |
| No accidental approval or secrets aloud | Established VoiceSession/credential contracts | Voice and browser/chat tests | Confirmation prompts never record; hidden credential prompts do not pass through TTS; redacted browser outcomes only | Passed; existing credential isolation checks preserved, final/error speech redacted |
| Task completion notifications | User request | Scripted chat/browser/change completion tests | Enabled response mode speaks exactly final updates; disabled mode silent; errors/cancellations accurately described and never labelled verified completion | Passed; runner failure, declined execution, browser failure/cancellation, progress omission checked |
| Tiny model selection | User explicitly tiny STT | Model-discovery/setup tests + SHA verified download | Explicit env/config wins; installed tiny preferred; base retained fallback; installed bytes match official hash/size | Passed; installed77,704,715bytes match published SHA256; base retained |
| Real STT/TTS integration | End-to-end local capability | local-speech-probe.py command below | Recognizable expected phrase, valid nonempty local audio; no live mic/speaker/cloud | Passed twice; actual local Piper -> WAV -> tiny.en, exact words ignoring punctuation |
| Existing chat/CLI behavior | Current session routing/journal/privacy | Existing chat/voice/CLI/TUI/memory regression suites | Typed chat, --voice, keyboard gates, browser isolation and cleanup remain correct | Final149passed55.14s, warnings treated as errors, zero skips/failures |

The user clarified terminal chat only. Audio devices belong to the terminal
host; iPhone microphone and browser audio-session behavior are outside this
implementation. Real microphone capture, speaker playback, varied voices/noise,
and multilingual transcription have not been verified. The installed default
is English-only tiny.en. No live Ledger model/browser trial is needed to test
these deterministic routing and speech boundaries; the broader browser-agent
acceptance remains separate.

Pre-change regression: the original15new control cases failed because normal
chat had no independent control API, setup selected base.en, and nonlocal TTS
origins were accepted. The GGML setup check also expected the wrong byte order:
actual upstream model files begin `lmgg` (little-endian0x67676d6c). The setup
fixture was corrected to this real format. Its HOME/MODELS constants are patched
explicitly so an earlier import cannot make a truncated-download test inspect
the user's installed model. No assertion or grader was relaxed.

From `C:\Users\reese\gats-coder`, final regression command:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_chat_voice_controls.py tests/test_voice.py tests/test_voiceforge.py tests/test_chat.py tests/test_chat_browser_dispatch.py tests/test_setup.py tests/test_cli.py tests/test_unified_backends_tui.py tests/test_chat_memory.py --tb=short -W error --junitxml='C:\Users\reese\outputs\ledger-voice-controls-20261103-01\pytest-voice-controls.xml'
```

Final result: **149passed in55.14s**, exit0; no skips or failures. Focused
final24control cases also passed in0.95s, including the added actual HTTP
redirect/proxy boundary. All applicable automated controls/local-speech checks
are verified within the terminal scope; physical audio hardware remains
unexercised as stated above.

Real speech reproduction uses existing local executables and weights. Choose an
unused output folder; no audio device is opened and no network speech request
is made:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' 'C:\Users\reese\outputs\ledger-voice-controls-20261103-01\local-speech-probe.py' --output 'C:\Users\reese\outputs\ledger-voice-controls-20261103-01\repeat-02'
```

Executed repeat-01exit0: `Hello. The test task is complete. Check the calendar.`
became `Hello, the test task is complete. Check the calendar.` Piper synthesis
took2.85s, tiny.en transcription0.54s, audio duration3.34s. These are observed
single-sample times, not latency or accuracy guarantees. The first run also
passed (8.12s/0.99s). WAVs, JSON reports, install hash proof and reproducer live
under `C:\Users\reese\outputs\ledger-voice-controls-20261103-01`.
