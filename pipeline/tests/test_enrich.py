import json
from pathlib import Path

import pytest
from conftest import LEXICON_ROWS, FakeDetector, FakeTagger, fake_encode, fake_synth, write_source

from mumble_pipeline import enrich, ingest
from mumble_pipeline.lexicon import Lexicon

ENRICH_TOML = """
[enrich]
lexicon = "lex.txt"
tagger_model = "fake"
voice = "fr_FR-test"
band_size = 3
distractor_count = 4
"""

TAGS = {
    "est": ("AUX", "être", {"Person": "3", "Number": "Sing"}),
    "va": ("VERB", "aller", {"Person": "3", "Number": "Sing"}),
    "peut": ("VERB", "pouvoir", {"Person": "3", "Number": "Sing"}),
    "veut": ("VERB", "vouloir", {"Person": "3", "Number": "Sing"}),
    "le": ("DET", "le"),
    "la": ("DET", "la"),
    "une": ("DET", "une"),
    "cette": ("DET", "cette"),
    "rire": ("PRON", "rire"),  # a tagging error the lexicon corrects
    "paris": ("PROPN", "Paris"),
    "il": ("PRON", "il"),
    "elle": ("PRON", "elle"),
}

ROWS = """\
,Le chat est ici.,The cat is here.,est,,manual,CC0
,Elle va au marché.,She goes to the market.,va,,manual,CC0
,Il peut venir demain.,He is able to come tomorrow.,peut,,manual,CC0
,Elle veut du pain.,She wants the bread.,veut,,manual,CC0
,Je vois la maison.,I see the house.,maison,,manual,CC0
,Je vois une voiture.,I see a car.,voiture,,manual,CC0
,Le chien dort ici.,The dog is asleep here.,chien,,manual,CC0
,Je mange une pomme.,I eat an apple.,pomme,,manual,CC0
,Il me fait rire.,He is making me laugh.,rire,,manual,CC0
,Il habite à Paris.,He is living in Paris.,Paris,,manual,CC0
,Bonne fin de week-end.,Have a nice weekend.,end,,manual,CC0
"""


@pytest.fixture
def staged(content: Path) -> Path:
    (content / "fr" / "deck.toml").write_text(
        (content / "fr" / "deck.toml").read_text(encoding="utf-8") + ENRICH_TOML, encoding="utf-8"
    )
    write_source(content, ROWS)
    ingest.run("fr", content, detector=FakeDetector())
    return content


def run(content: Path, *, audio: bool = True, synthesize=fake_synth):
    r = enrich.run("fr", content, lexicon=Lexicon(LEXICON_ROWS), tagger=FakeTagger(TAGS))
    if audio:
        enrich.generate_audio("fr", content, synthesize=synthesize, encode=fake_encode)
    return r


def by_cloze(content: Path) -> dict[str, enrich.Item]:
    items = enrich.load_items(content / "fr" / "build" / "enriched.jsonl")
    return {i.cloze_target: i for i in items}


def findings(content: Path) -> dict[str, list[str]]:
    items = {i.item_id: i.cloze_target for i in by_cloze(content).values()}
    out: dict[str, list[str]] = {}
    for f in enrich.load_findings(content / "fr" / "build" / "enrich_report.csv"):
        out.setdefault(items[f.item_id], []).append(f"{f.severity}:{f.field}")
    return out


def test_fills_lemma_pos_rank_band_and_keeps_order(staged: Path):
    r = run(staged)
    assert r.items == 11
    staged_order = [
        i.item_id for i in ingest.load_staged(staged / "fr" / "build" / "items.jsonl").values()
    ]
    enriched = enrich.load_items(r.enriched_path)
    assert [i.item_id for i in enriched] == staged_order
    est = by_cloze(staged)["est"]
    assert (est.lemma, est.pos) == ("être", "AUX")
    assert est.freq_rank == 2 and est.band == 1  # band_size 3 in this deck
    pomme = by_cloze(staged)["pomme"]
    assert pomme.band == (pomme.freq_rank - 1) // 3 + 1


