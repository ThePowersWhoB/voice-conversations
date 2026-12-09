"""Prove the edge -> local fallback in speak.py.

Simulates an unreachable Edge service, then runs the normal CLI path with
--engine auto and checks that audio still came out, produced by the local engine.

Run: python fallback_probe.py <out-path>
Exit 0 means the fallback worked.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import voicelib as vl  # noqa: E402

# Make Edge fail the way a network outage would.
def unreachable(*args, **kwargs):
    raise RuntimeError("simulated: network unreachable")


vl.synth_edge = unreachable

import speak as sp  # noqa: E402  (import after the patch, so it sees it)

out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / ".verify-out" / "fallback.ogg"
sys.argv = ["speak.py", "Fallback probe.", "--engine", "auto", "--out", str(out)]

code = sp.main()

# speak.main() printed the JSON result to stdout; check the file it claims.
ok = code == 0 and out.exists() and out.stat().st_size > 1000
head = out.read_bytes()[:4] if out.exists() else b""
is_ogg = head == b"OggS"

print(json.dumps({
    "ok": bool(ok and is_ogg),
    "exit_code": code,
    "file": str(out),
    "bytes": out.stat().st_size if out.exists() else 0,
    "is_ogg": is_ogg,
}), file=sys.stderr)

raise SystemExit(0 if (ok and is_ogg) else 1)
