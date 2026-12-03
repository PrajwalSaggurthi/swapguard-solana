"""Input validation for user-supplied identifiers (they end up in URL paths)."""
from __future__ import annotations

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class InvalidMint(ValueError):
    pass


def _b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return b"\x00" * (len(s) - len(s.lstrip("1"))) + body


def validate_mint(mint: str) -> str:
    """Return mint if it is a valid Solana pubkey (32-44 base58 chars, 32 bytes); else raise InvalidMint."""
    if not isinstance(mint, str) or not 32 <= len(mint) <= 44 or any(c not in _B58 for c in mint):
        raise InvalidMint("invalid Solana mint: expected 32-44 base58 characters")
    if len(_b58decode(mint)) != 32:
        raise InvalidMint("invalid Solana mint: does not decode to 32 bytes")
    return mint
