# voice-conversations — Two-Way Voice for Remote Chats

**voice-conversations** gives DeepSeek Harness agents a voice that travels. Users can hear the agent and the agent can hear them, even when the user is not sitting at this machine — via WhatsApp, Telegram, or mobile.

## The Problem

AI agents are trapped at the desk. Remote users on WhatsApp, Telegram, or mobile cannot have a natural two-way conversation with an agent. Sending text back and forth is slow, and there's no way to send a voice note and receive a spoken response.

## The Solution

`voice-conversations` wraps two capabilities:

| Capability | What it does |
|------------|-------------|
| **`speak.py`** | Text-to-speech synthesis via Edge TTS (online, best quality) with local Supertonic fallback. Outputs ogg/opus voice notes — playable as WhatsApp/Telegram voice bubbles. |
| **`transcribe.py`** | Speech-to-text via Whisper. Turns incoming voice notes or audio files into text the agent can read. |

### Flow

```
user sends voice note (WhatsApp/Telegram)
        ↓
transcribe.py → Whisper → text
        ↓
agent reasons over the text
        ↓
speak.py → Edge TTS / Supertonic → ogg/opus voice note
        ↓
agent sends voice note back to user
```

## Getting Started

### Install

```bash
# Set these once
$SKILL_DIR = "<path-to-this-folder>"
$s  = "$SKILL_DIR\scripts"
$py = "$SKILL_DIR\.venv\Scripts\python.exe"

# Speak
& $py "$s\speak.py" "Hello, this is your agent speaking." --voice M1

# Transcribe
& $py "$s\transcribe.py" "incoming.ogg"
```

Voice notes are produced as **ogg/opus** by default — playable as voice bubbles in WhatsApp and Telegram.

## License

MIT License — Copyright (c) 2026 Bonga Ngubo. See `LICENSE` for details.
