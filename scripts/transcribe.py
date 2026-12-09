#!/usr/bin/env python3
"""Turn an audio file into text.

Use this on a voice note the user sent from WhatsApp, Telegram, or a phone.
It reads ogg/opus, m4a, mp3, and wav directly, so no conversion step is needed.

Examples:
    python transcribe.py incoming.ogg
    python transcribe.py voice-note.m4a --model small
    python transcribe.py clip.mp3 --out transcript.txt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import voicelib as vl  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Transcribe an audio file to text.")
    parser.add_argument("audio", help="Path to the audio file.")
    parser.add_argument(
        "--model", "-m", default="small",
        help="Whisper model size: tiny, base, small, medium. Default: small.",
    )
    parser.add_argument("--out", "-o", help="Also write the transcript to this file.")
    parser.add_argument(
        "--words", action="store_true",
        help="Include per-segment timings in the result.",
    )
    return parser


def main() -> int:
    vl.force_utf8_stdout()
    args = build_parser().parse_args()

    path = Path(args.audio)
    if not path.exists():
        vl.emit({"ok": False, "error": f"file not found: {path}"})
        return 2

    try:
        audio = vl.decode_file(path, vl.RATE_WHISPER)
        if len(audio) == 0:
            vl.emit({"ok": False, "error": "no audio decoded", "file": str(path)})
            return 1

        duration = len(audio) / float(vl.RATE_WHISPER)
        model = vl.load_whisper(args.model)
        segments, info = model.transcribe(audio, beam_size=5)

        parts = []
        detail = []
        for segment in segments:
            parts.append(segment.text)
            if args.words:
                detail.append({
                    "start": round(segment.start, 2),
                    "end": round(segment.end, 2),
                    "text": segment.text.strip(),
                })

        text = "".join(parts).strip()

        result = {
            "ok": True,
            "file": str(path),
            "text": text,
            "language": info.language,
            "duration_s": round(duration, 2),
            "chars": len(text),
            "model": args.model,
        }
        if args.words:
            result["segments"] = detail

        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
            result["out"] = args.out

        vl.log(f"transcribed {duration:.1f}s -> {len(text)} chars ({info.language})")
        vl.emit(result)
        return 0

    except Exception as exc:
        vl.emit({"ok": False, "error": f"{type(exc).__name__}: {exc}", "file": str(path)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
