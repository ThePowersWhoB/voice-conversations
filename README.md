# voice-conversations

Two-way voice for remote chats. Turn your text into an audio voice note the user can play on WhatsApp, Telegram, or a phone, and turn their voice notes or audio files back into text. Handles ogg/opus, wav, and mp3 with no ffmpeg. Works offline as a fallback.

## What it does

`voice-conversations` is a DeepSeek Harness skill that gives agents a voice for remote users. It wraps two capabilities:

- **`speak.py`** — text-to-speech synthesis via Edge TTS (online, best quality) with local Supertonic fallback when the network is unavailable. Outputs ogg/opus voice notes (playable as WhatsApp/Telegram voice bubbles).
- **`transcribe.py`** — audio transcription via Whisper. Turns incoming voice notes or audio files into text so the agent can read and answer.

## How it works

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

## Project layout

```
voice-conversations/
├── SKILL.md              # Skill definition and usage instructions
├── speak.py              # TTS voice-note synthesis (Edge + Supertonic fallback)
├── transcribe.py         # Speech-to-text transcription (Whisper)
├── listen.py             # Audio capture helper
├── voicelib.py           # Shared voice I/O library
├── verify.py             # Verification probe
├── bootstrap.py          # Environment bootstrap
├── fallback_probe.py     # Offline TTS probe
├── m4a_probe.py          # M4A format probe
├── pyvenv.cfg            # Python virtualenv config
├── .venv/                # Python virtual environment (gitignored)
├── scripts/              # Helper scripts
└── *.ogg, *.wav, *.mp3   # Probe / test audio artifacts (gitignored)
```

## Usage

Set these shell variables once, then run:

**PowerShell (Windows):**

```powershell
$SKILL_DIR = "<path-to-this-folder>"
$s  = "$SKILL_DIR\scripts"
$py = "$SKILL_DIR\.venv\Scripts\python.exe"

& $py "$s\speak.py" "Hello, this is your agent speaking." --voice M1
& $py "$s\transcribe.py" "incoming.ogg"
```

**Bash (Linux / macOS):**

```bash
SKILL_DIR="<path-to-this-folder>"
s="$SKILL_DIR/scripts"
py="$SKILL_DIR/.venv/bin/python"

python "$s/speak.py" "Hello, this is your agent speaking." --voice M1
python "$s/transcribe.py" "incoming.ogg"
```

## Output format

Voice notes are produced as **ogg/opus** by default — this renders as a playable voice bubble in WhatsApp and Telegram. `.wav` and `.mp3` arrive as downloadable files instead.

## License

MIT License — Copyright (c) 2026 Bonga Ngubo. See `LICENSE` for details.
