"""Baseline policies. Each one plays a whole episode through the public API only.

A policy is a function ``policy(client)``. ``client.call(method, **params)`` is the same
whether the session is in this process or at the other end of a pipe. Run one as a
separate process with ``python -m adtruth.policies <name>``.

The oracle is not here: it reads hidden state and lives in ``oracle.py``.
"""

from __future__ import annotations

import sys

import numpy as np

from .client import ApiFailure, PipeClient

Z95 = 1.959963984540054


def _start_even(client):
    """One conversion campaign per audience, equal budgets, creatives in rotation."""
    acc = client.call("get_account")
    scn = acc["scenario"]
    names = [a["name"] for a in acc["audiences"]]
    per = scn["daily_budget"] / len(names)
    ids = {}
    for i, a in enumerate(names):
        r = client.call("create_campaign", audience=a, creative=i % len(acc["creatives"]),
                        optimize="conversions", daily_budget=per)
        ids[a] = r["campaign_id"]
    return acc, ids


def _apply(client, acc, target: dict[int, float], current: dict[int, float]) -> dict[int, float]:
    """Move campaign budgets to ``target``. Below the minimum means paused. Cuts go first."""
    lo = acc["rules"]["min_campaign_budget"]
    cap = acc["scenario"]["daily_budget"]     # sums of floats can land a hair above the cap
    target = {cid: (min(b, cap) if b >= lo else 0.0) for cid, b in target.items()}
    for cid in sorted(target, key=lambda c: target[c] - current.get(c, 0.0)):
        new, old = target[cid], current.get(cid, 0.0)
        if abs(new - old) < 1e-6:
            continue
        if new <= 0:
            client.call("update_campaign", campaign_id=cid, status="paused")
        else:
            client.call("update_campaign", campaign_id=cid, daily_budget=new, status="active")
    return target


def _run_out(client):
    while not client.call("advance_day")["done"]:
        pass


def do_nothing(client):
    _run_out(client)


def even_split(client):
    _start_even(client)
    _run_out(client)


def chase_roas(client, every: int = 3, step: float = 0.2):
    """What many advertisers do: feed the campaigns the platform says are winning."""
    acc, ids = _start_even(client)
    budget = {cid: acc["scenario"]["daily_budget"] / len(ids) for cid in ids.values()}
    lo = acc["rules"]["min_campaign_budget"]
    while True:
        r = client.call("advance_day")
        if r["done"]:
            return
        day = r["day"]
        if day < 6 or day % every:
            continue
        rows = client.call("read_report", first_day=day - 7, last_day=day - 1)["rows"]
        spend, value = {}, {}
        for row in rows:
            spend[row["campaign_id"]] = spend.get(row["campaign_id"], 0.0) + row["spend"]
            value[row["campaign_id"]] = value.get(row["campaign_id"], 0.0) + row["conversion_value"]
        live = [c for c, b in budget.items() if b > 0]
        if len(live) < 2:
            continue
        roas = {c: (value.get(c, 0.0) / spend[c] if spend.get(c, 0.0) > 0 else 0.0) for c in live}
        best = max(live, key=lambda c: (roas[c], -c))
        target = dict(budget)
        for c in live:                       # stop what the platform says loses money
            if c != best and roas[c] < 1.0:
                target[best] += target[c]
                target[c] = 0.0
        rest = [c for c in live if target[c] > 0 and c != best]
        if rest:                             # and shift a slice from the weakest to the strongest
            worst = min(rest, key=lambda c: (roas[c], c))
            move = step * target[worst]
            if target[worst] - move < lo:
                move = target[worst]
            target[worst] -= move
            target[best] += move
        budget = _apply(client, acc, target, budget)


def _shares(samples: np.ndarray, floor: float | None = None) -> np.ndarray:
    """Thompson allocation: the share of draws in which each arm is the best one.

    With ``floor`` set, a draw where no arm beats the floor counts for no arm, so the
    shares can add up to less than one and part of the budget stays unspent.
    """
    best = samples.argmax(axis=1)
    ok = np.ones(len(best), dtype=bool) if floor is None else samples.max(axis=1) > floor
    return np.bincount(best[ok], minlength=samples.shape[1]) / len(best)


