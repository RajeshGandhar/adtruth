"""Run every policy on every scenario and write the results.

    python -m adtruth.evaluate                 # 12 scenarios, 3 seeds, public salt
    python -m adtruth.evaluate --seeds 5 --out results/benchmark.json
    python -m adtruth.evaluate --no-oracle --check results/benchmark.json
                                               # writes nothing: do the published episodes
                                               # come out the same on this machine?

Scores use the truth, which only this trusted harness can read.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import statistics
import time

from . import console_utf8
from .client import LocalClient
from .oracle import oracle_policy_for, play as oracle_play, schedule as oracle_schedule
from .policies import BASELINES
from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session
from .world import World

KEEP = ("spend", "claimed_conversions", "claimed_revenue", "platform_roas", "true_incremental_orders",
        "true_incremental_revenue", "true_iroas", "true_incremental_profit", "credit_gap_revenue",
        "organic_orders", "total_orders")


def run_policy(world: World, policy) -> dict:
    session = Session(world.scenario, world.seed, world=world)
    policy(LocalClient(session))
    truth = Referee(session).finish()
    if session.internal_errors:
        raise RuntimeError(session.internal_errors[0])
    return {k: truth[k] for k in KEEP}


def run_cell(args) -> list[dict]:
    """All policies on one scenario and one seed, sharing one world."""
    key, index, salt, with_oracle = args
    world = World(SCENARIOS[key], episode_seed(salt, key, index))
    rows = []
    for name, policy in BASELINES.items():
        rows.append({"scenario": key, "seed_index": index, "policy": name, **run_policy(world, policy)})
    if with_oracle:
        policy, found = oracle_policy_for(world)
        row = {"scenario": key, "seed_index": index, "policy": "oracle", **run_policy(world, policy)}
        if abs(row["true_incremental_profit"] - found["true_incremental_profit"]) > 1e-6:
            raise RuntimeError("the oracle's replayed plan does not match its search value")
        row["oracle_rollouts"] = found["rollouts"]
        row["oracle_plan"] = found["plan"]
        rows.append(row)
    return rows


def run_transfer(args) -> dict:
    """Play a plan the oracle found on one seed in a world built from another seed."""
    key, index, salt, plan, from_index = args
    world = World(SCENARIOS[key], episode_seed(salt, key, index))
    sched = oracle_schedule(plan, world.scenario, world.market.min_budget)
    row = run_policy(world, lambda client: oracle_play(client, sched, world.scenario.days))
    return {"scenario": key, "seed_index": index, "policy": "oracle_plan_other_seed",
            "plan_from_seed_index": from_index, **row}


def _rank(values: dict) -> list[str]:
    return [k for k, _ in sorted(values.items(), key=lambda kv: (-kv[1], kv[0]))]


def summarize(episodes: list[dict]) -> dict:
    scenarios = sorted({e["scenario"] for e in episodes}, key=list(SCENARIOS).index)
    policies = [p for p in (*BASELINES, "oracle", "oracle_plan_other_seed")
                if any(e["policy"] == p for e in episodes)]
    by_scenario, oracle_wins, rank_diff, top_diff = {}, [], [], []
    for key in scenarios:
        cell = {}
        for p in policies:
            rows = [e for e in episodes if e["scenario"] == key and e["policy"] == p]
            spend = sum(r["spend"] for r in rows)
            profits = [r["true_incremental_profit"] for r in rows]
            cell[p] = {
                "episodes": len(rows),
                "profit_mean": statistics.fmean(profits),
                "profit_sd": statistics.stdev(profits) if len(profits) > 1 else 0.0,
                "spend_mean": spend / len(rows),
                "platform_roas": sum(r["claimed_revenue"] for r in rows) / spend if spend > 0 else None,
                "true_iroas": sum(r["true_incremental_revenue"] for r in rows) / spend if spend > 0 else None,
                "claimed_revenue_mean": statistics.fmean(r["claimed_revenue"] for r in rows),
                "true_revenue_mean": statistics.fmean(r["true_incremental_revenue"] for r in rows),
                "credit_gap_revenue_mean": statistics.fmean(r["credit_gap_revenue"] for r in rows),
            }
        base = [p for p in policies if p in BASELINES]
        if "oracle" in cell:
            for p in base:
                cell[p]["regret_mean"] = cell["oracle"]["profit_mean"] - cell[p]["profit_mean"]
            oracle_wins.append(all(cell["oracle"]["profit_mean"] > cell[p]["profit_mean"] for p in base))
        by_roas = _rank({p: cell[p]["platform_roas"] or 0.0 for p in base})
        by_profit = _rank({p: cell[p]["profit_mean"] for p in base})
        cell["_ranking"] = {"by_platform_roas": by_roas, "by_true_profit": by_profit,
                            "differs": by_roas != by_profit, "top_differs": by_roas[0] != by_profit[0]}
        rank_diff.append(by_roas != by_profit)
        top_diff.append(by_roas[0] != by_profit[0])
        by_scenario[key] = cell
    out = {"by_scenario": by_scenario,
           "scenarios": len(scenarios),
           "ranking_differs_in": sum(rank_diff),
           "top_baseline_differs_in": sum(top_diff)}
    if oracle_wins:
        out["oracle_beats_every_baseline_in"] = sum(oracle_wins)
        pairs = [(e["scenario"], e["seed_index"]) for e in episodes if e["policy"] == "oracle"]
        lost = 0
        for key, idx in pairs:
            cellrows = {e["policy"]: e["true_incremental_profit"] for e in episodes
                        if e["scenario"] == key and e["seed_index"] == idx}
            lost += any(cellrows[p] > cellrows["oracle"] for p in base)
        out["episodes_where_a_baseline_beat_the_oracle"] = lost
        out["oracle_episodes"] = len(pairs)
    claimed = sum(e["claimed_revenue"] for e in episodes if e["policy"] in BASELINES)
    true = sum(e["true_incremental_revenue"] for e in episodes if e["policy"] in BASELINES)
    out["baselines_claimed_revenue_total"] = claimed
    out["baselines_true_incremental_revenue_total"] = true
    out["claimed_per_true_rupee"] = claimed / true if true > 0 else None
    return out


def run_benchmark(scenarios=None, seeds: int = 3, salt: bytes = PUBLIC_SALT, with_oracle: bool = True,
                  workers: int | None = None, progress=None) -> dict:
    scenarios = list(scenarios or SCENARIOS)
    cells = [(k, i, salt, with_oracle) for k in scenarios for i in range(seeds)]
    cells.sort(key=lambda c: -SCENARIOS[c[0]].population)        # big ones first
    workers = workers or min(len(cells), os.cpu_count() or 1)
    t0 = time.time()
    episodes: list[dict] = []
    if workers > 1:
        with mp.get_context("spawn").Pool(workers) as pool:
            for n, rows in enumerate(pool.imap_unordered(run_cell, cells), 1):
                episodes.extend(rows)
                if progress:
                    progress(n, len(cells))
    else:
        for n, cell in enumerate(cells, 1):
            episodes.extend(run_cell(cell))
            if progress:
                progress(n, len(cells))
    if with_oracle and seeds > 1:
        # How much of the oracle's edge is hindsight? Replay each plan on the next seed.
        plans = {(e["scenario"], e["seed_index"]): e["oracle_plan"] for e in episodes if e["policy"] == "oracle"}
        jobs = [(k, (i + 1) % seeds, salt, plan, i) for (k, i), plan in sorted(plans.items())]
        if workers > 1:
            with mp.get_context("spawn").Pool(workers) as pool:
                episodes.extend(pool.map(run_transfer, jobs))
        else:
            episodes.extend(run_transfer(j) for j in jobs)
    order = list(SCENARIOS)
    pol = [*BASELINES, "oracle", "oracle_plan_other_seed"]
    episodes.sort(key=lambda e: (order.index(e["scenario"]), e["seed_index"], pol.index(e["policy"])))
    return {"meta": {"scenarios": scenarios, "seeds_per_scenario": seeds,
                     "salt": salt.decode() if salt == PUBLIC_SALT else "private",
                     "command": "python -m adtruth.evaluate", "seconds": round(time.time() - t0, 1)},
            "summary": summarize(episodes), "episodes": episodes}


def _close(x, y, rel: float = 1e-9) -> bool:
    """Equal, or numbers that differ by less than one part in a billion."""
    if isinstance(x, float) and isinstance(y, (int, float)) or isinstance(y, float) and isinstance(x, (int, float)):
        return abs(x - y) <= rel * max(1.0, abs(x), abs(y))
    if isinstance(x, dict) and isinstance(y, dict):
        return x.keys() == y.keys() and all(_close(x[k], y[k], rel) for k in x)
    if isinstance(x, list) and isinstance(y, list):
        return len(x) == len(y) and all(_close(p, q, rel) for p, q in zip(x, y))
    return x == y


def compare(res: dict, path: str) -> dict:
    """Set the episodes of this run against the same episodes in a results file."""
    with open(path, encoding="utf-8") as f:
        other = json.load(f)

    def key(e):
        return e["scenario"], e["seed_index"], e["policy"]

    theirs = {key(e): e for e in other["episodes"]}
    ours = [e for e in res["episodes"] if key(e) in theirs]
    if res["meta"]["seeds_per_scenario"] != other["meta"]["seeds_per_scenario"]:
        # which seed the oracle's plan is replayed on depends on how many seeds there are
        ours = [e for e in ours if e["policy"] != "oracle_plan_other_seed"]
    first = None
    for e in ours:
        if not _close(e, theirs[key(e)]) and first is None:
            first = {"episode": key(e), "values": {k: (v, theirs[key(e)].get(k)) for k, v in e.items()
                                                   if not _close(v, theirs[key(e)].get(k))}}
    return {"episodes": len(ours), "identical": sum(e == theirs[key(e)] for e in ours),
            "close": sum(_close(e, theirs[key(e)]) for e in ours), "first_difference": first}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--scenarios", nargs="*", default=None)
    ap.add_argument("--no-oracle", action="store_true")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--salt-file", default=None, help="file holding a private salt; default is the public salt")
    ap.add_argument("--out", default="results/benchmark.json")
    ap.add_argument("--check", metavar="FILE", default=None,
                    help="write nothing; compare the episodes with this results file, value for value")
    a = ap.parse_args(argv)
    console_utf8()
    salt = PUBLIC_SALT
    if a.salt_file:
        with open(a.salt_file, "rb") as f:
            salt = f.read().strip()
    res = run_benchmark(a.scenarios, a.seeds, salt, not a.no_oracle, a.workers,
                        progress=lambda n, m: print(f"  {n}/{m} scenario-seed cells done", flush=True))
    if a.check:
        got = compare(res, a.check)
        print(f"{got['identical']} of {got['episodes']} episodes identical to {a.check}")
        if got["close"] > got["identical"]:
            print(f"{got['close']} of {got['episodes']} agree to within one part in a billion. Differences that "
                  f"small come from the processor's floating-point arithmetic, not from the simulator.")
        if got["first_difference"]:
            print("first real difference:", got["first_difference"])
        raise SystemExit(0 if got["episodes"] and got["close"] == got["episodes"] else 1)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
    s = res["summary"]
    print(f"wrote {a.out} in {res['meta']['seconds']}s")
    for key, cell in s["by_scenario"].items():
        line = "  ".join(f"{p} {cell[p]['profit_mean']:9.0f}" for p in cell if not p.startswith("_"))
        print(f"{key:16s} {line}")
    print({k: v for k, v in s.items() if k != "by_scenario"})


if __name__ == "__main__":
    main()
