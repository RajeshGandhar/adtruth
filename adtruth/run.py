"""Score an agent that runs as its own process.

    python -m adtruth.run --agent "python examples/minimal_agent.py"
    python -m adtruth.run --agent "python -m adtruth.policies chase_roas" --scenarios salon_500 gym_2000
    python -m adtruth.run --agent "node my_agent.js" --salt-file private.salt --oracle --out results/my_agent.json

The agent is started once per episode in an empty folder with a clean environment. It
writes one JSON request per line to stdout and reads one JSON reply per line from stdin
(README, "Bring your own agent"). The score uses the hidden truth, which stays in this
process.

With the default public salt anyone can rebuild the truth from the code. To test an
agent you do not trust, pass --salt-file with a secret it has never seen.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import tempfile

from . import console_utf8
from .oracle import oracle_policy_for
from .protocol import serve
from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session
from .world import World

KEEP = ("spend", "claimed_revenue", "platform_roas", "true_incremental_orders", "true_incremental_revenue",
        "true_iroas", "true_incremental_profit", "credit_gap_revenue")


def split_command(text: str, posix: bool) -> list[str]:
    """Split a command line. Windows paths keep their backslashes."""
    cmd = shlex.split(text, posix=posix)
    if not posix:        # this mode leaves the quotes on a quoted argument
        cmd = [c[1:-1] if len(c) >= 2 and c[0] == c[-1] and c[0] in "\"'" else c for c in cmd]
    return cmd


def agent_command(text: str) -> list[str]:
    """Split the command. ``python`` means this interpreter; files are made absolute."""
    cmd = split_command(text, posix=os.name != "nt")
    if not cmd:
        raise SystemExit("--agent is empty")
    if cmd[0] in ("python", "python3"):
        cmd[0] = sys.executable
    return [os.path.abspath(c) if i and os.path.isfile(c) else c for i, c in enumerate(cmd)]


def run_episode(cmd: list[str], scenario: str, index: int, salt: bytes = PUBLIC_SALT, *,
                time_limit: float = 120.0, max_calls: int = 5000, pass_env=(), with_oracle: bool = False,
                stderr_path: str | None = None) -> dict:
    world = World(SCENARIOS[scenario], episode_seed(salt, scenario, index))
    session = Session(world.scenario, world.seed, world=world)
    outcome = serve(session, cmd, max_calls=max_calls, time_limit=time_limit, pass_env=pass_env,
                    stderr_path=stderr_path)
    agent_days = session.day
    truth = Referee(session).finish()         # days the agent did not play run with its last settings
    row = {"scenario": scenario, "seed_index": index, "agent_days": agent_days,
           "finished": agent_days >= world.scenario.days, "ended": outcome["reason"],
           "calls": outcome["calls"], "rejected_calls": outcome["rejected"], "seconds": outcome["seconds"],
           **{k: truth[k] for k in KEEP}}
    if with_oracle:
        best = oracle_policy_for(world)[1]["true_incremental_profit"]
        row["oracle_profit"] = best
        row["regret"] = best - row["true_incremental_profit"]
    return row


def rupees(x: float) -> str:
    return ("-" if x < 0 else "") + "₹" + f"{abs(x):,.0f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--agent", required=True, help='command that starts the agent, for example "python my_agent.py"')
    ap.add_argument("--scenarios", nargs="*", default=None, help="default: all twelve")
    ap.add_argument("--seeds", type=int, default=1, help="episodes per scenario")
    ap.add_argument("--salt-file", default=None, help="file holding a private salt; default is the public salt")
    ap.add_argument("--oracle", action="store_true", help="also search for the best plan in hindsight (slow)")
    ap.add_argument("--time-limit", type=float, default=120.0, help="seconds per episode")
    ap.add_argument("--max-calls", type=int, default=5000, help="requests per episode")
    ap.add_argument("--pass-env", nargs="*", default=[], help="environment variables the agent may see")
    ap.add_argument("--out", default=None, help="write every episode to this JSON file")
    a = ap.parse_args(argv)
    console_utf8()
    cmd = agent_command(a.agent)
    keys = a.scenarios or list(SCENARIOS)
    unknown = [k for k in keys if k not in SCENARIOS]
    if unknown:
        raise SystemExit(f"unknown scenario: {', '.join(unknown)}. Choose from: {', '.join(SCENARIOS)}")
    if a.salt_file:
        with open(a.salt_file, "rb") as f:
            salt = f.read().strip()
    else:
        salt = PUBLIC_SALT
        print("Using the public seeds. Fine for your own agent; use --salt-file for one you do not trust.")

    rows = []
    head = f"{'scenario':18s} {'true profit':>12s} {'platform ROAS':>14s} {'true ROAS':>10s} {'credit gap':>12s}"
    print(head + (f" {'regret':>10s}" if a.oracle else ""))
    for key in keys:
        cell = []
        for i in range(a.seeds):
            fd, err_path = tempfile.mkstemp(prefix="adtruth-agent-", suffix=".log")
            os.close(fd)
            try:
                row = run_episode(cmd, key, i, salt, time_limit=a.time_limit, max_calls=a.max_calls,
                                  pass_env=a.pass_env, with_oracle=a.oracle, stderr_path=err_path)
                if not row["finished"]:
                    with open(err_path, encoding="utf-8", errors="replace") as f:
                        tail = f.read().strip().splitlines()[-8:]
                    print(f"  {key} seed {i}: the agent stopped on day {row['agent_days']} ({row['ended']}). "
                          "The remaining days ran with its last settings.")
                    for line in tail:
                        print("    agent stderr: " + line)
            finally:
                try:
                    os.remove(err_path)
                except OSError:
                    pass
            cell.append(row)
        rows.extend(cell)
        spend = sum(r["spend"] for r in cell)
        line = (f"{key:18s} {rupees(sum(r['true_incremental_profit'] for r in cell) / len(cell)):>12s} "
                f"{(sum(r['claimed_revenue'] for r in cell) / spend if spend else 0):>14.2f} "
                f"{(sum(r['true_incremental_revenue'] for r in cell) / spend if spend else 0):>10.2f} "
                f"{rupees(sum(r['credit_gap_revenue'] for r in cell) / len(cell)):>12s}")
        if a.oracle:
            line += f" {rupees(sum(r['regret'] for r in cell) / len(cell)):>10s}"
        print(line, flush=True)

    n = a.seeds
    total = sum(r["true_incremental_profit"] for r in rows) / n
    spend = sum(r["spend"] for r in rows)
    print(f"\nTrue incremental profit over {len(keys)} scenario(s), mean of {n} seed(s) each: {rupees(total)}")
    if spend:
        print(f"The platform reported ₹{sum(r['claimed_revenue'] for r in rows) / spend:.2f} of sales per ₹1 spent. "
              f"The ads caused ₹{sum(r['true_incremental_revenue'] for r in rows) / spend:.2f}.")
    if a.oracle:
        print(f"Regret against the hindsight oracle: {rupees(sum(r['regret'] for r in rows) / n)}")
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"agent": a.agent, "salt": "public" if not a.salt_file else "private",
                       "seeds_per_scenario": n, "episodes": rows}, f, indent=1)
        print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
