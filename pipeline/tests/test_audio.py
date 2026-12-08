from pathlib import Path

import pytest
from conftest import fake_encode, fake_synth

from mumble_pipeline.audio import VoiceSettings, audio_ref, ensure_clip

VOICE = VoiceSettings("fr_FR-siwis-medium")


def test_audio_ref_is_a_stable_name_for_what_is_said_and_how():
    ref = audio_ref(VOICE, "Bonjour.")
    assert ref == audio_ref(VoiceSettings("fr_FR-siwis-medium", 1.0), "Bonjour.")
    assert ref.endswith(".mp3") and len(ref) == 16 + 4
    assert ref != audio_ref(VOICE, "Bonjour !")
    assert ref != audio_ref(VoiceSettings("fr_FR-upmc-medium"), "Bonjour.")
    assert ref != audio_ref(VoiceSettings("fr_FR-siwis-medium", 1.1), "Bonjour.")


def test_clip_is_generated_once_then_reused(tmp_path: Path):
    calls = []

    def synth(text):
        calls.append(text)
        return fake_synth(text)

    ref = audio_ref(VOICE, "Bonjour.")
    assert ensure_clip(tmp_path / "audio", ref, "Bonjour.", synth, fake_encode) is True
    assert ensure_clip(tmp_path / "audio", ref, "Bonjour.", synth, fake_encode) is False
    assert calls == ["Bonjour."]
    assert (tmp_path / "audio" / ref).read_bytes().startswith(b"MP3")
    assert list((tmp_path / "audio").iterdir()) == [tmp_path / "audio" / ref]  # no .tmp left


def test_an_empty_clip_is_regenerated(tmp_path: Path):
    ref = audio_ref(VOICE, "Salut.")
    (tmp_path / ref).write_bytes(b"")
    assert ensure_clip(tmp_path, ref, "Salut.", fake_synth, fake_encode) is True


def test_silence_is_an_error(tmp_path: Path):
    with pytest.raises(ValueError, match="no audio"):
        ensure_clip(tmp_path, "x.mp3", "...", lambda t: (b"", 22050), fake_encode)
    assert not (tmp_path / "x.mp3").exists()
