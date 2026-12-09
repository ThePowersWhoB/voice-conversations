---
name: voice-conversations
description: Two-way voice for remote chats. Turn your text into an audio voice note the user can play on WhatsApp, Telegram, or a phone, and turn their voice notes or audio files back into text. Use whenever the user is remote or on mobile, sends a voice note, asks you to speak, or asks you to listen. Handles ogg/opus, wav, and mp3 with no ffmpeg. Works offline as a fallback.
---

# Voice Conversations

Give the agent a voice that travels. The user can hear you and you can hear them, even when they are not sitting at this machine.

## How to resolve paths

Every path in this document is relative to **the directory that contains this file**. Call that directory `SKILL_DIR`. You already know where it is — it is wherever your harness loaded this `SKILL.md` from.

```
<SKILL_DIR>/                   ← the directory that contains this SKILL.md
├── SKILL.md                   ← you are here
├── .venv/                     ← Python virtual environment (created by bootstrap)
│   ├── Scripts/python.exe     ← Windows
│   └── bin/python             ← Linux / macOS
└── scripts/                   ← helper scripts
    ├── speak.py
    ├── transcribe.py
    ├── listen.py
    ├── voicelib.py
    ├── verify.py
    ├── fallback_probe.py
    ├── m4a_probe.py
    └── bootstrap.py
```

Set these two shell variables once. Every command below uses them.

**PowerShell (Windows):**
```powershell
$SKILL_DIR = "<the directory you loaded this SKILL.md from>"
$s  = "$SKILL_DIR\scripts"
$py = "$SKILL_DIR\.venv\Scripts\python.exe"
```

**Bash (Linux / macOS):**
```bash
SKILL_DIR="<the directory you loaded this SKILL.md from>"
s="$SKILL_DIR/scripts"
py="$SKILL_DIR/.venv/bin/python"
```

No workspace path, no harness convention, no user home folder appears anywhere in this document. If you can locate this file, you can locate everything else.

## The routing rule

Pick the path by where the user is. This is the whole skill.

| Situation | Use | Why |
|---|---|---|
| User is **at this machine** | `voice` MCP tool — see **Voice MCP access routes** below | Audio plays out of the local speakers. Nothing to send. |
| User is **remote** (WhatsApp, Telegram, mobile, another device) | `speak.py` from this skill | Writes a file you attach to the message. Local speakers are useless to someone on a phone. |
| User **sends you a voice note or audio file** | `transcribe.py` from this skill | Reads ogg/opus, m4a, mp3, and wav straight to text. |
| User is at this machine and you want to hear them | `listen.py` from this skill, or `listen_and_confirm` via voice MCP | Records from the local microphone. |

**A remote user will tell you they are remote**, or ask you to use the local tool. When that happens, do not use the `voice` MCP. It would play sound into an empty room.

Both directions work with the same skill, so a remote conversation can be fully spoken: they send a voice note, you transcribe it, and you reply with a voice note of your own.

## Voice MCP access routes (for local / at-this-machine users)

