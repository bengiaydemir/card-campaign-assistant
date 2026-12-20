from argon2 import PasswordHasher

from app.core.passwords import hash_password, needs_rehash, verify_password

PASSPHRASE = "correct horse battery"


async def test_hash_is_argon2id_and_verifies() -> None:
    hashed = await hash_password(PASSPHRASE)

    assert hashed.startswith("$argon2id$")
    assert PASSPHRASE not in hashed
    assert PasswordHasher().verify(hashed, PASSPHRASE)


async def test_same_password_gets_a_different_salt() -> None:
    assert await hash_password(PASSPHRASE) != await hash_password(PASSPHRASE)


async def test_right_password_verifies() -> None:
    assert await verify_password(await hash_password(PASSPHRASE), PASSPHRASE)


async def test_wrong_password_does_not_verify() -> None:
    assert not await verify_password(await hash_password(PASSPHRASE), "another passphrase")


async def test_missing_account_never_verifies() -> None:
    # Still checked against the dummy hash (same time), but never a match.
    assert not await verify_password(None, "no account has this password")


async def test_hash_with_older_parameters_needs_rehash() -> None:
    old = PasswordHasher(time_cost=1, memory_cost=8 * 1024).hash(PASSPHRASE)

    assert needs_rehash(old)
    assert not needs_rehash(await hash_password(PASSPHRASE))
