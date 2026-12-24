"""Describe the simulated ad market with single test campaigns. Not a benchmark result.

    python -m adtruth.describe

For every scenario and three seeds it runs one campaign at a time: a conversion campaign
per audience on a third of the daily budget, and a reach campaign on the broad audience.
It records what an advertiser would see (cost per 1,000 impressions, click rate, platform
ROAS) next to what only the simulator knows (true incremental ROAS, share of impressions
shown to people outside the shop's market). Writes results/market_description.json.

These are the outputs the mechanism numbers in params.py were set against (DECISIONS.md,
decision 2). No policy, oracle or acceptance check is involved.
"""

from __future__ import annotations

import json
import os

import numpy as np

from . import console_utf8
from .params import AUDIENCES
from .scenarios import SCENARIOS
from .sim import Simulator
from .world import World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDS = (11, 12, 13)
PROSPECTING = ("broad", "interest", "lookalike")


def one_campaign(world: World, audience: str, optimize: str, budget: float) -> dict:
    sim = Simulator(world)
    creative = int(np.argsort(world.creative_lift)[2])      # a good creative, not the best one
    sim.create_campaign(audience, creative, optimize, budget)
    truth = sim.finish()
    c = sim.campaigns[0]
    return {"spend": truth["spend"], "impressions": int(c.imps.sum()), "clicks": int(c.clicks.sum()),
            "outside": int(c.imps_out.sum()), "claimed": truth["claimed_revenue"],
            "true": truth["true_incremental_revenue"]}


def describe() -> dict:
    cells = []
    for key, scn in SCENARIOS.items():
        plans = [(a, "conversions") for a in AUDIENCES] + [("broad", "reach")]
        for audience, optimize in plans:
            runs = [one_campaign(World(scn, s), audience, optimize, scn.daily_budget / 3) for s in SEEDS]
            tot = {k: sum(r[k] for r in runs) for k in runs[0]}
            imps, spend = max(tot["impressions"], 1), tot["spend"]
            cells.append({
                "scenario": key, "audience": audience, "optimize": optimize,
                "budget_spent_share": round(spend / (len(SEEDS) * scn.days * scn.daily_budget / 3), 4),
                "cpm": round(1000 * spend / imps, 2),
                "click_rate": round(tot["clicks"] / imps, 5),
                "outside_market_share": round(tot["outside"] / imps, 4),
                "platform_roas": round(tot["claimed"] / spend, 3) if spend > 0 else None,
                "true_iroas": round(tot["true"] / spend, 3) if spend > 0 else None})

    def span(field, keep):
        vals = [c[field] for c in cells if keep(c) and c[field] is not None]
        return [min(vals), max(vals)]

    conv = lambda c: c["optimize"] == "conversions"                                   # noqa: E731
    ranges = {
        "cpm_conversion_campaigns": span("cpm", conv),
        "cpm_reach_campaigns": span("cpm", lambda c: c["optimize"] == "reach"),
        "click_rate_conversion_campaigns": span("click_rate", conv),
        "platform_roas_prospecting": span("platform_roas", lambda c: conv(c) and c["audience"] in PROSPECTING),
        "platform_roas_retargeting": span("platform_roas", lambda c: conv(c) and c["audience"] == "retarget"),
        "platform_roas_customers": span("platform_roas", lambda c: conv(c) and c["audience"] == "customers"),
        "true_iroas_prospecting": span("true_iroas", lambda c: conv(c) and c["audience"] in PROSPECTING),
        "true_iroas_retargeting": span("true_iroas", lambda c: conv(c) and c["audience"] == "retarget"),
        "true_iroas_customers": span("true_iroas", lambda c: conv(c) and c["audience"] == "customers"),
        "outside_market_share_broad_conversion": span("outside_market_share",
                                                      lambda c: conv(c) and c["audience"] == "broad"),
    }
    return {"what": "single test campaigns on a third of the daily budget, pooled over the seeds; "
                    "ranges are across the 12 scenarios",
            "seeds": list(SEEDS), "ranges": ranges, "cells": cells}


def main() -> None:
    console_utf8()
    out = describe()
    path = os.path.join(ROOT, "results", "market_description.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)
    for k, (lo, hi) in out["ranges"].items():
        print(f"{k:40s} {lo:>10} to {hi}")
    print("wrote", path)


if __name__ == "__main__":
    main()
