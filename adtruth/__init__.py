"""AdTruth: a causal test bench for AI agents that spend ad money."""

import sys

__version__ = "0.1.0"


def console_utf8() -> None:
    """Make printing a rupee sign safe on consoles and pipes that are not UTF-8 (Windows)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
