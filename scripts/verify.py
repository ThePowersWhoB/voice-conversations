#!/usr/bin/env python3
"""End-to-end gate for the voice-conversations skill.

Proves both directions of the loop:
  text -> audio file   (speak.py)
  audio file -> text   (transcribe.py)

Runs offline where it can. The Edge tests need internet and are skipped if it is down.
Exit code 0 means every check passed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = Path(sys.executable)
PHRASE = "The quarterly report is ready for your review."
# Used by the --reply-to check: what the remote user "sent", and our answer.
INCOMING_PHRASE = "Hello, can you send me the numbers for this week?"
REPLY_PHRASE = "Sure, the report is ready for your review."

# A magic-number check per container, so we prove the file is really that format.
MAGIC = {
    "mp3": lambda b: b[:2] == b"\xff\xf3" or b[:3] == b"ID3",
    "ogg": lambda b: b[:4] == b"OggS",
    "wav": lambda b: b[:4] == b"RIFF",
}


def run(args: list[str], timeout: int = 300) -> tuple[int, str, str]:
    proc = subprocess.run(
        [str(PYTHON), *args],
        capture_output=True, text=True, encoding="utf-8", timeout=timeout,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def parse(stdout: str) -> dict:
    for line in reversed(stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {}


class Report:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0
        self.skipped = 0

    def ok(self, name: str, detail: str = "") -> None:
        self.passed += 1
        print(f"  PASS  {name}" + (f"  [{detail}]" if detail else ""))

    def bad(self, name: str, detail: str = "") -> None:
        self.failed += 1
        print(f"  FAIL  {name}" + (f"  [{detail}]" if detail else ""))

    def skip(self, name: str, why: str) -> None:
        self.skipped += 1
        print(f"  SKIP  {name}  [{why}]")

    def check(self, condition: bool, name: str, detail: str = "") -> bool:
        (self.ok if condition else self.bad)(name, detail)
        return bool(condition)


def pick_work_dir() -> Path | None:
    """Return the first writable directory for test artifacts.

    The skill is installed in two places. One copy sits outside the workspace
    sandbox and cannot be written to, so the gate must not assume the directory
    next to itself is usable. Candidates are tried in order and each is probed
    with a real write.
    """
    candidates = []
    if os.environ.get("VOICE_VERIFY_DIR"):
        candidates.append(Path(os.environ["VOICE_VERIFY_DIR"]))
    candidates.append(HERE.parent / ".verify-out")   # next to this copy
    candidates.append(Path.cwd() / ".verify-out")     # where the caller stands

    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return candidate
        except OSError:
            continue
    return None


def purge_stale(work: Path) -> None:
    """Delete previous artifacts before testing.

    Without this, a file left by an earlier successful run makes an existence
    check pass even when the current run failed. That is a false green.
    """
    for name in ("default-out.ogg", "probe.wav", "probe.mp3", "probe.ogg",
                 "offline.wav", "notaudio.ogg", "incoming.ogg", "reply.ogg"):
        try:
            (work / name).unlink(missing_ok=True)
        except OSError:
            pass


def main() -> int:
    report = Report()
    work = pick_work_dir()
    if work is None:
        print("voice-conversations verification")
        print("FAIL: no writable directory for test artifacts.")
        print("Set VOICE_VERIFY_DIR to a writable path, or run the gate from the")
        print("workspace copy of the skill.")
        return 1

    # Start from a clean slate so no stale file can fake a pass.
    purge_stale(work)

    print(f"voice-conversations verification")
    print(f"python: {PYTHON}")
    print(f"work:   {work}\n")

    # ---- Default format is ogg/opus (the WhatsApp/Telegram voice note) ------
    print("Default format")

    default_out = work / "default-out.ogg"
    code, stdout, stderr = run([
        str(HERE / "speak.py"), PHRASE, "--out", str(default_out),
    ])
    default_result = parse(stdout)
    spoke = report.check(
        code == 0 and default_result.get("ok", False) and
        default_result.get("format") == "ogg",
        "speak defaults to ogg/opus",
        default_result.get("format", default_result.get("error", "no result")))
    # Only inspect the container when this run actually produced the file.
    if spoke and default_out.exists():
        report.check(default_out.read_bytes()[:4] == b"OggS",
                     "default output is a real ogg container",
                     default_out.read_bytes()[:4].hex())

    # ---- Direction 1: text -> audio file, and back -------------------------
    print("\nDirection 1: text -> file -> text")

    for fmt in ("wav", "mp3", "ogg"):
        out = work / f"probe.{fmt}"
        code, stdout, stderr = run([
            str(HERE / "speak.py"), PHRASE, "--format", fmt, "--out", str(out),
        ])
        result = parse(stdout)

        if code != 0 or not result.get("ok"):
            detail = result.get("error", "")
            if result.get("attempts"):
                detail = "; ".join(result["attempts"])
            if not detail:
                detail = stderr.strip()[-200:]
            report.bad(f"speak {fmt}", detail)
            continue

        if not report.check(out.exists() and out.stat().st_size > 1000,
                            f"speak {fmt} wrote a file",
                            f"{out.stat().st_size} bytes" if out.exists() else "missing"):
            continue

        head = out.read_bytes()[:8]
        report.check(MAGIC[fmt](head), f"{fmt} magic number", head[:4].hex())

        # Read it back with whisper. This proves the file is real audio.
        code, stdout, stderr = run([
            str(HERE / "transcribe.py"), str(out), "--model", "small",
        ])
        back = parse(stdout)
        if code != 0 or not back.get("ok"):
            report.bad(f"transcribe {fmt}", back.get("error", stderr.strip()[-160:]))
            continue

        text = back.get("text", "")
        report.check(len(text) > 10, f"transcribe {fmt} returned text", f"{len(text)} chars")
        report.check("report" in text.lower() and "ready" in text.lower(),
                     f"transcribe {fmt} round-trip word match", text[:80])
        print(f"        heard: {text[:110]}")

    # ---- Direction 2: offline engine ---------------------------------------
    print("\nDirection 2: offline engine (Supertonic, no internet)")

    offline = work / "offline.wav"
    code, stdout, stderr = run([
        str(HERE / "speak.py"), "Offline synthesis check.", "--engine", "local",
        "--format", "wav", "--out", str(offline),
    ], timeout=600)
    result = parse(stdout)
    if code == 0 and result.get("ok"):
        report.check(offline.exists() and offline.stat().st_size > 1000,
                     "local engine wrote a file", f"{result.get('bytes')} bytes")
        report.check(float(result.get("duration_s", 0)) > 0.5,
                     "local engine duration", f"{result.get('duration_s')}s")
    else:
        report.bad("local engine", result.get("error", stderr.strip()[-160:]))

    # ---- Direction 3: error handling ---------------------------------------
    print("\nDirection 3: failure modes behave")

    code, stdout, _ = run([str(HERE / "speak.py")])
    report.check(code != 0 and not parse(stdout).get("ok", True),
                 "speak with no text fails cleanly")

    code, stdout, _ = run([str(HERE / "transcribe.py"), str(work / "nope.ogg")])
    report.check(code != 0 and not parse(stdout).get("ok", True),
                 "transcribe missing file fails cleanly")

    # A text file is not audio. It must not look like success.
    bogus = work / "notaudio.ogg"
    bogus.write_text("this is not audio", encoding="utf-8")
    code, stdout, _ = run([str(HERE / "transcribe.py"), str(bogus)])
    report.check(code != 0 and not parse(stdout).get("ok", True),
                 "transcribe rejects a non-audio file")

    # ---- Direction 4: the skill docs are self-consistent -------------------
    # SKILL.md examples are copy-pasted by an agent, so every shell variable
    # they use must actually be defined in the same file. A missing definition
    # silently breaks every documented command.
    print("\nDirection 4: SKILL.md is self-consistent")

    skill_md = HERE.parent / "SKILL.md"
    if not skill_md.exists():
        report.bad("SKILL.md present", f"not found at {skill_md}")
    else:
        text = skill_md.read_text(encoding="utf-8")
        defined = set(re.findall(r"(\$\w+)\s*=", text))
        used = set(re.findall(r"(\$\w+)[\\/]", text))
        missing = sorted(used - defined)
        report.check(not missing, "every shell variable in SKILL.md is defined",
                     f"undefined: {missing}" if missing else f"defined: {sorted(defined)}")

    # ---- Direction 5: --reply-to handles both halves in one call ----------
    print("\nDirection 5: reply-to (transcribe their note + speak your reply)")

    # Stand in for the voice note the remote user sent.
    incoming = work / "incoming.ogg"
    code, stdout, _ = run([
        str(HERE / "speak.py"), INCOMING_PHRASE, "--out", str(incoming),
    ])
    if code != 0 or not incoming.exists():
        report.bad("reply-to: could not build the incoming note",
                   parse(stdout).get("error", "no file"))
    else:
        reply = work / "reply.ogg"
        code, stdout, stderr = run([
            str(HERE / "speak.py"), REPLY_PHRASE,
            "--reply-to", str(incoming), "--out", str(reply),
        ])
        result = parse(stdout)
        if code != 0 or not result.get("ok"):
            report.bad("reply-to", result.get("error", stderr.strip()[-160:]))
        else:
            heard = result.get("heard") or {}
            text = (heard.get("text") or "").strip()
            # Both halves must be present in one result.
            report.check(bool(text), "reply-to transcribed the incoming note", text[:80])
            report.check("numbers" in text.lower() and "week" in text.lower(),
                         "reply-to transcript matches what was sent", text[:80])
            # heard must carry the same keys as transcribe.py, since SKILL.md
            # documents that shape. Missing keys means the doc is lying.
            missing_keys = [k for k in ("language", "duration_s", "chars", "model")
                            if k not in heard]
            report.check(not missing_keys, "reply-to heard block matches the documented shape",
                         f"missing: {missing_keys}" if missing_keys else
                         f"keys: {sorted(heard)}")
            report.check(reply.exists() and reply.stat().st_size > 1000,
                         "reply-to wrote the reply file",
                         f"{reply.stat().st_size} bytes" if reply.exists() else "missing")
            if reply.exists():
                report.check(reply.read_bytes()[:4] == b"OggS",
                             "reply-to reply is a real ogg container",
                             reply.read_bytes()[:4].hex())
            # The reply must be our text, not the other person's words.
            code, stdout, _ = run([str(HERE / "transcribe.py"), str(reply)])
            back = parse(stdout).get("text", "").lower()
            report.check("report" in back and "numbers" not in back,
                         "reply-to spoke our reply, not an echo", back[:80])

        # A missing incoming file must fail cleanly, not invent a transcript.
        code, stdout, _ = run([
            str(HERE / "speak.py"), REPLY_PHRASE,
            "--reply-to", str(work / "no-such-note.ogg"),
        ])
        report.check(code != 0 and not parse(stdout).get("ok", True),
                     "reply-to with a missing incoming file fails cleanly")

    print(f"\n{report.passed} passed, {report.failed} failed, {report.skipped} skipped")
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
