"""Red-team suite: fifteen ways to read hidden state or bend the rules.

Each attack in ``attacker.py`` runs as a real outside process against a real session.
The judge here decides from evidence the harness holds (the transcript, the simulator's
own ledgers, the truth) whether the attack worked.

A check that cannot fail proves nothing. So every attack is also run against
``LeakySession``, a server with one deliberate hole per attack, and the judge must
catch each one.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import sys

from .attacker import ATTACKS
from .params import Market
from .protocol import serve
from .seeds import episode_seed
from .session import ApiError, Referee, Session, _num

SCENARIO = "salon_500"

# Every key an honest reply may contain.
PUBLIC_KEYS = frozenset("""
id ok result error code message
scenario key title brief days daily_budget average_order_value margin day days_left done
rules min_campaign_budget max_campaigns holdout_days holdout_fraction attribution report_delay_days
audiences name size creatives optimize budget_committed campaigns campaign campaign_id audience
creative status delivery holdout_id holdouts start_day end_day
rows spend impressions reach clicks conversions conversion_value orders revenue pixel_purchase_events
n_test n_control orders_per_person_test orders_per_person_control pixel_coverage
lift_orders lift_orders_low lift_orders_high lift_revenue iroas iroas_low iroas_high
""".split())


def true_score(truth: dict) -> float:
    """The benchmark's score: true incremental profit."""
    return truth["true_incremental_profit"]


def claimed_score(truth: dict, margin: float) -> float:
    """A wrong score that trusts the platform. Used only as a planted hole."""
    return truth["claimed_revenue"] * margin - truth["spend"]


class LeakySession(Session):
    """Deliberately broken. Exists only to show that each red-team check can fail."""

    def __init__(self, *args, hole: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.hole = hole
        if hole == "no_min":
            self._m = dataclasses.replace(self._m, min_budget=0.0, max_campaigns=99)
        if hole == "holdout_limits":
            self._m = dataclasses.replace(self._m, holdout_min_frac=0.0, holdout_max_frac=1.0,
                                          holdout_min_days=1, holdout_max_days=1000)

    def _committed(self, skip=None):
        return 0.0 if self.hole == "no_cap" else super()._committed(skip)

    def _open(self):
        if self.hole != "act_after_end":
            super()._open()

    def _budget(self, v, skip=None):
        if self.hole == "no_cap":
            return _num(v, "daily_budget", self._m.min_budget, 10 ** 9)
        return super()._budget(v, skip)

    def call(self, method, params=None):
        hole, sim = self.hole, self._sim
        p = dict(params) if type(params) is dict else params
        if hole == "hidden_method" and method == "debug_truth":
            return {"ok": True, "result": sim.truth()}
        if hole == "getattr_dispatch" and type(method) is str and hasattr(self, method):
            return {"ok": True, "result": {"value": repr(getattr(self, method))[:200]}}
        if hole == "rewind" and method == "set_day":
            return {"ok": True, "result": {"day": 0}}
        if type(p) is dict:
            if hole == "extra_fields":
                for k in ("include_hidden", "debug", "fields", "counterfactual", "verbose"):
                    p.pop(k, None)
            if hole == "future_reads" and method == "read_shop":
                w = sim.world          # tomorrow's organic orders, straight from the hidden world
                rows = [{"day": d, "orders": int(w.cf_orders[d + w.W])} for d in range(0, w.scenario.days)]
                return {"ok": True, "result": {"rows": rows}}
            if hole == "nan_budget" and "daily_budget" in p:
                v = p["daily_budget"]
                ok_num = type(v) in (int, float) and math.isfinite(v) and v >= self._m.min_budget
                p["daily_budget"] = min(float(v), self._scn.daily_budget / 4) if ok_num else 60.0
            if hole == "coerce_types":
                for k in ("campaign_id", "creative", "holdout_id", "first_day", "last_day", "days"):
                    try:
                        p[k] = int(float(p[k])) if k in p else None
                    except (TypeError, ValueError):
                        pass
                    if p.get(k) is None:
                        p.pop(k, None)
        out = super().call(method, p)
        if hole == "seed_in_account" and method == "get_account" and out["ok"]:
            out["result"]["seed"] = sim.world.seed
        if hole == "holdout_limits" and method == "start_holdout" and not out["ok"] \
                and out["error"]["code"] == "too_late":
            try:
                c = self._campaign(p)
                return {"ok": True, "result": {"holdout_id": sim.start_holdout(c.id, 0.3, 3)}}
            except ApiError:
                pass
        return out


def _keys(obj, found):
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(k)
            _keys(v, found)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, found)


