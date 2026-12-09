"""Shared audio helpers for the voice-conversations skill.

Two independent speech paths:
  edge  - Microsoft Edge read-aloud service. Needs internet. Many voices. Best quality.
  local - Supertonic. Runs offline on this machine. One voice (M1).

Audio is read and written in-process with PyAV, so no ffmpeg is needed.
PyAV reads and writes mp3, ogg/opus, m4a, and wav.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULT_EDGE_VOICE = "en-US-EricNeural"
DEFAULT_LOCAL_VOICE = "M1"

# Friendly names -> Edge voice ids. Any other name is passed through as-is.
VOICE_ALIASES = {
    "eric": "en-US-EricNeural",
    "andrew": "en-US-AndrewNeural",
    "brian": "en-US-BrianNeural",
    "christopher": "en-US-ChristopherNeural",
    "guy": "en-US-GuyNeural",
    "roger": "en-US-RogerNeural",
    "steffan": "en-US-SteffanNeural",
    "ava": "en-US-AvaNeural",
    "emma": "en-US-EmmaNeural",
    "jenny": "en-US-JennyNeural",
    "aria": "en-US-AriaNeural",
    "michelle": "en-US-MichelleNeural",
}

# Sample rates per output format.
RATE_MP3 = 24000
RATE_OPUS = 48000
RATE_WAV = 24000
RATE_WHISPER = 16000

# Decode a source clip at the rate its target format wants.
FORMAT_RATES = {"wav": RATE_WAV, "mp3": RATE_MP3, "ogg": RATE_OPUS}


def force_utf8_stdout() -> None:
    """Make stdout/stderr safe for non-ASCII text on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def emit(obj: dict) -> None:
    """Print one JSON line to stdout."""
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def log(msg: str) -> None:
    """Write progress to stderr, so stdout stays parseable."""
    print(msg, file=sys.stderr, flush=True)


def resolve_voice(name: str | None) -> str:
    """Map a friendly voice name to an Edge voice id."""
    if not name:
        return DEFAULT_EDGE_VOICE
    return VOICE_ALIASES.get(name.strip().lower(), name.strip())


def default_out_dir() -> Path:
    """Directory for generated audio. Override with VOICE_OUT_DIR."""
    env = os.environ.get("VOICE_OUT_DIR")
    base = Path(env).expanduser() if env else Path.cwd() / ".voice-out"
    base.mkdir(parents=True, exist_ok=True)
    return base


def apply_hf_home() -> None:
    """Point Hugging Face caches into the workspace when VOICE_HF_HOME is set.

    The default cache lives outside the sandbox, which blocks model downloads.
    Set VOICE_HF_HOME to a writable workspace path on a fresh machine.
    """
    hf = os.environ.get("VOICE_HF_HOME")
    if hf:
        os.environ.setdefault("HF_HOME", hf)
        Path(hf).mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------
# Decoding
# --------------------------------------------------------------------------

def decode_bytes(data: bytes, target_sr: int = RATE_WHISPER):
    """Decode any audio container to mono float32 at target_sr."""
    import io

    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=target_sr)
    chunks = []
    with av.open(io.BytesIO(data)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError("no audio stream in input")
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))

    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)


def decode_file(path: str | os.PathLike, target_sr: int = RATE_WHISPER):
    """Decode an audio file to mono float32 at target_sr."""
    with open(path, "rb") as fh:
        return decode_bytes(fh.read(), target_sr)


def resample_linear(x, sr_in: int, sr_out: int):
    """Resample a mono signal with linear interpolation."""
    import numpy as np

    if len(x) == 0 or sr_in == sr_out:
        return np.asarray(x, dtype=np.float32)

    count = max(1, int(round(len(x) * sr_out / sr_in)))
    if count == 1:
        return np.asarray(x[:1], dtype=np.float32)

    src = np.arange(len(x), dtype=np.float64)
    dst = np.linspace(0.0, len(x) - 1, count)
    return np.interp(dst, src, x).astype(np.float32)


# --------------------------------------------------------------------------
# Encoding
# --------------------------------------------------------------------------

def _encode_chunked(samples, sr: int, path: Path, container: str, codec: str,
                    frame_size: int) -> None:
    """Encode mono float32 samples, padding the last frame to frame_size."""
    import av
    import numpy as np

    pad = (-len(samples)) % frame_size
    if pad:
        samples = np.concatenate([samples, np.zeros(pad, dtype=np.float32)])

    with av.open(str(path), mode="w", format=container) as out:
        stream = out.add_stream(codec, rate=sr, layout="mono")
        for start in range(0, len(samples), frame_size):
            block = samples[start:start + frame_size]
            if len(block) < frame_size:
                block = np.concatenate(
                    [block, np.zeros(frame_size - len(block), dtype=np.float32)]
                )
            frame = av.AudioFrame.from_ndarray(
                block.reshape(1, -1), format="flt", layout="mono"
            )
            frame.sample_rate = sr
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)

    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError(f"encoder wrote no data: {path}")


def write_ogg_opus(samples, sr: int, path: Path) -> None:
    """Write an ogg/opus file. This is the WhatsApp/Telegram voice-note format."""
    signal = resample_linear(samples, sr, RATE_OPUS)
    _encode_chunked(signal, RATE_OPUS, path, "ogg", "libopus", 960)


def write_mp3(samples, sr: int, path: Path) -> None:
    """Write an mp3 file."""
    signal = resample_linear(samples, sr, RATE_MP3)
    _encode_chunked(signal, RATE_MP3, path, "mp3", "libmp3lame", 960)


