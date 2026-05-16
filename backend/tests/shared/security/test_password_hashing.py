from app.shared.security.security import get_password_hash, verify_password


LEGACY_ADMIN_HASH = (
    "$pbkdf2-sha256$29000$.h8jRMi5d47xvleKEaI05g"
    "$JsXU0qDY/YKz8IA5J6BibirCo2EX7OdSIoUkb1lQ4MY"
)


def test_verify_password_accepts_current_hash_format():
    password_hash = get_password_hash("Admin-pass-2024")

    assert verify_password("Admin-pass-2024", password_hash) is True
    assert verify_password("wrong-password", password_hash) is False


def test_verify_password_accepts_legacy_passlib_pbkdf2_sha256_hash():
    assert verify_password("admin123", LEGACY_ADMIN_HASH) is True
    assert verify_password("wrong-password", LEGACY_ADMIN_HASH) is False
