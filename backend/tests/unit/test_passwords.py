from argon2 import PasswordHasher

from app.core.passwords import hash_password

PASSPHRASE = "correct horse battery"


async def test_hash_is_argon2id_and_verifies() -> None:
    hashed = await hash_password(PASSPHRASE)

    assert hashed.startswith("$argon2id$")
    assert PASSPHRASE not in hashed
    assert PasswordHasher().verify(hashed, PASSPHRASE)


async def test_same_password_gets_a_different_salt() -> None:
    assert await hash_password(PASSPHRASE) != await hash_password(PASSPHRASE)