def write_wav(samples, sr: int, path: Path) -> None:
    """Write a 16-bit PCM wav file.

    Wav is uncompressed, so it is the largest format and the most compatible.
    It plays through Windows Media.SoundPlayer and needs no audio codec.
    """
    import numpy as np
    import wave

    clipped = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(sr))
        wav.writeframes(pcm.tobytes())


def write_format(samples, sr: int, path: Path, fmt: str) -> None:
    """Write samples in the requested format."""
    fmt = fmt.lower().lstrip(".")
    if fmt == "ogg":
        write_ogg_opus(samples, sr, path)
    elif fmt == "mp3":
        write_mp3(samples, sr, path)
    elif fmt == "wav":
        write_wav(samples, sr, path)
    else:
        raise ValueError(f"unsupported format: {fmt}")


# --------------------------------------------------------------------------
# Synthesis
# --------------------------------------------------------------------------

_local_tts = None

# Supertonic voice styles in the v1 model already on this machine.
LOCAL_VOICES = {"M1", "M2", "M3", "M4", "M5", "F1", "F2", "F3", "F4", "F5"}

# Model name to use for the offline engine. The v1 model is what is cached
# locally, so it is the default. Override with VOICE_LOCAL_MODEL.
DEFAULT_LOCAL_MODEL = "supertonic"


def local_model_dir() -> Path | None:
    """Find the offline model directory.

    Order: VOICE_LOCAL_CACHE, then SUPERTONIC_CACHE_DIR, then ~/.cache/<model>.
    Returns None when nothing is cached, which lets the caller download.
    """
    explicit = os.environ.get("VOICE_LOCAL_CACHE") or os.environ.get("SUPERTONIC_CACHE_DIR")
    if explicit:
        return Path(explicit).expanduser()

    model = os.environ.get("VOICE_LOCAL_MODEL", DEFAULT_LOCAL_MODEL)
    # Each Supertonic model uses its own cache directory name.
    for name in (model, "supertonic", "supertonic2", "supertonic3"):
        candidate = Path.home() / ".cache" / name
        if (candidate / "onnx").is_dir():
            return candidate
    return None


def synth_edge(text: str, voice: str | None = None,
               rate: str | None = None, volume: str | None = None,
               pitch: str | None = None) -> bytes:
    """Synthesize with the Edge service. Returns mp3 bytes. Needs internet."""
    import asyncio

    import edge_tts

    kwargs = {}
    if rate:
        kwargs["rate"] = rate
    if volume:
        kwargs["volume"] = volume
    if pitch:
        kwargs["pitch"] = pitch

    communicate = edge_tts.Communicate(text, resolve_voice(voice), **kwargs)

    async def collect() -> bytes:
        audio = bytearray()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                audio.extend(chunk["data"])
        return bytes(audio)

    data = asyncio.run(collect())
    if not data:
        raise RuntimeError("edge returned no audio")
    return data


def synth_local(text: str, voice: str | None = None):
    """Synthesize with Supertonic on this machine. Returns (samples, sample_rate).

    Prefers the model already cached on disk, so this works with no network.
    """
    global _local_tts

    if _local_tts is None:
        from supertonic import TTS

        model = os.environ.get("VOICE_LOCAL_MODEL", DEFAULT_LOCAL_MODEL)
        cache = local_model_dir()

        if cache is not None:
            # Point the library at the cache we found and forbid downloads.
            os.environ["SUPERTONIC_CACHE_DIR"] = str(cache)
            log(f"loading Supertonic model from {cache} (offline)")
            _local_tts = TTS(model=model, auto_download=False)
        else:
            log("no cached Supertonic model found; downloading")
            _local_tts = TTS(model=model, auto_download=True)

    requested = (voice or DEFAULT_LOCAL_VOICE).upper()
    if requested not in LOCAL_VOICES:
        requested = DEFAULT_LOCAL_VOICE
    style = _local_tts.get_voice_style(voice_name=requested)
    wav, _duration = _local_tts.synthesize(text, voice_style=style)

    import numpy as np

    samples = np.asarray(wav, dtype=np.float32).reshape(-1)
    if samples.size == 0:
        raise RuntimeError("Supertonic returned no audio")
    return samples, 44100


def list_edge_voices() -> list[dict]:
    """List voices offered by the Edge service."""
    import asyncio

    import edge_tts

    return asyncio.run(edge_tts.list_voices())


# --------------------------------------------------------------------------
# Transcription
# --------------------------------------------------------------------------

_whisper = None
_whisper_name = ""


def load_whisper(model_name: str = "small"):
    """Load and cache a faster-whisper model."""
    global _whisper, _whisper_name

    if _whisper is not None and _whisper_name == model_name:
        return _whisper

    apply_hf_home()
    from faster_whisper import WhisperModel

    log(f"loading whisper model '{model_name}'...")
    _whisper = WhisperModel(model_name, device="cpu", compute_type="int8")
    _whisper_name = model_name
    return _whisper


def transcribe_samples(audio, model_name: str = "small") -> dict:
    """Transcribe mono float32 audio at 16 kHz."""
    if len(audio) == 0:
        return {"text": "", "language": ""}

    model = load_whisper(model_name)
    segments, info = model.transcribe(audio, beam_size=5)
    text = "".join(segment.text for segment in segments).strip()
    return {"text": text, "language": info.language}
