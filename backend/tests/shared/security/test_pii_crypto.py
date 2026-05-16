from app.shared.security.pii_crypto import (
    decrypt_id_card_number,
    encrypt_id_card_number,
    is_encrypted_id_card_number,
)


def test_encrypt_decrypt_roundtrip():
    plain = "11010119900101567X"
    cipher = encrypt_id_card_number(plain)
    assert cipher != plain
    assert is_encrypted_id_card_number(cipher)
    assert decrypt_id_card_number(cipher) == plain


def test_decrypt_legacy_plaintext():
    legacy = "310101199001011234"
    assert decrypt_id_card_number(legacy) == legacy
    assert not is_encrypted_id_card_number(legacy)


def test_encrypt_none_roundtrip():
    assert encrypt_id_card_number(None) is None
    assert decrypt_id_card_number(None) is None
