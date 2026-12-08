from mumble_pipeline.ids import content_hash, generate_item_id, is_valid_item_id


def test_hash_is_deterministic_and_language_scoped():
    a = content_hash("fr", "Le chat dort.", "chat")
    assert a == content_hash("fr", "Le chat dort.", "chat")
    assert a != content_hash("es", "Le chat dort.", "chat")
    assert a != content_hash("fr", "Le chat dort.", "dort")


def test_hash_ignores_case_whitespace_and_quote_style():
    assert content_hash("fr", "L\u2019homme  dort.", "homme") == content_hash(
        "fr", "l'homme dort.", "Homme"
    )


def test_generated_id_shape():
    item_id = generate_item_id("fr", content_hash("fr", "Le chat dort.", "chat"), set())
    assert item_id.startswith("fr_")
    assert len(item_id) == len("fr_") + 12
    assert is_valid_item_id("fr", item_id)


def test_collision_gets_a_numbered_suffix():
    digest = content_hash("fr", "Le chat dort.", "chat")
    base = generate_item_id("fr", digest, set())
    assert generate_item_id("fr", digest, {base}) == f"{base}-2"
    assert generate_item_id("fr", digest, {base, f"{base}-2"}) == f"{base}-3"


def test_id_validation():
    assert is_valid_item_id("fr", "fr_0123456789ab")
    assert is_valid_item_id("fr", "fr_0123456789ab-2")
    assert is_valid_item_id("pt-BR", "pt-BR_0123456789ab")
    assert not is_valid_item_id("fr", "es_0123456789ab")
    assert not is_valid_item_id("fr", "fr_")
    assert not is_valid_item_id("fr", "fr_abc def")
