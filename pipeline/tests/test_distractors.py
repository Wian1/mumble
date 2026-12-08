import random

from mumble_pipeline.distractors import Candidate, choose, fold, match_case


def cand(form, lemma=None, family="NOM", rank=100, band=1, **morph):
    return Candidate(form, lemma or form, family, rank, band, morph)


def never(form: str, lemma: str) -> bool:
    return False


def test_fold_matches_the_client_key():
    assert fold("Œuvre") == "oeuvre"
    assert fold("été") == "ete"
    assert fold("À") == "a"


def test_same_family_only():
    answer = cand("chat")
    pool = [cand("chien"), cand("mange", family="VER"), cand("rouge", family="ADJ")]
    assert choose(answer, "chat", pool, 4, never) == ["chien"]


def test_never_the_answer_or_a_form_of_its_lemma():
    answer = cand("est", lemma="être", family="VER")
    pool = [
        cand("est", lemma="être", family="VER"),
        cand("était", lemma="être", family="VER"),  # same lemma per tagger
        cand("sont", lemma="sont", family="VER"),  # tagger lemma wrong, lexicon knows better
        cand("va", lemma="aller", family="VER"),
    ]
    is_form_of = lambda form, lemma: (form, lemma) == ("sont", "être")  # noqa: E731
    assert choose(answer, "est", pool, 4, is_form_of) == ["va"]


def test_no_substrings_after_folding_case_and_diacritics():
    answer = cand("a", family="PRE")
    pool = [cand("à", family="PRE"), cand("de", family="PRE")]
    assert choose(answer, "a", pool, 4, never) == ["de"]
    answer = cand("le", family="DET")
    pool = [cand("les", family="DET"), cand("une", family="DET")]
    assert choose(answer, "le", pool, 4, never) == ["une"]


def test_elision_must_match():
    answer = cand("l'", family="DET")
    pool = [cand("la", family="DET"), cand("d'", family="DET"), cand("une", family="DET")]
    assert choose(answer, "l'", pool, 4, never) == ["d'"]
    answer = cand("la", family="DET")
    assert choose(answer, "la", pool, 4, never) == ["une"]


def test_duplicate_forms_are_offered_once():
    answer = cand("chat")
    assert choose(answer, "chat", [cand("chien"), cand("chien"), cand("Chien")], 4, never) == [
        "chien"
    ]


def test_nearby_bands_first_then_widening():
    answer = cand("chat", rank=600, band=2)
    pool = [
        cand("arbre", rank=9000, band=18),
        cand("chien", rank=700, band=2),
        cand("pomme", rank=1400, band=3),
        cand("lune", rank=2600, band=6),
    ]
    assert choose(answer, "chat", pool, 2, never) == ["chien", "pomme"]
    # Not enough nearby: widen to the nearest band first.
    assert choose(answer, "chat", pool, 4, never) == ["chien", "pomme", "lune", "arbre"]


def test_agreement_then_frequency_then_alphabet():
    answer = cand("va", lemma="aller", family="VER", rank=20, Person="3", Number="Sing")
    pool = [
        cand("vont", lemma="vont", family="VER", rank=21, Person="3", Number="Plur"),
        cand("peut", lemma="pouvoir", family="VER", rank=60, Person="3", Number="Sing"),
        cand("veut", lemma="vouloir", family="VER", rank=40, Person="3", Number="Sing"),
        cand("bu", lemma="boire", family="VER", rank=40),
        cand("ai", lemma="avoir", family="VER", rank=40),
    ]
    # veut/peut agree on both features (closer rank first), vont on one, ai/bu on none.
    assert choose(answer, "va", pool, 5, never) == ["veut", "peut", "vont", "ai", "bu"]


def test_order_of_the_pool_does_not_matter():
    answer = cand("chat", rank=50)
    pool = [cand(w, rank=r) for w, r in [("chien", 60), ("pomme", 40), ("lune", 60), ("vin", 45)]]
    expected = choose(answer, "chat", pool, 3, never)
    for seed in range(5):
        shuffled = pool[:]
        random.Random(seed).shuffle(shuffled)
        assert choose(answer, "chat", shuffled, 3, never) == expected


def test_capitalisation_follows_the_answer():
    assert match_case("chien", "Chat") == "Chien"
    assert match_case("chien", "chat") == "chien"
    assert match_case("chien", "ONU") == "chien"
    answer = cand("il", family="PRO")
    assert choose(answer, "Il", [cand("elle", family="PRO")], 4, never) == ["Elle"]
