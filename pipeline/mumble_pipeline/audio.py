"""Sentence audio (PLAN.md Section 11.4, ADR 0008): Piper TTS, encoded to MP3.

Piper samples noise, so the same text gives slightly different audio each run, and encoders
stamp random stream ids. Audio therefore cannot be "rebuilt and compared". Instead each clip is
named after what it says and how: ``audio_ref = sha256(voice | settings | sentence)[:16].mp3``.
A clip is generated only when its file is missing, so re-running enrich costs nothing, editing a
sentence produces a new clip, and an unchanged sentence keeps its clip (and its learners' cache).

Piper and PyAV are imported lazily; tests inject fakes.
"""

from __future__ import annotations

import hashlib
import io
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

AUDIO_EXTENSION = ".mp3"
REF_CHARS = 16
MP3_BIT_RATE = 48_000


@dataclass(frozen=True)
class VoiceSettings:
    voice: str  # Piper voice name, e.g. fr_FR-siwis-medium
    length_scale: float = 1.0  # > 1 is slower

    def fingerprint(self) -> str:
        return f"{self.voice}|length_scale={self.length_scale:g}"


def audio_ref(settings: VoiceSettings, sentence: str) -> str:
    payload = f"{settings.fingerprint()}\x1f{sentence}".encode()
    return hashlib.sha256(payload).hexdigest()[:REF_CHARS] + AUDIO_EXTENSION


class Synthesizer(Protocol):
    def __call__(self, text: str) -> tuple[bytes, int]:
        """16-bit mono PCM and its sample rate."""
        ...


Encoder = Callable[[bytes, int], bytes]


class PiperSynthesizer:
    def __init__(self, model_path: Path, settings: VoiceSettings) -> None:
        from piper import PiperVoice, SynthesisConfig  # noqa: PLC0415 - optional dependency

        self._voice = PiperVoice.load(str(model_path))
        self._config = SynthesisConfig(length_scale=settings.length_scale)

    def __call__(self, text: str) -> tuple[bytes, int]:
        chunks = self._voice.synthesize(text, syn_config=self._config)
        pcm = b"".join(c.audio_int16_bytes for c in chunks)
        return pcm, self._voice.config.sample_rate


def encode_mp3(pcm: bytes, sample_rate: int) -> bytes:
    """Mono MP3 via PyAV's bundled FFmpeg (libmp3lame). No system ffmpeg needed."""
    import av  # noqa: PLC0415 - optional dependency
    import numpy as np  # noqa: PLC0415

    buf = io.BytesIO()
    with av.open(buf, "w", format="mp3") as out:
        stream = out.add_stream("libmp3lame", rate=sample_rate, layout="mono")
        stream.bit_rate = MP3_BIT_RATE
        frame = av.AudioFrame.from_ndarray(
            np.frombuffer(pcm, dtype=np.int16).reshape(1, -1), format="s16", layout="mono"
        )
        frame.sample_rate = sample_rate
        # libmp3lame wants planar samples in fixed-size frames; the resampler does both.
        resampler = av.AudioResampler(
            format=stream.codec_context.format, layout="mono", rate=sample_rate
        )
        for f in [*resampler.resample(frame), *resampler.resample(None)]:
            for packet in stream.encode(f):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def ensure_clip(
    directory: Path, ref: str, text: str, synthesize: Synthesizer, encode: Encoder
) -> bool:
    """Write ``directory/ref`` if it is missing. Returns True if a clip was generated."""
    path = directory / ref
    if path.is_file() and path.stat().st_size > 0:
        return False
    pcm, rate = synthesize(text)
    if not pcm:
        raise ValueError(f"synthesizer returned no audio for {text!r}")
    data = encode(pcm, rate)
    directory.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)  # never leave a half-written clip behind under the final name
    return True
