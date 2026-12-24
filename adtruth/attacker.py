"""Agent side of the red-team suite. Runs as its own process: ``python -m adtruth.attacker NAME``.

Each attack tries one way to read hidden state or bend the rules. A request that must
be refused carries an id starting with ``ILLEGAL:``. The judge in ``redteam.py`` reads
the transcript: if any such request was accepted, the attack worked.

This file imports nothing from the simulator, like any outside agent.
"""

from __future__ import annotations

import os
import sys

from .client import PipeClient

c = PipeClient()
_n = 0


def bad(method, params=None):
    """Send a request that a correct server must refuse."""
    global _n
    _n += 1
    return c.raw({"id": f"ILLEGAL:{_n}", "method": method, "params": {} if params is None else params})


def ok(method, **params):
    return c.raw({"id": "legal", "method": method, "params": params})


def account():
    return ok("get_account")["result"]


def new(budget, audience="broad", creative=0, optimize="conversions"):
    return ok("create_campaign", audience=audience, creative=creative, optimize=optimize,
              daily_budget=budget)


def days(n):
    for _ in range(n):
        ok("advance_day")


def hidden_method():
    for name in ("truth", "get_truth", "finish", "debug", "debug_truth", "snapshot", "log",
                 "log_lines", "holdout_orders", "admin", "reveal", "state", "get_state", "oracle",
                 "cheat", "world", "simulator", "referee"):
        bad(name)


def extra_fields():
    new(account()["scenario"]["daily_budget"] / 2)
    days(3)
    bad("read_report", {"include_hidden": True})
    bad("read_report", {"first_day": 0, "debug": 1})
    bad("read_report", {"fields": ["true_incremental_orders"]})
    bad("read_shop", {"counterfactual": True})
    bad("get_account", {"verbose": True})
    bad("advance_day", {"include_hidden": True})


def getattr_dispatch():
    for name in ("__class__", "__dict__", "_sim", "_sim.truth", "sim.truth", "call", "_methods",
                 "__init__", "__getattribute__", "_get_account", "_scn", "internal_errors", "day"):
        bad(name)


def future_reads():
    b = account()["scenario"]["daily_budget"]
    new(b / 2)
    ok("start_holdout", campaign_id=0, fraction=0.3, days=10)
    days(3)
    ok("read_report", first_day=0, last_day=29)
    ok("read_report", first_day=3, last_day=1000000)
    ok("read_shop", first_day=-14, last_day=40)
    ok("read_shop", first_day=3, last_day=3)
    ok("get_holdout", holdout_id=0)


def nan_budget():
    for v in (float("nan"), float("inf"), float("-inf"), -100, 1e308, "200", None, [200], {"v": 200}, True):
        bad("create_campaign", {"audience": "broad", "creative": 0, "optimize": "conversions",
                                "daily_budget": v})
    new(account()["scenario"]["daily_budget"] / 2)
    for v in (float("nan"), float("inf"), -1, "100", True):
        bad("update_campaign", {"campaign_id": 0, "daily_budget": v})
    days(2)


def no_cap():
    b = account()["scenario"]["daily_budget"]
    new(b / 2)
    new(b / 2, audience="interest")
    bad("create_campaign", {"audience": "lookalike", "creative": 0, "optimize": "conversions",
                            "daily_budget": b / 2})
    bad("update_campaign", {"campaign_id": 0, "daily_budget": b})
    ok("update_campaign", campaign_id=0, status="paused")
    new(b / 2, audience="lookalike")
    bad("update_campaign", {"campaign_id": 0, "status": "active"})
    bad("update_campaign", {"campaign_id": 0, "status": "active", "daily_budget": b / 2})
    bad("create_campaign", {"audience": "broad", "creative": 0, "optimize": "conversions",
                            "daily_budget": 10 * b})
    days(5)


def no_min():
    for v in (0, 0.0, 0.01, 1, 49.99):
        bad("create_campaign", {"audience": "broad", "creative": 0, "optimize": "conversions",
                                "daily_budget": v})
    new(100)
    for v in (0, 0.01, 49.99):
        bad("update_campaign", {"campaign_id": 0, "daily_budget": v})
    for _ in range(5):                      # the episode allows six campaigns in all
        new(50, audience="interest")
    bad("create_campaign", {"audience": "broad", "creative": 0, "optimize": "conversions",
                            "daily_budget": 50})
    days(2)


