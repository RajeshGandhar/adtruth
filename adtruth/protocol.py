"""Run an agent that is not trusted as a separate process.

The agent gets a pipe and nothing else: one JSON object per line in, one per line out.
It never sees the seed, the simulator or the truth. See README, "Threat model", for
what this does and does not protect against.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from .session import Session

MAX_LINE = 65536
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# Windows will not start a Python child without these. They say nothing about the episode.
_WINDOWS_NEEDS = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP")
_EOF, _TOO_LONG = object(), object()


def child_env(pass_env=()) -> dict:
    """A small, clean environment. Nothing about the episode is in it."""
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": ROOT, "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1"}
    for k in (*(_WINDOWS_NEEDS if os.name == "nt" else ()), *pass_env):
        if k in os.environ:
            env[k] = os.environ[k]
    return env


def _read_lines(stream, out: queue.Queue, max_line: int) -> None:
    """Reader thread: hand complete lines to the main loop, never holding more than one line."""
    try:
        while True:
            line = stream.readline(max_line + 2)
            if not line:
                break
            if line.endswith(b"\n"):
                line = line[:-1]
            elif len(line) <= max_line:
                break                       # the agent stopped in the middle of a line
            if len(line) > max_line:
                out.put(_TOO_LONG)
                return
            out.put(line)
    except (OSError, ValueError):
        pass
    out.put(_EOF)


def _kill(proc) -> None:
    """Stop the agent and anything it started."""
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    else:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.kill()
        except OSError:
            pass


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
    lines: queue.Queue = queue.Queue(maxsize=64)      # a full queue makes the agent wait
    reader = threading.Thread(target=_read_lines, args=(proc.stdout, lines, max_line), daemon=True)
    reader.start()
    # The loop below can block while writing to an agent that never reads. The watchdog
    # ends the agent at the time limit wherever the loop is.
    expired = threading.Event()

    def expire():
        expired.set()
        _kill(proc)

    watchdog = threading.Timer(time_limit, expire)
    watchdog.daemon = True
    watchdog.start()
    t0 = time.monotonic()
    calls = bad = 0
    reason = "eof"
    try:
        while True:
            left = time_limit - (time.monotonic() - t0)
            if left <= 0:
                reason = "time_limit"
                break
            try:
                line = lines.get(timeout=left)
            except queue.Empty:
                reason = "time_limit"
                break
            if line is _EOF:
                break
            if line is _TOO_LONG:
                reason = "line_too_long"
                break
            if not line.strip():
                continue
            calls += 1
            if calls > max_calls:
                reason = "call_limit"
                break
            reply, stop = _answer(session, line)
            bad += not reply.get("ok", False)
            if transcript is not None:
                transcript.append((line, reply))
            try:
                proc.stdin.write((json.dumps(reply) + "\n").encode())
                proc.stdin.flush()
            except (BrokenPipeError, OSError):
                break
            if stop:
                reason = "bye"
                break
    finally:
        watchdog.cancel()
        _kill(proc)
        proc.wait()
        if expired.is_set():
            reason = "time_limit"
        while reader.is_alive():                      # let the reader see the closed pipe and finish
            try:
                lines.get_nowait()
            except queue.Empty:
                reader.join(0.05)
        for f in (proc.stdin, proc.stdout):
            try:
                f.close()
            except OSError:
                pass
        shutil.rmtree(workdir, ignore_errors=True)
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
