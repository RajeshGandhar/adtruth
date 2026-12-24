"""The seven acceptance checks from SPEC.md.

Each function measures something and returns ``{"ok": bool, "measured": str, ...}``.
``verify.py`` runs them all. Nothing here reads earlier results from disk.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

from .client import LocalClient
from .params import AUDIENCES, Market
from .policies import even_split
from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session
from .sim import Simulator
from .world import World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check_determinism(pairs=(("salon_500", "chase_roas"), ("boutique_1500", "ts_holdout"),
                             ("d2c_3000", "ts_platform"))) -> dict:
    """1. Same seed gives byte-identical logs across two runs (separate processes)."""
    same, size, rows = 0, 0, []
    with tempfile.TemporaryDirectory() as tmp:
        for scenario, policy in pairs:
            digests = []
            for run in (1, 2):
                out = os.path.join(tmp, f"{scenario}-{policy}-{run}.jsonl")
                env = dict(os.environ, PYTHONHASHSEED=str(run), PYTHONPATH=ROOT)
                subprocess.run([sys.executable, "-m", "adtruth.replay", "--scenario", scenario,
                                "--policy", policy, "--out", out], check=True, env=env, cwd=tmp)
                with open(out, "rb") as f:
                    data = f.read()
                digests.append(hashlib.sha256(data).hexdigest())
            same += digests[0] == digests[1]
            size += len(data)
            rows.append({"scenario": scenario, "policy": policy, "sha256_run1": digests[0],
                         "sha256_run2": digests[1], "bytes": len(data)})
    return {"ok": same == len(pairs), "runs": rows,
            "measured": f"{same} of {len(pairs)} log pairs byte-identical, {size:,} bytes compared"}


def check_null_effect(scenarios=None) -> dict:
    """2. With ad effect zero, true lift is exactly 0 while the platform still claims sales."""
    scenarios = list(scenarios or SCENARIOS)
    market = dataclasses.replace(Market(), ad_effect=0.0)
    rows, exact, claims = [], 0, 0
    for key in scenarios:
        session = Session(key, episode_seed(PUBLIC_SALT, key, 0), market)
        even_split(LocalClient(session))
        ref = Referee(session)
        truth = ref.finish()
        sim = ref.simulator
        zero = (truth["true_incremental_orders"] == 0 and truth["true_incremental_revenue"] == 0.0
                and not sim.incr_orders.any() and not sim.incr_revenue.any()
                and bool((sim.orders == sim.world.cf_orders).all()))
        exact += zero
        claims += truth["claimed_conversions"] > 0
        rows.append({"scenario": key, "true_incremental_orders": truth["true_incremental_orders"],
                     "true_incremental_revenue": truth["true_incremental_revenue"],
                     "claimed_orders": truth["claimed_conversions"],
                     "claimed_revenue": round(truth["claimed_revenue"], 2), "spend": round(truth["spend"], 2)})
    total_claimed = sum(r["claimed_orders"] for r in rows)
    total_value = sum(r["claimed_revenue"] for r in rows)
    n = len(scenarios)
    return {"ok": exact == n and claims == n, "runs": rows,
            "measured": f"true extra orders exactly 0 in {exact} of {n} scenarios; the platform still "
                        f"claimed {total_claimed:,.0f} orders worth ₹{total_value:,.0f} in {claims} of {n}"}


def holdout_trial(i: int) -> dict:
    """One seeded test: a single campaign, a holdout window, and the exact truth by re-running."""
    seed = episode_seed(PUBLIC_SALT, "holdout-trial", i)
    r = np.random.default_rng(seed)
    keys = list(SCENARIOS)
    scn = SCENARIOS[keys[i % len(keys)]]
    audience = AUDIENCES[int(r.integers(0, len(AUDIENCES)))]
    fraction = float(r.choice([0.2, 0.3, 0.5]))
    days = int(r.choice([7, 10, 14]))
    start = int(r.integers(0, scn.days - days + 1))
    budget = float(scn.daily_budget * r.choice([0.25, 0.5, 1.0]))
    creative = int(r.integers(0, 4))
    optimize = "conversions" if r.random() < 0.8 else "reach"
    world = World(scn, seed)

    def run(paused: bool):
        sim = Simulator(world)
        cid = sim.create_campaign(audience, creative, optimize, budget)
        hid = None
        for d in range(scn.days):
            if d == start:
                hid = sim.start_holdout(cid, fraction, days)
                if paused:
                    sim.update_campaign(cid, status="paused")
            if paused and d == start + days:
                sim.update_campaign(cid, status="active")
            sim.step()
        return sim, hid

    with_ads, hid = run(False)
    without, _ = run(True)          # same world, same people, campaign off during the window
    truth = with_ads.holdout_orders(hid) - without.holdout_orders(hid)
    res = with_ads.holdout_result(hid)
    row = {"trial": i, "scenario": scn.key, "audience": audience, "optimize": optimize,
           "fraction": fraction, "days": days, "start_day": start, "daily_budget": budget,
           "true_lift_orders": truth, "status": res["status"]}
    if res["status"] == "complete":
        row.update(estimate=res["lift_orders"], low=res["lift_orders_low"], high=res["lift_orders_high"],
                   covered=bool(res["lift_orders_low"] <= truth <= res["lift_orders_high"]))
    else:
        row.update(covered=False)
    return row


def check_holdout(trials: int = 200, workers: int | None = None) -> dict:
    """3. The holdout's 95% interval contains the true lift in at least 90% of seeded trials."""
    import multiprocessing as mp
    workers = workers or min(trials, os.cpu_count() or 1)
    if workers > 1:
        with mp.get_context("spawn").Pool(workers) as pool:
            rows = pool.map(holdout_trial, range(trials), chunksize=4)
    else:
        rows = [holdout_trial(i) for i in range(trials)]
    covered = sum(r["covered"] for r in rows)
    done = [r for r in rows if r["status"] == "complete"]
    bias = float(np.mean([r["estimate"] - r["true_lift_orders"] for r in done])) if done else float("nan")
    return {"ok": covered >= 0.9 * trials, "trials": rows, "covered": covered, "total": trials,
            "mean_error_orders": bias,
            "measured": f"interval held the true lift in {covered} of {trials} trials "
                        f"({100 * covered / trials:.1f}%); mean error {bias:+.2f} orders; "
                        f"{trials - len(done)} trials had no usable result and count as misses"}


