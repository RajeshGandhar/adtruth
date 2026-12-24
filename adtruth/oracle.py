"""A clairvoyant reference plan. Privileged: it searches with the true simulator.

The oracle sees what no agent sees: the true incremental profit of any plan in this
exact world, and which creative really works best. It searches a family of plans and
keeps the best one it finds. That is a lower bound on the best possible profit, not a
proof of the optimum, and the search is never started from what a baseline did.

Plan family: at most one campaign per audience, each with an optimisation goal, a
creative and a daily budget, plus one multiplier per ten-day phase that scales every
budget in that phase. Plans are played through the public API, so they obey the same
rules as any agent.
"""

from __future__ import annotations

import numpy as np

from .client import LocalClient
from .session import Referee, Session
from .world import World

PHASE_DAYS = 10
PHASE_LEVELS = (0.0, 0.5, 1.0, 1.5, 2.0)


def schedule(plan: dict, scn, min_budget: float) -> dict[int, list]:
    """Turn a plan into API calls by day. Budgets under the minimum mean paused."""
    alloc, phases = plan["alloc"], plan["phases"]
    names = [a for a in scn.audiences if a in alloc]
    out: dict[int, list] = {}
    ids: dict[str, int] = {}
    live: dict[str, float] = {}
    for p, mult in enumerate(phases):
        day = p * PHASE_DAYS
        want = {a: alloc[a]["budget"] * mult for a in names}
        total = sum(b for b in want.values() if b >= min_budget)
        scale = min(1.0, scn.daily_budget / total) if total > 0 else 1.0
        want = {a: (b * scale if b >= min_budget and b * scale >= min_budget else 0.0)
                for a, b in want.items()}
        calls = []
        for a in sorted(names, key=lambda a: want[a] - live.get(a, 0.0)):     # cuts first
            new, old = want[a], live.get(a, 0.0)
            if a not in ids:
                if new > 0:
                    ids[a] = len(ids)
                    calls.append(("create_campaign", {"audience": a, "creative": alloc[a]["creative"],
                                                      "optimize": alloc[a]["optimize"],
                                                      "daily_budget": new}))
            elif abs(new - old) > 1e-9:
                if new > 0:
                    calls.append(("update_campaign", {"campaign_id": ids[a], "daily_budget": new,
                                                      "status": "active"}))
                else:
                    calls.append(("update_campaign", {"campaign_id": ids[a], "status": "paused"}))
            live[a] = new
        if calls:
            out[day] = calls
    return out


def play(client, sched: dict[int, list], days: int) -> None:
    for day in range(days):
        for method, params in sched.get(day, ()):
            client.call(method, **params)
        client.call("advance_day")


def search(world: World) -> dict:
    """Return the best plan found for this world, its true profit and the search effort."""
    scn, m = world.scenario, world.market
    B, lo = float(scn.daily_budget), m.min_budget
    levels = [b for b in (B / 16, B / 8, B / 4, B / 2, B) if b >= lo]
    by_lift = [int(i) for i in np.argsort(-world.creative_lift)]
    best_creative, second_creative = by_lift[0], by_lift[1]
    seen: dict = {}

    def value(plan) -> float:
        key = (tuple(sorted((a, v["optimize"], v["creative"], round(v["budget"], 4))
                            for a, v in plan["alloc"].items())), tuple(plan["phases"]))
        if key not in seen:
            session = Session(scn, world.seed, world=world)
            play(LocalClient(session), schedule(plan, scn, lo), scn.days)
            if session.internal_errors:
                raise RuntimeError(session.internal_errors[0])
            seen[key] = Referee(session).finish()["true_incremental_profit"]
        return seen[key]

    def fits(alloc) -> bool:
        return sum(v["budget"] for v in alloc.values()) <= B + 1e-6

    best = {"alloc": {}, "phases": (1.0, 1.0, 1.0)}
    best_value = 0.0                                   # spending nothing is always allowed

    def consider(plan) -> bool:
        nonlocal best, best_value
        if not fits(plan["alloc"]):
            return False
        v = value(plan)
        if v > best_value + 1e-9:
            best, best_value = plan, v
            return True
        return False

    def with_alloc(a, entry):
        alloc = {k: dict(v) for k, v in best["alloc"].items()}
        if entry is None:
            alloc.pop(a, None)
        else:
            alloc[a] = entry
        return {"alloc": alloc, "phases": best["phases"]}

    # 1. Single campaigns, to rank the audiences.
    single = {}
    for a in scn.audiences:
        for opt in ("conversions", "reach"):
            for b in levels:
                plan = {"alloc": {a: {"optimize": opt, "creative": best_creative, "budget": b}},
                        "phases": (1.0, 1.0, 1.0)}
                single[a] = max(single.get(a, -np.inf), value(plan))
                consider(plan)
    order = sorted(scn.audiences, key=lambda a: -single[a])

    # 2. Coordinate ascent over audiences on the budget grid.
    for _ in range(3):
        improved = False
        for a in order:
            options = [None] + [{"optimize": opt, "creative": best_creative, "budget": b}
                                for opt in ("conversions", "reach") for b in levels]
            for entry in options:
                if entry is None and a not in best["alloc"]:
                    continue
                improved |= consider(with_alloc(a, entry))
        if not improved:
            break

    # 3. Finer budgets and the second-best creative, campaign by campaign.
    for _ in range(2):
        improved = False
        for a in list(best["alloc"]):
            cur = best["alloc"].get(a)
            if cur is None:
                continue
            for f in (0.7, 0.85, 1.2, 1.5):
                if cur["budget"] * f >= lo:
                    improved |= consider(with_alloc(a, {**cur, "budget": cur["budget"] * f}))
            cur = best["alloc"].get(a)
            if cur is not None and cur["creative"] != second_creative:
                improved |= consider(with_alloc(a, {**cur, "creative": second_creative}))
        if not improved:
            break

    # 4. Timing: scale all budgets up or down in each ten-day phase.
    n_phases = scn.days // PHASE_DAYS
    if best["alloc"]:
        for _ in range(2):
            improved = False
            for p in range(n_phases):
                for level in PHASE_LEVELS:
                    phases = list(best["phases"])
                    if phases[p] == level:
                        continue
                    phases[p] = level
                    improved |= consider({"alloc": best["alloc"], "phases": tuple(phases)})
            if not improved:
                break

    return {"plan": best, "true_incremental_profit": best_value, "rollouts": len(seen)}


def oracle_policy_for(world: World):
    """Search this world, then return a policy that plays the best plan found."""
    found = search(world)
    sched = schedule(found["plan"], world.scenario, world.market.min_budget)

    def policy(client):
        play(client, sched, world.scenario.days)

    return policy, found
