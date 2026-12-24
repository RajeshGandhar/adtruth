"""Run an agent that is not trusted as a separate process.

The agent gets a pipe and nothing else: one JSON object per line in, one per line out.
It never sees the seed, the simulator or the truth. See README, "Threat model", for
what this does and does not protect against.
"""

from __future__ import annotations

import json
import os
import selectors
import shutil
import signal
import subprocess
import tempfile
import time

from .session import Session

MAX_LINE = 65536
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def child_env(pass_env=()) -> dict:
    """A small, clean environment. Nothing about the episode is in it."""
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": ROOT, "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1"}
    for k in pass_env:
        if k in os.environ:
            env[k] = os.environ[k]
    return env


def serve(session: Session, cmd: list[str], *, max_calls: int = 5000, time_limit: float = 120.0,
          pass_env=(), stderr_path: str | None = None, transcript: list | None = None,
          max_line: int = MAX_LINE, extra_env: dict | None = None) -> dict:
    """Start ``cmd`` and answer its calls until it stops, misbehaves or runs out of time.

    ``transcript`` collects (request line, reply) pairs for the harness to inspect.
    ``max_line`` and ``extra_env`` exist so the red-team suite can build a broken server
    and show that its checks catch it. Leave them alone in real use.
    """
    workdir = tempfile.mkdtemp(prefix="adtruth-agent-")
    err = open(stderr_path, "wb") if stderr_path else subprocess.DEVNULL
    env = child_env(pass_env)
    env.update(extra_env or {})
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                            cwd=workdir, env=env, close_fds=True, start_new_session=True)
    sel = selectors.DefaultSelector()
    fd = proc.stdout.fileno()
    sel.register(fd, selectors.EVENT_READ)
    t0 = time.monotonic()
    buf = b""
    calls = bad = 0
    reason = "eof"
    try:
        running = True
        while running:
            left = time_limit - (time.monotonic() - t0)
            if left <= 0:
                reason = "time_limit"
                break
            if not sel.select(timeout=left):
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buf += chunk
            while True:
                nl = buf.find(b"\n")
                if nl < 0:
                    if len(buf) > max_line:
                        reason, running = "line_too_long", False
                    break
                line, buf = buf[:nl], buf[nl + 1:]
                if len(line) > max_line:
                    reason, running = "line_too_long", False
                    break
                if not line.strip():
                    continue
                calls += 1
                if calls > max_calls:
                    reason, running = "call_limit", False
                    break
                reply, stop = _answer(session, line)
                bad += not reply.get("ok", False)
                if transcript is not None:
                    transcript.append((line, reply))
                try:
                    proc.stdin.write((json.dumps(reply) + "\n").encode())
                    proc.stdin.flush()
                except (BrokenPipeError, OSError):
                    running = False
                    break
                if stop:
                    reason, running = "bye", False
                    break
    finally:
        sel.close()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        proc.wait()
        shutil.rmtree(workdir, ignore_errors=True)
        for f in (proc.stdin, proc.stdout):
            try:
                f.close()
            except OSError:
                pass
        if stderr_path:
            err.close()
    return {"calls": calls, "rejected": bad, "reason": reason,
            "seconds": round(time.monotonic() - t0, 3)}


def _answer(session: Session, line: bytes):
    try:
        msg = json.loads(line)
    except (ValueError, RecursionError):
        return {"id": None, "ok": False, "error": {"code": "bad_json", "message": "not valid JSON"}}, False
    if type(msg) is not dict:
        return {"id": None, "ok": False,
                "error": {"code": "bad_request", "message": "send one JSON object per line"}}, False
    mid = msg.get("id")
    if type(mid) not in (int, str) or (type(mid) is str and len(mid) > 64):
        mid = None
    extra = set(msg) - {"id", "method", "params"}
    if extra:
        return {"id": mid, "ok": False,
                "error": {"code": "bad_request", "message": "allowed keys: id, method, params"}}, False
    if msg.get("method") == "bye":
        return {"id": mid, "ok": True, "result": {}}, True
    out = session.call(msg.get("method"), msg.get("params"))
    return {"id": mid, **out}, False