def test_distractors_same_class_and_agreeing(staged: Path):
    run(staged)
    assert by_cloze(staged)["est"].distractors[:3] == ["va", "peut", "veut"]
    nouns = by_cloze(staged)["maison"].distractors
    assert "chien" in nouns and all(d not in ("est", "va") for d in nouns)


def test_lexicon_corrects_an_impossible_tag(staged: Path):
    run(staged)
    rire = by_cloze(staged)["rire"]
    assert (rire.pos, rire.lemma) == ("VERB", "rire")
    assert "info:pos" in findings(staged)["rire"]


def test_a_capitalised_name_is_flagged_not_corrected(staged: Path):
    run(staged)
    paris = by_cloze(staged)["Paris"]
    assert paris.pos == "PROPN" and paris.distractors == [] and paris.freq_rank is None
    assert "warning:pos" in findings(staged)["Paris"]


def test_a_word_fragment_is_flagged_and_never_offered(staged: Path):
    run(staged)
    assert "warning:cloze_target" in findings(staged)["end"]
    for item in by_cloze(staged).values():
        assert "end" not in item.distractors


def test_audio_refs_and_clips(staged: Path):
    r = run(staged, audio=False)
    items = enrich.load_items(r.enriched_path)
    assert all(i.audio_ref for i in items)  # named before any clip exists
    assert not (staged / "fr" / "audio").exists()
    a = enrich.generate_audio("fr", staged, synthesize=fake_synth, encode=fake_encode)
    assert (a.generated, a.reused, a.failed) == (11, 0, 0)
    assert all((staged / "fr" / "audio" / i.audio_ref).is_file() for i in items)
    a = enrich.generate_audio("fr", staged, synthesize=fake_synth, encode=fake_encode)
    assert (a.generated, a.reused) == (0, 11)


def test_a_failing_clip_is_an_error_finding_not_a_crash(staged: Path):
    def synth(text):
        if "Paris" in text:
            raise RuntimeError("voice exploded")
        return fake_synth(text)

    run(staged, audio=False)
    a = enrich.generate_audio("fr", staged, synthesize=synth, encode=fake_encode)
    assert (a.generated, a.failed) == (10, 1)
    assert "error:audio_ref" in findings(staged)["Paris"]
    # Fixed on the next run: the old error is dropped, other findings stay.
    a = enrich.generate_audio("fr", staged, synthesize=fake_synth, encode=fake_encode)
    assert a.failed == 0
    assert "error:audio_ref" not in findings(staged)["Paris"]
    assert "warning:pos" in findings(staged)["Paris"]


def test_output_is_deterministic(staged: Path):
    run(staged)
    first = (staged / "fr" / "build" / "enriched.jsonl").read_bytes()
    report = (staged / "fr" / "build" / "enrich_report.csv").read_bytes()
    run(staged)
    assert (staged / "fr" / "build" / "enriched.jsonl").read_bytes() == first
    assert (staged / "fr" / "build" / "enrich_report.csv").read_bytes() == report


def test_retired_items_pass_through_untouched(staged: Path):
    items_file = staged / "fr" / "build" / "items.jsonl"
    lines = items_file.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["status"] = "retired"
    items_file.write_text("\n".join([json.dumps(first), *lines[1:]]) + "\n", encoding="utf-8")
    run(staged)
    retired = enrich.load_items(staged / "fr" / "build" / "enriched.jsonl")[0]
    assert retired.status == "retired" and retired.lemma is None and retired.audio_ref is None
    for item in by_cloze(staged).values():
        assert first["cloze_target"] not in item.distractors


def test_needs_a_staged_deck(content: Path):
    with pytest.raises(FileNotFoundError, match="run ingest first"):
        run(content)
