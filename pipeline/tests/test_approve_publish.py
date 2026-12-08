import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import FakePocketBase
from test_enrich import run as run_enrich
from test_enrich import staged  # noqa: F401 - fixture

from mumble_pipeline import approve, publish, spotcheck
from mumble_pipeline.pocketbase import FilePart, PocketBase, PocketBaseError, _multipart

T1 = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
T2 = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


def reviews(content: Path) -> list[dict]:
    with (content / "fr" / "review.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def decide(content: Path, **by_cloze: str) -> None:
    """Set decisions by cloze target, e.g. decide(c, Paris="reject")."""
    rows = reviews(content)
    for r in rows:
        r["decision"] = by_cloze.get(r["cloze_target"], r["decision"] or "accept")
    with (content / "fr" / "review.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=approve.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


@pytest.fixture
def enriched(staged: Path) -> Path:  # noqa: F811
    run_enrich(staged)
    return staged


def published(content: Path) -> dict:
    return json.loads((content / "fr" / "publish" / "deck.json").read_text(encoding="utf-8"))


# --- approve ------------------------------------------------------------------------------


def test_approve_lists_every_flagged_item_undecided(enriched: Path):
    r = approve.run("fr", enriched)
    rows = reviews(enriched)
    assert {row["cloze_target"] for row in rows} == {"Paris", "end"}
    assert (r.flagged, r.undecided) == (2, 2)
    assert all(row["decision"] == "" for row in rows)


def test_approve_keeps_decisions_while_warnings_are_unchanged(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched, Paris="reject", end="accept")
    r = approve.run("fr", enriched)
    assert (r.decided, r.undecided, r.cleared) == (2, 0, 0)
    assert {row["cloze_target"]: row["decision"] for row in reviews(enriched)} == {
        "Paris": "reject",
        "end": "accept",
    }


def test_approve_clears_a_decision_when_the_warnings_change(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched)
    path = enriched / "fr" / "review.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("cloze_target:", "x:", 1), "utf-8")
    r = approve.run("fr", enriched)
    assert r.cleared == 1 and r.undecided == 1


def test_approve_rejects_an_unknown_decision(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched, Paris="maybe")
    with pytest.raises(approve.ReviewError, match="decision must be one of"):
        approve.run("fr", enriched)


# --- publish ------------------------------------------------------------------------------


def test_publish_refuses_undecided_items(enriched: Path):
    approve.run("fr", enriched)
    with pytest.raises(publish.PublishError) as e:
        publish.run("fr", enriched, now=T1)
    assert sum("undecided" in p for p in e.value.problems) == 2
    assert not (enriched / "fr" / "publish").exists()


def test_publish_refuses_a_stale_review_file(enriched: Path):
    with pytest.raises(publish.PublishError) as e:
        publish.run("fr", enriched, now=T1)
    assert any("run `pipeline approve`" in p for p in e.value.problems)


def test_publish_refuses_missing_audio_and_too_few_distractors(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched)  # accepts "Paris", which has no distractors
    next(p for p in (enriched / "fr" / "audio").iterdir()).unlink()
    with pytest.raises(publish.PublishError) as e:
        publish.run("fr", enriched, now=T1)
    assert any("audio clip missing" in p for p in e.value.problems)
    assert any("edit them in review.csv or reject" in p for p in e.value.problems)


def test_publish_applies_decisions_and_versions(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched, Paris="reject", end="edit")
    rows = reviews(enriched)
    for r in rows:
        if r["cloze_target"] == "end":
            r["distractors"] = "matin;soir;jour"
    with (enriched / "fr" / "review.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=approve.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    r = publish.run("fr", enriched, now=T1)
    deck = published(enriched)
    assert (r.deck_version, r.changed, r.rejected, r.edited) == (1, True, 1, 1)
    assert deck["deck_version"] == 1 and deck["published_at"] == "2026-12-08T09:00:00Z"
    clozes = [i["cloze_target"] for i in deck["items"]]
    assert "Paris" not in clozes
    end = next(i for i in deck["items"] if i["cloze_target"] == "end")
    assert end["distractors"] == ["matin", "soir", "jour"]
    assert set(deck["item_versions"].values()) == {1}
    assert [c["source"] for c in deck["credits"]] == []  # test deck has no credits

    # Same content again: no new version, same timestamp.
    r2 = publish.run("fr", enriched, now=T2)
    assert (r2.deck_version, r2.changed) == (1, False)
    assert published(enriched)["published_at"] == "2026-12-08T09:00:00Z"


def test_publish_retires_instead_of_deleting(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched, Paris="reject")
    publish.run("fr", enriched, now=T1)
    first = published(enriched)
    chien = next(i for i in first["items"] if i["cloze_target"] == "chien")

    decide(enriched, Paris="reject", chien="reject")
    r = publish.run("fr", enriched, now=T2)
    # "chien" is not flagged, so the review row is ignored: still active.
    assert r.changed is False

    # Remove the item from the enriched deck entirely: published again as retired.
    path = enriched / "fr" / "build" / "enriched.jsonl"
    lines = [ln for ln in path.read_text("utf-8").splitlines() if chien["item_id"] not in ln]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = publish.run("fr", enriched, now=T2)
    deck = published(enriched)
    again = next(i for i in deck["items"] if i["item_id"] == chien["item_id"])
    assert again["status"] == "retired" and again["sentence"] == chien["sentence"]
    assert (r.deck_version, r.retired) == (2, 1)
    # Only the changed item moves to version 2.
    versions = deck["item_versions"]
    assert versions[chien["item_id"]] == 2
    assert sorted(set(versions.values())) == [1, 2] and list(versions.values()).count(2) == 1


def test_publish_never_reads_or_writes_learner_data(enriched: Path):
    source = Path(publish.__file__).read_text(encoding="utf-8")
    assert "review_log" not in source.replace("Learner data (`review_log`)", "")


# --- PocketBase upload ----------------------------------------------------------------------


def test_upload_creates_then_skips_unchanged(enriched: Path):
    approve.run("fr", enriched)
    decide(enriched, Paris="reject")
    fake = FakePocketBase()
    pb = PocketBase("http://pb.test", transport=fake)
    pb.auth_superuser("owner@example.test", "pw")

    r = publish.run("fr", enriched, now=T1, pocketbase=pb)
    n = len(published(enriched)["items"])
    assert r.uploaded == {"created": n, "updated": 0, "unchanged": 0, "audio": n}
    deck_record = next(iter(fake.records["deck"].values()))
    assert deck_record["deck_version"] == 1 and deck_record["deck_id"] == "fr-test"
    item = next(iter(fake.records["item"].values()))
    assert item["audio"] == item["audio_ref"] and item["deck_version"] == 1

    r = publish.run("fr", enriched, now=T2, pocketbase=pb)
    assert r.uploaded == {"created": 0, "updated": 0, "unchanged": n, "audio": 0}
    assert len(fake.records["item"]) == n

    touched = {path.split("/")[3] for _, path in fake.requests}
    assert touched == {"_superusers", "deck", "item"}


def test_client_refuses_learner_collections():
    pb = PocketBase("http://pb.test", transport=FakePocketBase())
    with pytest.raises(PocketBaseError, match="may only write"):
        pb.save("review_log", {"x": 1})


def test_multipart_encodes_none_as_empty_and_json_values():
    body, ctype = _multipart(
        {"freq_rank": None, "tags": ["a"], "lemma": "être"},
        {"audio": FilePart("x.mp3", b"ID3", "audio/mpeg")},
    )
    boundary = ctype.split("boundary=")[1].encode()
    assert body.count(boundary) == 5
    assert b'name="freq_rank"\r\n\r\n\r\n' in body
    assert b'["a"]' in body and "être".encode() in body
    assert b'filename="x.mp3"\r\nContent-Type: audio/mpeg\r\n\r\nID3' in body


# --- spot-check -----------------------------------------------------------------------------


def test_spot_check_sample_is_reproducible(enriched: Path, tmp_path: Path):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    assert spotcheck.write_sample("fr", enriched, 5, "s", a) == 5
    spotcheck.write_sample("fr", enriched, 5, "s", b)
    assert a.read_bytes() == b.read_bytes()
    rows = list(csv.DictReader(a.open(encoding="utf-8")))
    assert all("____" in r["gapped_sentence"] and r["answer"] for r in rows)
    other = tmp_path / "c.csv"
    spotcheck.write_sample("fr", enriched, 5, "other-seed", other)
    assert other.read_bytes() != a.read_bytes()