The `voice` MCP server (from [jochiang/voice-mcp](https://github.com/jochiang/voice-mcp)) provides TTS and STT through the local speakers and microphone. There are **three** ways to reach it, in order of preference:

### Route 1: Native MCP tools (preferred)

If the `voice` MCP server is registered in your harness, you have these tools directly:

| Tool | What it does |
|---|---|
| `speak` | Speak text aloud through local speakers |
| `listen_and_confirm` | Record from microphone, transcribe, return text |
| `listen_for_yes_no` | Quick yes/no detection from microphone |
| `speak_and_listen` | Speak then listen for a full response (one round trip) |
| `speak_and_confirm` | Speak then listen for yes/no (one round trip) |

Call them as you would any MCP tool — e.g. `speak({ text: "Hello" })`.

### Route 2: mcp-cli-gateway MCP (fallback)

If the `voice` server is not mounted natively but the `mcp-cli-gateway` server is:

```json
call_tool({ "server_name": "voice", "tool_name": "speak", "arguments": { "text": "Hello" } })
```

Or inspect available tools first:
```json
server_info({ "server_name": "voice" })
```

### Route 3: mcp-cli CLI (terminal fallback)

If neither MCP gateway is available, use the `mcp-cli` command-line tool:

```bash
mcp-cli call voice speak '{"text": "Hello"}'
mcp-cli call voice listen_and_confirm '{}'
mcp-cli call voice speak_and_listen '{"text": "What do you think?"}'
```

Inspect the tools:
```bash
mcp-cli info voice              # list all tools
mcp-cli info voice speak        # get the speak tool's JSON schema
```

### When none of these work

If the `voice` MCP server is not installed at all, fall back to **this skill's scripts**:
- `speak.py` with `--play` plays audio locally (uses the offline Supertonic engine)
- `listen.py` records from the microphone and transcribes

## Setup

The skill has its own virtual environment inside its own directory. Nothing else on the machine is touched.

If the `.venv` directory does not exist yet, run the bootstrap script once. The bootstrap uses only standard-library imports, so **any system Python works**:

```powershell
python "$s\bootstrap.py"
```

Or build the venv manually with `uv`:

```powershell
uv venv "$SKILL_DIR\.venv" --python 3.13
uv pip install --python "$py" edge-tts faster-whisper av numpy sounddevice supertonic
```

After setup, verify the venv is healthy (this one uses the venv python):

```powershell
& $py "$s\bootstrap.py" --check
```

## Speaking: text to a voice note

Default output is **ogg/opus**, which WhatsApp and Telegram show as a voice note the user can tap and play inline. That is the right choice for remote users.

```powershell
# The normal case: a voice note for WhatsApp or Telegram.
& $py "$s\speak.py" "Here is the update you asked for."

# A wav instead. Universal, plays through Windows Media.SoundPlayer, no codec needed.
& $py "$s\speak.py" "Local playback test." --format wav --play

# A smaller file.
& $py "$s\speak.py" "Short note." --format mp3

# Read the text from a file, and use a different voice.
& $py "$s\speak.py" --file reply.md --voice andrew

# Pick a voice.
& $py "$s\speak.py" "Hello there." --voice emma
& $py "$s\speak.py" --list-voices          # 322 voices across 142 locales (47 English)
```

Every run prints one JSON line. Read `engine` to know what actually produced the
audio, and `file` for the path to attach.

```json
{"ok": true, "file": "...\\voice-20261016-120000.ogg", "format": "ogg",
 "engine": "edge", "voice": "en-US-EricNeural", "bytes": 21448,
 "duration_s": 3.26, "chars": 46}
```

### Voices

Friendly names map to Edge voices. All 12 resolve to `en-US` voices. Default is `eric`.

| Name | Character |
|---|---|
| `eric` | Male, news. Rational. **Default.** |
| `andrew` | Warm, confident |
| `brian` | Approachable, casual |
| `christopher` | Reliable, authority |
| `guy` | Passion |
| `roger` | Lively |
| `steffan` | Rational |
| `ava`, `emma`, `jenny`, `aria`, `michelle` | Female voices |

Any full Edge voice id also works: `--voice en-GB-SoniaNeural`.

### Speed, volume, pitch

```powershell
& $py "$s\speak.py" "Slower please." --rate=-15%
& $py "$s\speak.py" "Louder." --volume=+20%
& $py "$s\speak.py" "Higher." --pitch=+5Hz
```

## Listening: audio to text

Use this on any voice note or audio file the user sends. The format is detected from the file itself, so there is nothing to convert first.

```powershell
& $py "$s\transcribe.py" incoming.ogg
& $py "$s\transcribe.py" voice-note.m4a --out transcript.txt
& $py "$s\transcribe.py" clip.mp3 --model base --words
```

```json
{"ok": true, "file": "...\\incoming.ogg", "text": "the quarterly report is ready",
 "language": "en", "duration_s": 4.2, "chars": 29, "model": "small"}
```

Model sizes: `tiny` and `base` are fast, `small` (default) is the accuracy sweet spot, `medium` is slower and better. `--model small` is already cached here.

## Replying in one call: `--reply-to`

A remote exchange needs two steps: read their voice note, then answer it. Add `--reply-to` and `speak.py` does both, so the whole turn is one command.

```powershell
# They sent "can you send me the numbers for this week?" — answer it.
& $py "$s\speak.py" "Sure, the report is ready for your review." --reply-to incoming.ogg
```

The result carries both halves:

```json
{"ok": true, "file": "...\\reply-20261016-183000.ogg", "format": "ogg",
 "engine": "edge", "voice": "en-US-EricNeural", "bytes": 21873, "duration_s": 2.6,
 "heard": {"text": "Hello, can you send me the numbers for this week?",
           "language": "en", "duration_s": 2.9, "chars": 45},
 "incoming": "...\\incoming.ogg"}
```

Read `heard.text` to know what they said. Attach `file` as your voice-note reply.

**Order matters.** The transcription runs first. If their audio cannot be read — missing file, or not audio at all — nothing is spoken and the call returns `ok: false`. That is deliberate: it is better to fail than to send a voice note answering a message you never actually heard.

`--stt-model` picks the Whisper model for this step (default `small`). All other speaking flags (`--voice`, `--format`, `--engine`, `--rate`, `--play`) still apply
to the reply.

## Listening: the local microphone

Only for a user in the room. A remote user cannot be heard this way — they must send you a file for `transcribe.py`.

```powershell
& $py "$s\listen.py"                       # record until a pause, then transcribe
& $py "$s\listen.py" --timeout 20 --silence 2.0
& $py "$s\listen.py" --list-devices        # many inputs exist; pick one with --device
& $py "$s\listen.py" --save recording.wav
```

The recording stops after `--silence` seconds of quiet once speech is heard, or at `--timeout`. A result with `speech_detected: false` means the microphone heard nothing.

## Two engines

`speak.py` can synthesize two ways. It tries Edge first and falls back on its own.

| Engine | Needs internet | Voices | Use |
|---|---|---|---|
| `edge` | Yes | 322 across 142 locales (47 English) | Best quality. Default. |
| `local` | **No** | 10 (M1–M5, F1–F5) | Works offline. Falls back automatically. |

```powershell
& $py "$s\speak.py" "Offline." --engine local    # force the offline path
& $py "$s\speak.py" "Either way." --engine auto  # default: edge, then local
```

The local engine uses the Supertonic model cached at `~/.cache/supertonic`. It does not download anything on its own unless no cache exists.

## Failure modes

- **Edge is unreachable.** `--engine auto` falls back to the local engine and
  reports `"engine": "local"`. Never assume the voice you asked for was the one used.
- **The output file.** Always read `file` from the JSON. Do not guess the path.
- **No audio came out.** `ok: false` with an `error` field. Report the failure; do
  not tell the user you spoke when you did not.
- **The user's audio is unclear.** Report the transcript as-is, including empty or
  partial text. Never invent what you think they said.
- **A wav sent to WhatsApp** arrives as a file to download, not a playable voice
  note. Use the default ogg for remote users.

## Verify the skill works

Run this after any change to the scripts. It proves both directions and the error paths, and exits non-zero if anything broke.

```powershell
& $py "$s\verify.py"
```

Expected: `19 passed, 0 failed` and exit code 0. It checks that ogg is the default, that all three formats round-trip through speech-to-text with a real word match, that the offline engine synthesizes, and that bad input fails cleanly rather than reporting success.

`scripts/fallback_probe.py` separately proves the Edge-to-local fallback by simulating a network outage.
