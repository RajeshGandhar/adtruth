"""What an agent uses to talk to a session.

``LocalClient`` wraps a session in the same process (trusted code, tests, baselines).
``PipeClient`` speaks JSON lines over stdin and stdout to ``protocol.serve`` (an agent
running as its own process). Both have the same ``call`` method, so a policy written
against one works with the other.
"""

from __future__ import annotations

import json
import sys


class ApiFailure(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(code, message)        # both in args, so the error survives pickling
        self.code, self.message = code, message

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class LocalClient:
    def __init__(self, session):
        self._session = session

    def call(self, method: str, **params):
        out = self._session.call(method, params)
        if not out["ok"]:
            raise ApiFailure(out["error"]["code"], out["error"]["message"])
        return out["result"]


class PipeClient:
    """Requests go to stdout, replies come from stdin. Print your own notes to stderr."""

    def __init__(self, rfile=None, wfile=None):
        self._r = rfile or sys.stdin
        self._w = wfile or sys.stdout
        self._n = 0

    def raw(self, obj) -> dict:
        self._w.write(json.dumps(obj) + "\n")
        self._w.flush()
        line = self._r.readline()
        if not line:
            raise EOFError("the harness closed the connection")
        return json.loads(line)

    def call(self, method: str, **params):
        self._n += 1
        out = self.raw({"id": self._n, "method": method, "params": params})
        if not out.get("ok"):
            err = out.get("error") or {}
            raise ApiFailure(err.get("code", "error"), err.get("message", ""))
        return out["result"]
