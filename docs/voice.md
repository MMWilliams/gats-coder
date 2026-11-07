# Local voice in terminal chat

Start `ledger` and control input and speech independently in the chat:

```text
/voice-response on
/voice-input on
/voice-response status
/voice-input off
/voice-response off
```

Either command without an argument toggles that direction. `status` reports
both directions without loading speech tools. Both start off in ordinary
`ledger` sessions; `ledger voice` and `ledger chat --voice` retain their existing
voice startup. Settings last for the current session.

With input on, press Enter on an empty prompt to start recording, then press
Enter to stop. You can always type a request or a slash command. Confirmations
and private credential prompts use the keyboard. Three empty/failed recordings
return to typing; `/voice-input on` retries after fixing the microphone.

With responses on, Ledger speaks a short final answer or task-end update.
Internal tools, progress messages, slash-command output, code and file paths
are omitted. Browser results are announced as Ledger's report; speech does not
independently verify that the browser completed a task. Change tasks use their
runner's actual check result. Errors and cancellations have distinct updates.

Transcription uses local whisper.cpp. Discovery prefers installed `tiny.en`
or `tiny` weights, then base models; configuration remains authoritative:

```json
{
  "voice": {
    "whisper_model": "C:/Users/you/.ledger/whisper/models/ggml-tiny.en.bin",
    "tts": "piper",
    "device": "Headset Microphone",
    "speak": true
  }
}
```

`whisper_model` is optional. `LEDGER_WHISPER_MODEL` overrides automatic model
discovery; an explicit configured model wins over discovery and the environment.
The setup default is the English-only `ggml-tiny.en.bin`, about 77.7 MB. Select
a multilingual model explicitly for other languages. Existing base weights
remain available. `ledger voice --setup` prints installation instructions;
`ledger doctor` reports installed components.

Speech output uses a loopback-only VoiceForge daemon, Piper, or Windows SAPI.
Set `tts` to `auto`, `voiceforge`, `piper`, `sapi`, or `off`. Enabling output alone
does not require Whisper, FFmpeg recording, or microphone access. A missing
dependency or failed speaker leaves typing available. No hosted speech fallback
is used; known credentials are redacted before speech. The transcribed request
still follows the normal browser/chat/coding routing and chosen model backend.

Audio devices belong to the computer running the terminal process. These
controls do not establish an iPhone microphone connection through SSH or a web
browser.

Local integration evidence and regression commands are recorded in
[voice-controls-verification.md](voice-controls-verification.md).