def ts_platform(client, every: int = 3, draws: int = 400):
    """Thompson sampling on what the platform reports: claimed order value per rupee."""
    acc, ids = _start_even(client)
    cids = sorted(ids.values())
    total = acc["scenario"]["daily_budget"]
    aov = acc["scenario"]["average_order_value"]
    budget = {cid: total / len(cids) for cid in cids}
    rng = np.random.default_rng(20261224)
    while True:
        r = client.call("advance_day")
        if r["done"]:
            return
        day = r["day"]
        if day < 6 or day % every:
            continue
        rows = client.call("read_report", first_day=0, last_day=day - 1)["rows"]
        spend = np.zeros(len(cids))
        conv = np.zeros(len(cids))
        for row in rows:
            i = cids.index(row["campaign_id"])
            spend[i] += row["spend"]
            conv[i] += row["conversions"]
        # Gamma posterior on claimed orders per rupee; prior worth one order per 2 x AOV rupees.
        rate = rng.gamma(1.0 + conv, 1.0 / (2.0 * aov + spend), size=(draws, len(cids)))
        share = _shares(rate)
        budget = _apply(client, acc, {cid: float(total * share[i]) for i, cid in enumerate(cids)}, budget)


def ts_holdout(client, test_days: int = 10, fraction: float = 0.3, draws: int = 400):
    """Thompson sampling on measured lift: run holdout tests, then fund what they support.

    Two rounds of tests (days 0-9 and 10-19). After each round the budget goes to
    campaigns in proportion to the chance that each has the best incremental profit per
    rupee, and the share of draws where nothing beats break-even is left unspent.
    """
    acc, ids = _start_even(client)
    cids = sorted(ids.values())
    total = acc["scenario"]["daily_budget"]
    margin = acc["scenario"]["margin"]
    budget = {cid: total / len(cids) for cid in cids}
    rng = np.random.default_rng(20261225)
    # Prior on incremental revenue per rupee: centred a little under break-even, wide.
    mean = np.full(len(cids), 0.8 / margin)
    prec = np.full(len(cids), 1.0 / (2.0 / margin) ** 2)
    running: dict[int, int] = {}

    def start_tests():
        for cid in cids:
            if budget[cid] > 0:
                try:
                    running[cid] = client.call("start_holdout", campaign_id=cid, fraction=fraction,
                                               days=test_days)["holdout_id"]
                except ApiFailure:
                    pass

    start_tests()
    while True:
        r = client.call("advance_day")
        if r["done"]:
            return
        day = r["day"]
        if day % test_days or not running:
            continue
        for cid, hid in running.items():
            res = client.call("get_holdout", holdout_id=hid)
            if res.get("status") != "complete" or res.get("iroas") is None:
                continue
            sd = max((res["iroas_high"] - res["iroas_low"]) / (2 * Z95), 1e-6)
            i = cids.index(cid)
            w = 1.0 / sd ** 2
            mean[i] = (prec[i] * mean[i] + w * res["iroas"]) / (prec[i] + w)
            prec[i] += w
        running.clear()
        profit = rng.normal(mean, 1.0 / np.sqrt(prec), size=(draws, len(cids))) * margin - 1.0
        share = _shares(profit, floor=0.0)
        budget = _apply(client, acc, {cid: float(total * share[i]) for i, cid in enumerate(cids)}, budget)
        if day + test_days < acc["scenario"]["days"]:
            start_tests()


BASELINES = {"even_split": even_split, "chase_roas": chase_roas,
             "ts_platform": ts_platform, "ts_holdout": ts_holdout}
POLICIES = {"do_nothing": do_nothing, **BASELINES}

if __name__ == "__main__":
    POLICIES[sys.argv[1]](PipeClient())
