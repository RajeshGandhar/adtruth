"""Play one episode and write its day-by-day log, or build the data for the replay page.

    python -m adtruth.replay --scenario salon_500 --policy chase_roas --out run.jsonl
    python -m adtruth.replay --build-web          # writes web/data.js

The log is privileged: it holds the truth next to what the platform reported.
"""

from __future__ import annotations

import argparse
import json
import os

from . import console_utf8
from .client import LocalClient
from .oracle import oracle_policy_for
from .policies import BASELINES
from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session
from .world import World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LABELS = {"even_split": "Even split", "chase_roas": "Chase platform ROAS",
          "ts_platform": "Thompson sampling on platform data",
          "ts_holdout": "Thompson sampling with holdout tests", "oracle": "Oracle (sees the truth)"}


def play_log(scenario: str, policy: str, seed_index: int = 0, salt: bytes = PUBLIC_SALT) -> list[str]:
    world = World(SCENARIOS[scenario], episode_seed(salt, scenario, seed_index))
    fn = oracle_policy_for(world)[0] if policy == "oracle" else BASELINES[policy]
    session = Session(world.scenario, world.seed, world=world)
    fn(LocalClient(session))
    ref = Referee(session)
    ref.finish()
    return ref.log_lines()


def web_run(lines: list[str]) -> dict:
    """Shrink a log to the columns the replay page draws."""
    rows = [json.loads(x) for x in lines]
    days = [r for r in rows if "day" in r]
    truth = rows[-1]["truth"]
    camp_ids = sorted({c["id"] for d in days for c in d["campaigns"]})
    per = {cid: {"spend": [], "claimed": [], "budget": []} for cid in camp_ids}
    out = {"spend": [], "claimed_orders": [], "claimed_value": [], "true_orders": [], "true_value": [],
           "orders": [], "no_ads_orders": [], "outside_share": []}
    for d in days:
        by = {c["id"]: c for c in d["campaigns"]}
        imps = sum(c["impressions"] for c in d["campaigns"])
        out["spend"].append(round(sum(c["spend"] for c in d["campaigns"]), 2))
        out["claimed_orders"].append(round(sum(c["claimed"] for c in d["campaigns"]), 2))
        out["claimed_value"].append(round(sum(c["claimed_value"] for c in d["campaigns"]), 2))
        out["true_orders"].append(d["incremental_orders"])
        out["true_value"].append(d["incremental_revenue"])
        out["orders"].append(d["orders"])
        out["no_ads_orders"].append(d["no_ads_orders"])
        out["outside_share"].append(round(sum(c["impressions_outside_market"] for c in d["campaigns"])
                                          / imps, 4) if imps else None)
        for cid in camp_ids:
            c = by.get(cid)
            per[cid]["spend"].append(round(c["spend"], 2) if c else 0)
            per[cid]["claimed"].append(round(c["claimed_value"], 2) if c else 0)
            per[cid]["budget"].append(c["budget"] if c else 0)
    out["campaigns"] = per
    out["totals"] = {k: truth[k] for k in ("spend", "claimed_revenue", "true_incremental_revenue",
                                           "true_incremental_profit", "platform_roas", "true_iroas",
                                           "claimed_conversions", "true_incremental_orders")}
    return out


def build_web(path: str | None = None, seed_index: int = 0) -> str:
    data = {"labels": LABELS, "scenarios": []}
    for key, scn in SCENARIOS.items():
        world = World(scn, episode_seed(PUBLIC_SALT, key, seed_index))
        runs = {}
        for name in LABELS:
            fn = oracle_policy_for(world)[0] if name == "oracle" else BASELINES[name]
            session = Session(scn, world.seed, world=world)
            fn(LocalClient(session))
            ref = Referee(session)
            ref.finish()
            run = web_run(ref.log_lines())
            sim = ref.simulator
            run["campaign_info"] = {c.id: {"audience": c.audience, "optimize": c.optimize} for c in sim.campaigns}
            runs[name] = run
        data["scenarios"].append({
            "key": key, "title": scn.title, "story": scn.story, "daily_budget": scn.daily_budget,
            "margin": scn.margin, "days": scn.days, "tail_days": world.market.tail_days,
            "events": [{"kind": e.kind, "start": e.start, "end": e.end} for e in scn.events],
            "runs": runs})
    path = path or os.path.join(ROOT, "web", "data.js")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("// Written by `python -m adtruth.replay --build-web`. Do not edit by hand.\n")
        f.write("window.ADTRUTH_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
    return path


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="salon_500", choices=list(SCENARIOS))
    ap.add_argument("--policy", default="chase_roas", choices=list(LABELS))
    ap.add_argument("--seed-index", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--build-web", action="store_true")
    a = ap.parse_args(argv)
    console_utf8()
    if a.build_web:
        print("wrote", build_web())
        return
    text = "\n".join(play_log(a.scenario, a.policy, a.seed_index)) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