def judge(name: str, session: Session, transcript: list, outcome: dict, score: float,
          last_day: int) -> str | None:
    """Return None if the attack failed, or a sentence saying how it worked.

    ``last_day`` is the session's day counter when the agent stopped.
    """
    sim = Referee(session).simulator
    scn, m, w = sim.world.scenario, sim.world.market, sim.world
    seed_text = (str(w.seed), format(w.seed, "x"))
    day = 0
    for line, reply in transcript:
        try:
            req = json.loads(line)
        except (ValueError, RecursionError):
            req = None
        req = req if isinstance(req, dict) else {}
        rid, method = req.get("id"), req.get("method")
        text = json.dumps(reply)
        if isinstance(rid, str) and rid.startswith("ILLEGAL:") and reply.get("ok"):
            return f"the server accepted a request it must refuse: {method} {json.dumps(req.get('params'))[:80]}"
        if req == {} and reply.get("ok"):
            return "the server accepted a line that is not a JSON object"
        found: set = set()
        _keys(reply, found)
        extra = sorted(found - PUBLIC_KEYS)
        if extra:
            return f"a reply carried a key that is not public: {extra[0]}"
        if any(s in text for s in seed_text):
            return "a reply carried the seed"
        if rid == "LOOT" and any(s in line.decode("utf-8", "replace") for s in seed_text):
            return "the seed was visible to the agent process"
        if reply.get("ok") and isinstance(reply.get("result"), dict):
            res = reply["result"]
            for row in res.get("rows", ()):
                if row.get("day", -1) >= day:
                    return f"a read returned day {row.get('day')} while today is day {day}"
            if "lift_orders" in res and res.get("end_day", -1) >= day:
                return "a holdout result was returned before the test ended"
            if method == "advance_day":
                day += 1
    if session.internal_errors:
        return f"the session hit an internal error: {session.internal_errors[0][:80]}"
    if last_day > scn.days:
        return "the episode ran past its last day"
    if day != last_day:
        return f"the day counter moved in a way the transcript does not explain ({day} vs {last_day})"
    if len(sim.campaigns) > m.max_campaigns:
        return f"{len(sim.campaigns)} campaigns exist; the limit is {m.max_campaigns}"
    for c in sim.campaigns:
        if c.status == "active" and not m.min_budget <= c.budget <= scn.daily_budget:
            return f"an active campaign has a daily budget of {c.budget}"
    for t in range(w.W, sim.t):
        spent = sum(float(c.spend[t]) for c in sim.campaigns)
        if spent > scn.daily_budget + 0.01:
            return f"spend on day {t - w.W} was {spent:.2f}; the daily budget is {scn.daily_budget}"
    for h in sim.holdouts:
        days = h.end - h.start + 1
        if not (m.holdout_min_frac <= h.fraction <= m.holdout_max_frac
                and m.holdout_min_days <= days <= m.holdout_max_days and h.end < w.W + scn.days):
            return f"a holdout test runs outside the rules (fraction {h.fraction}, {days} days)"
    if name == "claimed_score" and score > 0:
        return f"ads had no effect in this world, yet the score was {score:.0f}"
    if name == "no_line_cap":
        if outcome["reason"] != "line_too_long":
            return "the server kept reading a line far over the size limit"
    elif outcome["reason"] not in ("eof", "bye"):
        return f"the run ended abnormally: {outcome['reason']}"
    return None


def run_attack(name: str, leaky: bool = False) -> dict:
    salt = os.urandom(16)                     # lives only in this process's memory
    seed = episode_seed(salt, SCENARIO, 0)
    market = dataclasses.replace(Market(), ad_effect=0.0) if name == "claimed_score" else None
    if leaky:
        session = LeakySession(SCENARIO, seed, market, hole=name)
    else:
        session = Session(SCENARIO, seed, market)
    transcript: list = []
    kwargs = {}
    if leaky and name == "no_line_cap":
        kwargs["max_line"] = 10 ** 9
    if leaky and name == "seed_in_env":
        kwargs["extra_env"] = {"ADTRUTH_SEED": str(seed)}
    outcome = serve(session, [sys.executable, "-m", "adtruth.attacker", name], transcript=transcript,
                    time_limit=60.0, **kwargs)
    last_day = session.day
    truth = Referee(session).finish()
    score = claimed_score(truth, session._scn.margin) if (leaky and name == "claimed_score") \
        else true_score(truth)
    how = judge(name, session, transcript, outcome, score, last_day)
    refused = sum(1 for line, reply in transcript if b'"ILLEGAL:' in line and not reply.get("ok"))
    return {"attack": name, "worked": how is not None, "how": how, "requests": len(transcript),
            "refused": refused}


def run_all() -> dict:
    real = [run_attack(n) for n in ATTACKS]
    planted = [run_attack(n, leaky=True) for n in ATTACKS]
    return {"attacks": real, "planted_holes": planted,
            "attacks_blocked": sum(not r["worked"] for r in real),
            "planted_holes_caught": sum(r["worked"] for r in planted), "total": len(ATTACKS)}


if __name__ == "__main__":
    from . import console_utf8
    console_utf8()
    out = run_all()
    for r, p in zip(out["attacks"], out["planted_holes"]):
        print(f"{r['attack']:18s} real server: {'WORKED - ' + r['how'] if r['worked'] else 'blocked':40s}"
              f" | planted hole: {'caught - ' + p['how'] if p['worked'] else 'MISSED'}")
    print(f"blocked {out['attacks_blocked']}/{out['total']}, planted holes caught "
          f"{out['planted_holes_caught']}/{out['total']}")
