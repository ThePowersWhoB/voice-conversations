#!/usr/bin/env python3
"""Record from the microphone and turn the speech into text.

Use this only when the user is in the room. When the user is remote, they will
send you an audio file or voice note instead. Use transcribe.py for that.

Examples:
    python listen.py
    python listen.py --timeout 20 --silence 2.0
    python listen.py --device 1 --model base
"""

from __future__ import annotations

import argparse
import queue
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import voicelib as vl  # noqa: E402

SAMPLE_RATE = 16000
BLOCK_MS = 30
SILENCE_RMS = 0.01


def list_devices() -> list[dict]:
    import sounddevice as sd

    found = []
    for index, dev in enumerate(sd.query_devices()):
        if dev.get("max_input_channels", 0) > 0:
            found.append({"index": index, "name": dev["name"]})
    return found


def record(timeout_s: float, silence_s: float, device: int | None, threshold: float):
    """Record until silence or timeout. Returns mono float32 at 16 kHz."""
    import numpy as np
    import sounddevice as sd

    chunks: list = []
    audio_queue: queue.Queue = queue.Queue()
    stop = threading.Event()

    def callback(indata, frames, time_info, status):
        audio_queue.put(indata.copy())

    block = int(SAMPLE_RATE * BLOCK_MS / 1000)
    need_silence = int(silence_s * SAMPLE_RATE)
    max_samples = int(timeout_s * SAMPLE_RATE)
    silent = 0
    total = 0
    heard_speech = False

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                        blocksize=block, device=device, callback=callback):
        vl.log("recording... speak now")
        while not stop.is_set():
            try:
                chunk = audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            chunks.append(chunk)
            total += len(chunk)
            rms = float(np.sqrt(np.mean(chunk ** 2)))

            if rms >= threshold:
                silent = 0
                heard_speech = True
            else:
                silent += len(chunk)

            # Stop after a pause, but only once speech has been heard.
            if heard_speech and silent >= need_silence:
                vl.log("silence detected, stopping")
                break
            if total >= max_samples:
                vl.log("timeout reached, stopping")
                break

    if not chunks:
        return np.zeros(0, dtype=np.float32), False

    audio = np.concatenate(chunks).reshape(-1).astype(np.float32)
    return audio, heard_speech


def main() -> int:
    vl.force_utf8_stdout()
    parser = argparse.ArgumentParser(description="Record speech and transcribe it.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Max seconds to record.")
    parser.add_argument("--silence", type=float, default=2.5, help="Seconds of silence to stop.")
    parser.add_argument("--device", type=int, help="Input device index.")
    parser.add_argument("--threshold", type=float, default=SILENCE_RMS, help="Silence RMS level.")
    parser.add_argument("--model", "-m", default="small", help="Whisper model size.")
    parser.add_argument("--list-devices", action="store_true", help="List input devices and exit.")
    parser.add_argument("--save", help="Also save the recording to this wav file.")
    args = parser.parse_args()

    if args.list_devices:
        devices = list_devices()
        vl.emit({"ok": True, "count": len(devices), "devices": devices})
        return 0

    try:
        started = time.time()
        audio, heard = record(args.timeout, args.silence, args.device, args.threshold)

        if len(audio) == 0:
            vl.emit({"ok": False, "error": "no audio recorded"})
            return 1

        if args.save:
            vl.write_wav(audio, SAMPLE_RATE, Path(args.save))

        result = vl.transcribe_samples(audio, args.model)
        elapsed = round(time.time() - started, 2)

        vl.emit({
            "ok": True,
            "text": result["text"],
            "language": result["language"],
            "duration_s": round(len(audio) / float(SAMPLE_RATE), 2),
            "speech_detected": heard,
            "elapsed_s": elapsed,
            "saved": args.save,
        })
        return 0

    except Exception as exc:
        vl.emit({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
