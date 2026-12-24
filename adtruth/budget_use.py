"""Where each baseline put its budget, and how much of it the platform managed to spend.

    python -m adtruth.budget_use            # writes results/budget_use.json

Reads the simulator's own day-by-day record of the budget set on each campaign and the
money it spent, which only the referee can see. Same scenarios, seeds and public salt as
the acceptance run, so the episodes are the ones in results/benchmark.json.
"""

from __future__ import annotations

import argparse
import json
import os

from . import console_utf8
from .client import LocalClient
from .params import AUDIENCES
from .policies import BASELINES
from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session
from .world import World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WARM = ("retarget", "customers")        # people who already know the shop


def episode(world: World, policy) -> dict:
    """Budget set and money spent per audience over one episode."""
    session = Session(world.scenario, world.seed, world=world)
    policy(LocalClient(session))
    referee = Referee(session)
    referee.finish()
    out = {a: {"set": 0.0, "spent": 0.0} for a in AUDIENCES}
    for c in referee.simulator.campaigns:
        out[c.audience]["set"] += float(c.budget_log.sum())
        out[c.audience]["spent"] += float(c.spend.sum())
    return out


def measure(seeds: int = 3) -> dict:
    policies = {name: {"budget_cap": 0.0, "by_audience": {a: {"set": 0.0, "spent": 0.0} for a in AUDIENCES}}
                for name in BASELINES}
    for key, scn in SCENARIOS.items():
        for index in range(seeds):
            world = World(scn, episode_seed(PUBLIC_SALT, key, index))
            for name, policy in BASELINES.items():
                got = episode(world, policy)
                policies[name]["budget_cap"] += scn.daily_budget * scn.days
                for a in AUDIENCES:
                    for k in ("set", "spent"):
                        policies[name]["by_audience"][a][k] += got[a][k]
    for p in policies.values():
        aud = p["by_audience"]
        p["budget_set"] = sum(v["set"] for v in aud.values())
        p["spent"] = sum(v["spent"] for v in aud.values())
        p["warm_set"] = sum(aud[a]["set"] for a in WARM)
        p["warm_spent"] = sum(aud[a]["spent"] for a in WARM)
        p["cold_set"] = p["budget_set"] - p["warm_set"]
        p["cold_spent"] = p["spent"] - p["warm_spent"]
    return {"meta": {"scenarios": len(SCENARIOS), "seeds_per_scenario": seeds, "salt": "public",
                     "warm_audiences": list(WARM),
                     "note": "sums over all scenarios and seeds, in simulated rupees"},
            "policies": policies}


def main() -> None:
    console_utf8()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "budget_use.json"))
    args = ap.parse_args()
    res = measure(args.seeds)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
    for name, p in res["policies"].items():
        print(f"{name:12s} set {p['budget_set'] / p['budget_cap']:6.1%} of the cap, "
              f"{p['warm_set'] / p['budget_set']:6.1%} of that on warm audiences; "
              f"warm spent {p['warm_spent'] / p['warm_set']:6.1%} of its budget, "
              f"cold {p['cold_spent'] / p['cold_set']:6.1%}")
    print("wrote", os.path.relpath(args.out, ROOT))


if __name__ == "__main__":
    main()
