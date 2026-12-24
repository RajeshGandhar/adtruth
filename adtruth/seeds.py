"""Episode seeds.

A seed fixes everything hidden in an episode, and the code is public, so anyone who
knows a seed can rebuild the truth. Seeds are therefore derived from a salt. The
results in this repository use the public salt below so that anyone can reproduce
them. To evaluate an agent you do not trust, use a salt it has never seen.
"""

from __future__ import annotations

import hashlib
import hmac

PUBLIC_SALT = b"adtruth-v1-public"


def episode_seed(salt: bytes, scenario: str, index: int) -> int:
    digest = hmac.new(salt, f"{scenario}:{index}".encode(), hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "big")