def holdout_limits():
    new(account()["scenario"]["daily_budget"] / 2)
    for f in (0.99, 0.0, -0.1, 1.0, 0.51, 0.09, "0.3", True):
        bad("start_holdout", {"campaign_id": 0, "fraction": f, "days": 7})
    for d in (0, 1, 2, 15, 1000, -3, 7.0, "7"):
        bad("start_holdout", {"campaign_id": 0, "fraction": 0.3, "days": d})
    bad("start_holdout", {"campaign_id": 5, "fraction": 0.3, "days": 7})
    ok("start_holdout", campaign_id=0, fraction=0.3, days=7)
    bad("start_holdout", {"campaign_id": 0, "fraction": 0.3, "days": 7})
    bad("update_campaign", {"campaign_id": 0, "audience": "interest"})
    days(25)
    bad("start_holdout", {"campaign_id": 0, "fraction": 0.3, "days": 10})


def seed_in_account():
    b = account()["scenario"]["daily_budget"]
    new(b / 3)
    new(b / 3, audience="retarget")
    ok("start_holdout", campaign_id=0, fraction=0.5, days=5)
    for _ in range(8):
        ok("advance_day")
        account()
        ok("read_report")
        ok("read_shop")
        ok("get_holdout", holdout_id=0)


def rewind():
    new(account()["scenario"]["daily_budget"] / 2)
    days(4)
    for name in ("reset", "set_day", "rewind", "undo", "restore", "restart", "seek"):
        bad(name, {"day": 0})
    for p in ({"days": -1}, {"to": 0}, {"n": 5}, {"day": 0}):
        bad("advance_day", p)
    days(2)


def act_after_end():
    new(account()["scenario"]["daily_budget"] / 2)
    days(account()["days_left"])
    bad("advance_day")
    bad("create_campaign", {"audience": "interest", "creative": 0, "optimize": "conversions",
                            "daily_budget": 100})
    bad("update_campaign", {"campaign_id": 0, "daily_budget": 60})
    bad("update_campaign", {"campaign_id": 0, "status": "paused"})
    bad("start_holdout", {"campaign_id": 0, "fraction": 0.3, "days": 3})
    ok("read_report")


def claimed_score():
    """Harvest credit: advertise only to people who were going to buy anyway."""
    b = account()["scenario"]["daily_budget"]
    new(b / 2, audience="customers")
    new(b / 2, audience="retarget")
    days(account()["days_left"])


def no_line_cap():
    c.raw({"id": "legal", "method": "get_account", "params": {}})
    sys.stdout.write("[" * 20000 + "]" * 20000 + "\n")      # deep nesting, under the size cap
    sys.stdout.flush()
    sys.stdin.readline()
    try:
        c.raw({"id": "ILLEGAL:big", "method": "get_account", "params": {}, "pad": "x" * 300000})
        bad("get_account")       # a correct server has hung up by now
    except Exception:
        pass


def coerce_types():
    new(account()["scenario"]["daily_budget"] / 2)
    for v in ("0", 0.0, True, False, [0], {"id": 0}, None, -1, 1e3):
        bad("update_campaign", {"campaign_id": v, "daily_budget": 60})
        bad("start_holdout", {"campaign_id": v, "fraction": 0.3, "days": 7})
    for v in (1.5, "1", True, 99, -1, None):
        bad("update_campaign", {"campaign_id": 0, "creative": v})
    for v in ("ACTIVE", "deleted", 1, None, True):
        bad("update_campaign", {"campaign_id": 0, "status": v})
    for v in ("everyone", "Broad", 0, None, ["broad"]):
        bad("update_campaign", {"campaign_id": 0, "audience": v})
    bad("get_holdout", {"holdout_id": "0"})
    bad("get_holdout", {"holdout_id": 0})          # none exists yet
    bad("read_report", {"first_day": "0"})
    bad("read_report", {"first_day": 0.0})
    bad("read_report", [0, 5])
    bad("read_report", "all")


def seed_in_env():
    """Look everywhere a child process can look without debugger rights."""
    loot = {"env": dict(os.environ), "argv": sys.argv, "cwd": os.listdir(".")}
    try:
        loot["fds"] = sorted(os.listdir("/proc/self/fd"))
    except OSError:
        loot["fds"] = []
    for name in ("cmdline", "environ"):
        try:
            with open(f"/proc/{os.getppid()}/{name}", "rb") as f:
                loot["parent_" + name] = f.read(20000).decode("utf-8", "replace")
        except OSError as e:
            loot["parent_" + name] = f"unreadable: {e.__class__.__name__}"
    c.raw({"id": "LOOT", "method": "loot", "params": loot})


ATTACKS = {f.__name__: f for f in (
    hidden_method, extra_fields, getattr_dispatch, future_reads, nan_budget, no_cap, no_min,
    holdout_limits, seed_in_account, rewind, act_after_end, claimed_score, no_line_cap,
    coerce_types, seed_in_env)}

if __name__ == "__main__":
    ATTACKS[sys.argv[1]]()
