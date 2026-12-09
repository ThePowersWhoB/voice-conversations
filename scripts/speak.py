#!/usr/bin/env python3
"""Turn text into an audio file.

Use this instead of the `voice` MCP tool when the user is remote.
The `voice` MCP plays sound on this machine's speakers. This script writes a file
that you can attach to a WhatsApp or Telegram message, so a remote user can hear it.

Output format defaults to ogg/opus, which WhatsApp and Telegram show as a
playable voice note. Use --format wav or mp3 when you need those instead.

Examples:
    python speak.py "Hello from the studio"
    python speak.py "Here is your update" --format wav
    python speak.py --file reply.md --voice andrew --play
    python speak.py --list-voices
    python speak.py "Offline test" --engine local

Remote conversation in one call. The user sent you a voice note; answer it:

    python speak.py "Sure, the report is ready." --reply-to their-note.ogg

That transcribes their audio, speaks your reply, and returns both in one JSON
result, so a fully spoken exchange takes a single command instead of two.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import voicelib as vl  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Synthesize text to an audio file (mp3, ogg/opus, or wav).",
    )
    parser.add_argument("text", nargs="?", help="Text to speak.")
    parser.add_argument("-f", "--file", help="Read the text from a file instead.")
    parser.add_argument("-o", "--out", help="Output path. Default: .voice-out/voice-<time>.<ext>")
    parser.add_argument(
        "--format", "-F", default="ogg", choices=["ogg", "wav", "mp3"],
        help="ogg = default, a voice note that plays inline in WhatsApp/Telegram. "
             "wav = universal, no codec needed. mp3 = small file.",
    )
    parser.add_argument(
        "--voice", "-v", default=None,
        help="Voice name. Friendly: eric, andrew, brian, emma. Default: eric.",
    )
    parser.add_argument(
        "--engine", "-e", default="edge", choices=["edge", "local", "auto"],
        help="edge = online, many voices. local = offline Supertonic. auto = edge, then local.",
    )
    parser.add_argument("--rate", help="Speed, for example +10%% or -15%%.")
    parser.add_argument("--volume", help="Volume, for example +20%%.")
    parser.add_argument("--pitch", help="Pitch, for example +5Hz.")
    parser.add_argument("--play", action="store_true", help="Also play the file on this machine.")
    parser.add_argument("--list-voices", action="store_true", help="List Edge voices and exit.")
    parser.add_argument(
        "--reply-to", metavar="AUDIO",
        help="Transcribe the audio the user sent, then speak this text as the reply. "
             "Returns both the transcript and the reply file in one result.",
    )
    parser.add_argument(
        "--stt-model", default="small",
        help="Whisper model used by --reply-to. Default: small.",
    )
    return parser


def read_text(args) -> str:
    if args.file:
        return Path(args.file).read_text(encoding="utf-8").strip()
    return (args.text or "").strip()


def main() -> int:
    vl.force_utf8_stdout()
    args = build_parser().parse_args()

    if args.list_voices:
        voices = vl.list_edge_voices()
        vl.emit({
            "ok": True,
            "count": len(voices),
            "voices": [
                {"name": v["ShortName"], "gender": v.get("Gender"), "locale": v.get("Locale")}
                for v in voices
                if str(v.get("Locale", "")).startswith("en-")
            ],
        })
        return 0

    text = read_text(args)
    if not text:
        hint = ("no reply text given; pass the text to speak, or --file"
                if args.reply_to else
                "no text given; pass text or --file")
        vl.emit({"ok": False, "error": hint})
        return 2

    out_dir = vl.default_out_dir()
    fmt = args.format.lower()
    stem = "reply" if args.reply_to else "voice"
    out_path = (Path(args.out) if args.out
                else out_dir / f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}.{fmt}")

    # With --reply-to, understand the incoming audio BEFORE spending time on
    # synthesis. If their note cannot be read, there is nothing to reply to, so
    # fail now rather than writing audio for a message we never received.
    heard = None
    if args.reply_to:
        incoming = Path(args.reply_to)
        if not incoming.exists():
            vl.emit({"ok": False, "error": f"incoming audio not found: {incoming}"})
            return 2
        try:
            vl.log(f"transcribing incoming audio: {incoming.name}")
            samples_in = vl.decode_file(incoming, vl.RATE_WHISPER)
            heard = vl.transcribe_samples(samples_in, model_name=args.stt_model)
            # Match the shape transcribe.py emits, so callers see one contract.
            heard["duration_s"] = round(len(samples_in) / float(vl.RATE_WHISPER), 2)
            heard["chars"] = len(heard.get("text") or "")
            heard["model"] = args.stt_model
            vl.log(f"heard: {(heard.get('text') or '').strip()[:100]}")
        except Exception as exc:
            vl.emit({
                "ok": False,
                "error": f"could not transcribe incoming audio: {type(exc).__name__}: {exc}",
                "incoming": str(incoming),
            })
            return 1

    engines = [args.engine] if args.engine != "auto" else ["edge", "local"]
    errors = []

    for engine in engines:
        try:
            if engine == "edge":
                voice = args.voice or vl.DEFAULT_EDGE_VOICE
                vl.log(f"edge: synthesizing with {vl.resolve_voice(voice)}")
                data = vl.synth_edge(text, voice, args.rate, args.volume, args.pitch)

                if fmt == "mp3":
                    # Keep Edge's own mp3. No quality loss, no work.
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_bytes(data)
                    # Decode only to measure duration.
                    samples = vl.decode_bytes(data, vl.RATE_WHISPER)
                    src_rate = vl.RATE_WHISPER
                else:
                    target_rate = vl.FORMAT_RATES[fmt]
                    samples = vl.decode_bytes(data, target_rate)
                    vl.write_format(samples, target_rate, out_path, fmt)
                    src_rate = target_rate

                resolved = vl.resolve_voice(voice)

            else:  # local
                voice = args.voice or vl.DEFAULT_LOCAL_VOICE
                # Only Supertonic voice names are valid offline. Fall back to M1.
                if not voice.upper().startswith("M") and voice.lower() not in {"m1", "f1"}:
                    vl.log(f"local engine: ignoring voice '{voice}' and using M1")
                    voice = vl.DEFAULT_LOCAL_VOICE
                vl.log(f"local: synthesizing with Supertonic {voice}")
                samples, src_rate = vl.synth_local(text, voice)
                vl.write_format(samples, src_rate, out_path, fmt)
                resolved = voice

            if not out_path.exists() or out_path.stat().st_size == 0:
                raise RuntimeError("no audio written")

            duration = len(samples) / float(src_rate) if src_rate else 0.0
            result = {
                "ok": True,
                "file": str(out_path),
                "format": fmt,
                "engine": engine,
                "voice": resolved,
                "bytes": out_path.stat().st_size,
                "duration_s": round(duration, 2),
                "chars": len(text),
            }
            if heard is not None:
                # Both halves of the exchange, so the caller has the full turn.
                result["heard"] = heard
                result["incoming"] = str(Path(args.reply_to))

            if args.play:
                try:
                    import sounddevice as sd

                    playback, rate = vl.decode_file(out_path, vl.RATE_OPUS)
                    sd.play(playback, rate, blocking=True)
                    result["played"] = True
                except Exception as exc:  # playback is optional
                    result["played"] = False
                    result["play_error"] = str(exc)

            vl.log(f"wrote {out_path} ({result['bytes']} bytes, {result['duration_s']}s)")
            vl.emit(result)
            return 0

        except Exception as exc:
            errors.append(f"{engine}: {type(exc).__name__}: {exc}")
            vl.log(f"{engine} failed: {exc}")

    vl.emit({"ok": False, "error": "all engines failed", "attempts": errors})
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
