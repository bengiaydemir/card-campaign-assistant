"""Password hashing with Argon2id.

The parameters are argon2-cffi's defaults, the RFC 9106 "low memory" profile (3 passes,
64 MiB, 4 lanes): slow and memory-hard enough that a leaked hash is expensive to crack on
GPUs. Each hash is a PHC string ("$argon2id$v=19$m=65536,t=3,p=4$salt$hash") that carries its
own random salt and parameters, so they can be raised later without breaking old hashes.

Hashing takes tens of milliseconds of CPU: it runs in a worker thread, so the event loop
keeps serving other requests meanwhile.
"""

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from starlette.concurrency import run_in_threadpool

_hasher = PasswordHasher()

# Checked against when the username does not exist, so a failed login costs the same Argon2
# work either way: response times do not tell which usernames have accounts. Made with the
# current parameters, so it takes as long as a real hash.
_DUMMY_HASH = _hasher.hash("no account has this password")


async def hash_password(password: str) -> str:
    return await run_in_threadpool(_hasher.hash, password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        # A wrong password (VerifyMismatchError). A malformed hash (InvalidHashError) is a
        # data bug, not a failed login: it is left to raise and be logged.
        return False


async def verify_password(password_hash: str | None, password: str) -> bool:
    """Whether ``password`` matches ``password_hash``; ``None`` (no such account) is checked
    against a dummy hash and is always False."""
    if password_hash is None:
        await run_in_threadpool(_verify, _DUMMY_HASH, password)
        return False
    return await run_in_threadpool(_verify, password_hash, password)


def needs_rehash(password_hash: str) -> bool:
    """Whether the hash was made with older parameters than today's: re-hash at next login."""
    return _hasher.check_needs_rehash(password_hash)
