"""Loads the FinderX engine from its encrypted package (finderx.py.enc).

The engine ships encrypted inside the APK so it cannot be lifted out with
a simple unzip. The decryption key is derived from string fragments plus
the app's own signing-certificate hash, which Kotlin passes in: a copy of
the app that was decompiled, modified and re-signed with a different key
derives a different key and the integrity check below fails, so the
engine simply refuses to load. This is obfuscation-grade protection —
it stops casual copying cold; a determined expert with a rooted phone
can still extract the source at runtime, and we do not pretend otherwise.
"""
import hashlib
import sys
import types

_MAGIC = b"FXENC7"
_FRAGMENTS = ("finderx", "engine", "v7", "sealed", "trigco")


def _derive(cert_hash):
    secret = ":".join(_FRAGMENTS) + ":" + (cert_hash or "").strip().lower()
    return hashlib.sha256(secret.encode("utf-8")).digest()


def _keystream(key, length):
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(key + counter.to_bytes(8, "little")).digest()
        counter += 1
    return bytes(out[:length])


def decrypt_source(enc_path, cert_hash):
    with open(enc_path, "rb") as fh:
        data = fh.read()
    if not data.startswith(_MAGIC):
        raise ValueError("engine package is damaged")
    check = data[len(_MAGIC):len(_MAGIC) + 16]
    body = data[len(_MAGIC) + 16:]
    stream = _keystream(_derive(cert_hash), len(body))
    plain = bytes(a ^ b for a, b in zip(body, stream))
    if hashlib.sha256(plain).digest()[:16] != check:
        raise ValueError("engine integrity check failed")
    return plain.decode("utf-8")


def load_module(enc_path, cert_hash):
    """Load the engine as an importable module (native API path)."""
    source = decrypt_source(enc_path, cert_hash)
    mod = types.ModuleType("finderx_engine")
    mod.__file__ = enc_path
    sys.modules["finderx_engine"] = mod
    exec(compile(source, "finderx.py", "exec"), mod.__dict__)
    return mod


def run_main(enc_path, cert_hash):
    """Run the engine as __main__ (console path)."""
    source = decrypt_source(enc_path, cert_hash)
    globals_dict = {
        "__name__": "__main__",
        "__file__": enc_path,
        "__package__": None,
        "__builtins__": __builtins__,
    }
    exec(compile(source, "finderx.py", "exec"), globals_dict)
