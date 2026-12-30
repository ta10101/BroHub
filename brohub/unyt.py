"""Validation of Unyt agent *public* keys.

Only the public key is ever needed to attribute a node to a Unyt account. This
module recognises a well-formed key, catches typos through the key's built-in
checksum, and refuses input that looks like a secret so it is never stored.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re

_AGENT_PREFIX = bytes([0x84, 0x20, 0x24])
_KEY_RE = re.compile(r"^u[A-Za-z0-9_-]{52}$")


class KeyProblem(ValueError):
    """The text is not a usable Unyt public key. The message is safe to show."""


def _checksum(core: bytes) -> bytes:
    digest = hashlib.blake2b(core, digest_size=16).digest()
    out = bytearray(4)
    for i, byte in enumerate(digest):
        out[i % 4] ^= byte
    return bytes(out)


def parse_public_key(text: str) -> str:
    """Return the cleaned key, or raise KeyProblem. Never echoes the input."""
    key = (text or "").strip()
    if not key:
        raise KeyProblem("Paste your Unyt public key. It starts with uhCAk.")
    if len(key.split()) > 1:
        raise KeyProblem(
            "That looks like a recovery phrase or several words, not a public key. "
            "Never share a recovery phrase with any app. It has not been saved."
        )
    if not key.startswith("uhCAk"):
        raise KeyProblem(
            "A Unyt public key starts with uhCAk. If this was a password or private "
            "key, do not paste it here. It has not been saved."
        )
    if not _KEY_RE.match(key):
        raise KeyProblem("That key is incomplete or has extra characters. Copy it again from Unyt.")
    try:
        raw = base64.b64decode(key[1:], altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        raise KeyProblem("That key is not valid. Copy it again from Unyt.") from None
    if len(raw) != 39 or raw[:3] != _AGENT_PREFIX or _checksum(raw[3:35]) != raw[35:]:
        raise KeyProblem("That key has a typo in it. Copy it again from Unyt.")
    return key


def shorten(key: str) -> str:
    return f"{key[:10]}…{key[-6:]}" if key else ""
