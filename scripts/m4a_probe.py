"""End-to-end proof of the m4a path that SKILL.md documents.

SKILL.md tells the agent that transcribe.py reads ogg/opus, m4a, mp3, and wav.
The gate covers ogg/wav/mp3 only, so this closes the m4a gap: it writes a real
m4a (voice notes from some phone apps arrive as m4a) and transcribes it back.

Run: python m4a_probe.py
Exit 0 means the m4a read path works.
"""

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import numpy as np  # noqa: E402
import av  # noqa: E402

import voicelib as vl  # noqa: E402

PHRASE = "Here is the quarterly report you asked me to read."
out = SCRIPTS.parent / ".verify-out"
out.mkdir(parents=True, exist_ok=True)
m4a_path = out / "probe.m4a"

# Synthesize, then encode to aac/m4a the way a phone recorder would.
mp3 = vl.synth_edge(PHRASE, None, None, None, None)
samples = vl.decode_bytes(mp3, 16000)

container = av.open(str(m4a_path), mode="w", format="mp4")
stream = container.add_stream("aac", rate=16000)
stream.layout = "mono"
frame = av.AudioFrame.from_ndarray(
    np.asarray(samples, dtype=np.float32).reshape(1, -1), format="fltp", layout="mono"
)
frame.sample_rate = 16000
for packet in stream.encode(frame):
    container.mux(packet)
for packet in stream.encode(None):
    container.mux(packet)
container.close()

# Now the real test: transcribe it through the documented entry point.
audio = vl.decode_file(m4a_path, vl.RATE_WHISPER)
result = vl.transcribe_samples(audio, model_name="small")
heard = (result.get("text") or "").strip()

words = [w for w in "quarterly report asked".split() if w in heard.lower()]
ok = bool(heard) and len(words) >= 2

print(f"  m4a file:  {m4a_path.stat().st_size} bytes")
print(f"  heard:     {heard!r}")
print(f"  matched:   {words}")
print(f"  RESULT:    {'PASS' if ok else 'FAIL'}")

raise SystemExit(0 if ok else 1)
