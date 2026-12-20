"""Password hashing with Argon2id.

The parameters are argon2-cffi's defaults, the RFC 9106 "low memory" profile (3 passes,
64 MiB, 4 lanes): slow and memory-hard enough that a leaked hash is expensive to crack on
GPUs. Each hash is a PHC string ("$argon2id$v=19$m=65536,t=3,p=4$salt$hash") that carries its
own random salt and parameters, so they can be raised later without breaking old hashes.

Hashing takes tens of milliseconds of CPU: it runs in a worker thread, so the event loop
keeps serving other requests meanwhile.
"""

from argon2 import PasswordHasher
from starlette.concurrency import run_in_threadpool

_hasher = PasswordHasher()


async def hash_password(password: str) -> str:
    return await run_in_threadpool(_hasher.hash, password)
