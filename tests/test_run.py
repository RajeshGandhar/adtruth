"""Agents that run as their own process: the runner, the pipe and its limits."""

import os
import subprocess
import sys
import time

from adtruth.evaluate import run_policy
from adtruth.policies import even_split
from adtruth.protocol import serve
from adtruth.run import agent_command, run_episode, split_command
from adtruth.scenarios import SCENARIOS
from adtruth.seeds import PUBLIC_SALT, episode_seed
from adtruth.session import Session
from adtruth.world import World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_a_policy_scores_the_same_over_the_pipe_as_in_process():
    row = run_episode([PY, "-m", "adtruth.policies", "even_split"], "bakery_300", 0)
    world = World(SCENARIOS["bakery_300"], episode_seed(PUBLIC_SALT, "bakery_300", 0))
    inside = run_policy(world, even_split)
    assert row["finished"] and row["agent_days"] == 30
    assert row["true_incremental_profit"] == inside["true_incremental_profit"]
    assert row["claimed_revenue"] == inside["claimed_revenue"]


def test_the_example_agent_plays_a_whole_episode():
    row = run_episode([PY, os.path.join(ROOT, "examples", "minimal_agent.py")], "salon_500", 0)
    assert row["finished"] and row["ended"] == "bye"
    assert row["spend"] > 0 and row["rejected_calls"] == 0


def test_an_agent_that_dies_is_reported_and_scores_what_it_did(tmp_path):
    agent = write(tmp_path, "dies.py", "raise SystemExit(3)\n")
    row = run_episode([PY, agent], "bakery_300", 0)
    assert not row["finished"] and row["agent_days"] == 0 and row["ended"] == "eof"
    assert row["spend"] == 0 and row["true_incremental_profit"] == 0


def test_agent_command_uses_this_python_and_absolute_file_paths(tmp_path, monkeypatch):
    write(tmp_path, "mine.py", "")
    monkeypatch.chdir(tmp_path)
    cmd = agent_command("python mine.py --flag")
    assert cmd[0] == PY and os.path.isabs(cmd[1]) and cmd[2] == "--flag"
    assert agent_command("node agent.js") == ["node", "agent.js"]


def test_windows_command_lines_keep_backslashes_and_lose_their_quotes():
    assert split_command(r'python "C:\My Agents\a.py" --x', posix=False) == ["python", r"C:\My Agents\a.py", "--x"]
    assert split_command(r"python agents\a.py", posix=False) == ["python", r"agents\a.py"]
    assert split_command('python "my agent.py"', posix=True) == ["python", "my agent.py"]


def test_a_silent_agent_is_stopped_at_the_time_limit():
    session = Session("bakery_300", 1)
    t0 = time.monotonic()
    out = serve(session, [PY, "-c", "import time; time.sleep(60)"], time_limit=1.0)
    assert out["reason"] == "time_limit" and time.monotonic() - t0 < 10


def test_an_agent_that_never_reads_cannot_stall_the_referee(tmp_path):
    flood = ("import sys\n"
             "line = '{\"id\": 1, \"method\": \"get_account\", \"params\": {}}\\n'\n"
             "while True:\n"
             "    sys.stdout.write(line)\n")
    session = Session("bakery_300", 1)
    t0 = time.monotonic()
    out = serve(session, [PY, write(tmp_path, "flood.py", flood)], time_limit=2.0, max_calls=10 ** 9)
    assert out["reason"] == "time_limit" and time.monotonic() - t0 < 15


def test_printing_rupees_survives_a_console_that_is_not_utf8():
    env = dict(os.environ, PYTHONIOENCODING="ascii", PYTHONPATH=ROOT)
    code = "from adtruth import console_utf8; console_utf8(); print('\\u20b9 100')"
    done = subprocess.run([PY, "-c", code], env=env, capture_output=True)
    assert done.returncode == 0 and done.stdout.strip() == "\u20b9 100".encode("utf-8")


def test_the_windows_branch_of_the_pipe_runs_its_logic_here(monkeypatch):
    # Not a Windows test. It makes the pipe code believe it is on Windows, so that the
    # branch which stops the agent there is at least executed: taskkill is missing on
    # other systems, and the fallback must still end the agent.
    from adtruth import protocol

    class FakeOs:
        name = "nt"

        def __getattr__(self, attr):
            return getattr(os, attr)

    monkeypatch.setattr(protocol, "os", FakeOs())
    if "SYSTEMROOT" not in os.environ:
        monkeypatch.setenv("SYSTEMROOT", "C:\\Windows")
    assert protocol.child_env()["SYSTEMROOT"] == os.environ["SYSTEMROOT"]

    t0 = time.monotonic()
    out = serve(Session("bakery_300", 1), [PY, "-c", "import time; time.sleep(60)"], time_limit=1.0)
    assert out["reason"] == "time_limit" and time.monotonic() - t0 < 15

    out = serve(Session("bakery_300", 1), [PY, "-m", "adtruth.policies", "even_split"])
    assert out["reason"] == "eof" and out["rejected"] == 0 and out["calls"] > 30