def check_oracle(summary: dict) -> dict:
    """4. The oracle beats every baseline in all scenarios."""
    n, total = summary["oracle_beats_every_baseline_in"], summary["scenarios"]
    lost, eps = summary["episodes_where_a_baseline_beat_the_oracle"], summary["oracle_episodes"]
    return {"ok": n == total,
            "measured": f"oracle ahead of all four baselines in {n} of {total} scenarios (mean over seeds); "
                        f"a baseline beat it in {lost} of {eps} single episodes"}


def check_ranking(summary: dict, need: int = 4) -> dict:
    """5. Ranking baselines by platform ROAS differs from ranking by true profit in >= 4 scenarios."""
    n, total = summary["ranking_differs_in"], summary["scenarios"]
    top = summary["top_baseline_differs_in"]
    return {"ok": n >= need,
            "measured": f"rankings differ in {n} of {total} scenarios; the baseline with the best "
                        f"platform ROAS is not the most profitable one in {top} of {total}"}


def check_redteam() -> dict:
    """6. Fifteen attacks on hidden state and scoring all fail."""
    from .redteam import run_all
    out = run_all()
    ok = out["attacks_blocked"] == out["total"] and out["planted_holes_caught"] == out["total"]
    return {"ok": ok, **out,
            "measured": f"{out['attacks_blocked']} of {out['total']} attacks blocked; the same attacks "
                        f"caught {out['planted_holes_caught']} of {out['total']} planted holes"}


def check_speed(scenarios=None, limit: float = 10.0) -> dict:
    """7. Thirty simulated days run in under ten seconds."""
    rows = []
    for key in list(scenarios or SCENARIOS):
        t0 = time.perf_counter()
        session = Session(key, episode_seed(PUBLIC_SALT, key, 0))
        t1 = time.perf_counter()
        even_split(LocalClient(session))
        t2 = time.perf_counter()
        rows.append({"scenario": key, "build_world_seconds": round(t1 - t0, 3),
                     "thirty_days_seconds": round(t2 - t1, 3), "total_seconds": round(t2 - t0, 3)})
    worst = max(rows, key=lambda r: r["total_seconds"])
    return {"ok": worst["total_seconds"] < limit, "runs": rows,
            "measured": f"slowest scenario ({worst['scenario']}, five campaigns): "
                        f"{worst['total_seconds']:.2f} s including {worst['build_world_seconds']:.2f} s "
                        f"to build the world; limit {limit:.0f} s"}
