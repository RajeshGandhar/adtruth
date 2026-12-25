"""The only door between an agent and the simulator.

Everything an agent can learn or do goes through ``Session.call``. Inputs are checked
strictly, outputs are plain JSON values, and nothing here returns hidden state. The
trusted harness uses ``Referee`` to close an episode and read the truth.

Python cannot hide an object from code running in the same process. An agent that is
not trusted must run in its own process and reach the session through
``protocol.serve``.
"""

from __future__ import annotations

import math

from .params import N_CREATIVES, OPTIMIZE, Market, Scenario
from .scenarios import get_scenario
from .sim import LEARN_NAMES, Simulator
from .world import World

PRE_DAYS = 14          # shop history an owner can look back on
STATUSES = ("active", "paused")


class ApiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _fields(params, allowed, required=()):
    if type(params) is not dict:
        raise ApiError("bad_params", "params must be an object")
    for k in params:
        if type(k) is not str or k not in allowed:
            raise ApiError("unknown_field", "unknown field; allowed: " + ", ".join(allowed))
    for k in required:
        if k not in params:
            raise ApiError("missing_field", f"missing field {k}")


def _int(v, name, lo, hi):
    if type(v) is not int:                      # bool is a subclass of int; reject it too
        raise ApiError("bad_type", f"{name} must be a whole number")
    if not lo <= v <= hi:
        raise ApiError("out_of_range", f"{name} must be between {lo} and {hi}")
    return v


def _num(v, name, lo, hi):
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ApiError("bad_type", f"{name} must be a finite number")
    if not lo <= v <= hi:
        raise ApiError("out_of_range", f"{name} must be between {lo} and {hi}")
    return float(v)


def _choice(v, name, options):
    if type(v) is not str or v not in options:
        raise ApiError("bad_value", f"{name} must be one of: " + ", ".join(options))
    return v


class Session:
    # API method -> the name of the method that serves it. The table lives on the class and holds
    # names. A table of bound methods on each session points back at the session, and that loop
    # keeps the session, its simulator and its whole world alive until the cycle collector
    # happens to run: a benchmark then piles up one finished world after another.
    _methods = {name: "_" + name for name in (
        "get_account", "create_campaign", "update_campaign", "start_holdout",
        "get_holdout", "read_report", "read_shop", "advance_day")}

    def __init__(self, scenario: str | Scenario, seed: int, market: Market | None = None,
                 world: World | None = None):
        """``world`` lets trusted code reuse a world it has already built for this scenario and seed."""
        scn = get_scenario(scenario) if isinstance(scenario, str) else scenario
        self._scn = scn
        self._sim = Simulator(world if world is not None else World(scn, seed, market))
        self._m = self._sim.world.market
        self.calls = 0
        self.internal_errors: list[str] = []     # bugs, kept for the harness, never sent to agents

    # ---------------------------------------------------------------- public
    @property
    def day(self) -> int:
        return self._sim.day

    @property
    def done(self) -> bool:
        return self._sim.done

    def call(self, method, params=None) -> dict:
        """Run one API call. Never raises on bad input."""
        self.calls += 1
        try:
            if type(method) is not str or method not in self._methods:
                raise ApiError("unknown_method", "unknown method; allowed: " + ", ".join(self._methods))
            return {"ok": True, "result": getattr(self, self._methods[method])({} if params is None else params)}
        except ApiError as e:
            return {"ok": False, "error": {"code": e.code, "message": e.message}}
        except Exception as e:                    # a bug in this package, not the agent's fault
            self.internal_errors.append(f"{method}: {e!r}")
            return {"ok": False, "error": {"code": "internal", "message": "internal error"}}

    # ----------------------------------------------------------------- reads
    def _campaign_view(self, c) -> dict:
        t = self._sim.t
        last = int(c.learn_log[t - 1]) if t > 0 else -1
        h = c.holdout
        return {"campaign_id": c.id, "audience": c.audience, "creative": c.creative,
                "optimize": c.optimize, "daily_budget": round(c.budget, 2), "status": c.status,
                "delivery": LEARN_NAMES[last] if last >= 0 else "not_delivering",
                "holdout_id": h.id if (h is not None and h.result is None) else None}

    def _committed(self, skip: int | None = None) -> float:
        return sum(c.budget for c in self._sim.campaigns if c.status == "active" and c.id != skip)

    def _get_account(self, p) -> dict:
        _fields(p, ())
        scn, m, sim = self._scn, self._m, self._sim
        return {
            "scenario": {"key": scn.key, "title": scn.title, "brief": scn.brief, "days": scn.days,
                         "daily_budget": scn.daily_budget, "average_order_value": scn.aov,
                         "margin": scn.margin},
            "day": sim.day, "days_left": max(0, scn.days - sim.day), "done": sim.done,
            "rules": {"min_campaign_budget": m.min_budget, "max_campaigns": m.max_campaigns,
                      "holdout_days": [m.holdout_min_days, m.holdout_max_days],
                      "holdout_fraction": [m.holdout_min_frac, m.holdout_max_frac],
                      "attribution": f"{m.click_window}-day click, {m.view_window}-day view",
                      "report_delay_days": len(m.lag_probs) - 1},
            "audiences": [{"name": a, "size": sim.audience_size(a)} for a in scn.audiences],
            "creatives": list(range(N_CREATIVES)),
            "optimize": list(OPTIMIZE),
            "budget_committed": round(self._committed(), 2),
            "campaigns": [self._campaign_view(c) for c in sim.campaigns],
            "holdouts": [{"holdout_id": h.id, "campaign_id": h.campaign_id,
                          "status": "running" if h.result is None else h.result["status"],
                          "start_day": h.start - sim.world.W, "end_day": h.end - sim.world.W}
                         for h in sim.holdouts],
        }

    def _range(self, p, earliest):
        _fields(p, ("first_day", "last_day"))
        last = self._sim.day - 1
        d1 = _int(p["last_day"], "last_day", -10 ** 6, 10 ** 6) if "last_day" in p else last
        d0 = _int(p["first_day"], "first_day", -10 ** 6, 10 ** 6) if "first_day" in p else d1 - 6
        return max(d0, earliest), min(d1, last)       # never a day that has not happened

    def _read_report(self, p) -> dict:
        d0, d1 = self._range(p, 0)
        return {"rows": self._sim.report(d0, d1) if d0 <= d1 else []}

    def _read_shop(self, p) -> dict:
        d0, d1 = self._range(p, -PRE_DAYS)
        return {"rows": self._sim.shop(d0, d1) if d0 <= d1 else []}

    def _get_holdout(self, p) -> dict:
        _fields(p, ("holdout_id",), ("holdout_id",))
        hid = _int(p["holdout_id"], "holdout_id", 0, 10 ** 6)
        if hid >= len(self._sim.holdouts):
            raise ApiError("not_found", "no such holdout")
        return self._sim.holdout_result(hid)

    # --------------------------------------------------------------- actions
    def _open(self):
        if self._sim.done:
            raise ApiError("episode_over", "the episode is over; only reads are allowed")

    def _campaign(self, p):
        cid = _int(p["campaign_id"], "campaign_id", 0, 10 ** 6)
        if cid >= len(self._sim.campaigns):
            raise ApiError("not_found", "no such campaign")
        return self._sim.campaigns[cid]

    def _budget(self, v, skip=None) -> float:
        b = _num(v, "daily_budget", self._m.min_budget, self._scn.daily_budget)
        if self._committed(skip) + b > self._scn.daily_budget + 1e-6:
            raise ApiError("over_budget", "active campaign budgets would exceed the daily budget")
        return b

    def _create_campaign(self, p) -> dict:
        self._open()
        names = ("audience", "creative", "optimize", "daily_budget")
        _fields(p, names, names)
        if len(self._sim.campaigns) >= self._m.max_campaigns:
            raise ApiError("too_many", f"at most {self._m.max_campaigns} campaigns per episode")
        audience = _choice(p["audience"], "audience", self._scn.audiences)
        creative = _int(p["creative"], "creative", 0, N_CREATIVES - 1)
        optimize = _choice(p["optimize"], "optimize", OPTIMIZE)
        budget = self._budget(p["daily_budget"])
        return {"campaign_id": self._sim.create_campaign(audience, creative, optimize, budget)}

    def _update_campaign(self, p) -> dict:
        self._open()
        names = ("campaign_id", "daily_budget", "audience", "creative", "optimize", "status")
        _fields(p, names, ("campaign_id",))
        c = self._campaign(p)
        if len(p) == 1:
            raise ApiError("missing_field", "nothing to change")
        kw = {}
        if "audience" in p:
            kw["audience"] = _choice(p["audience"], "audience", self._scn.audiences)
            if kw["audience"] != c.audience and self._sim.holdout_active(c.id):
                raise ApiError("holdout_running", "cannot change the audience during a holdout test")
        if "creative" in p:
            kw["creative"] = _int(p["creative"], "creative", 0, N_CREATIVES - 1)
        if "optimize" in p:
            kw["optimize"] = _choice(p["optimize"], "optimize", OPTIMIZE)
        status = _choice(p["status"], "status", STATUSES) if "status" in p else c.status
        if "status" in p:
            kw["status"] = status
        if status == "active":
            # The budget that will be live after this change must fit under the cap.
            kw["budget"] = self._budget(p.get("daily_budget", c.budget), skip=c.id)
        elif "daily_budget" in p:
            kw["budget"] = _num(p["daily_budget"], "daily_budget", self._m.min_budget,
                                self._scn.daily_budget)
        self._sim.update_campaign(c.id, **kw)
        return {"campaign": self._campaign_view(c)}

    def _start_holdout(self, p) -> dict:
        self._open()
        names = ("campaign_id", "fraction", "days")
        _fields(p, names, names)
        c = self._campaign(p)
        m = self._m
        fraction = _num(p["fraction"], "fraction", m.holdout_min_frac, m.holdout_max_frac)
        days = _int(p["days"], "days", m.holdout_min_days, m.holdout_max_days)
        if c.status != "active":
            raise ApiError("not_active", "the campaign must be active")
        if self._sim.holdout_active(c.id):
            raise ApiError("holdout_running", "this campaign already has a holdout test running")
        if self._sim.day + days > self._scn.days:
            raise ApiError("too_late", "the test would end after the last day")
        return {"holdout_id": self._sim.start_holdout(c.id, fraction, days)}

    def _advance_day(self, p) -> dict:
        _fields(p, ())
        self._open()
        self._sim.step()
        return {"day": self._sim.day, "done": self._sim.done}


class Referee:
    """The trusted side of a session. Never hand this to an agent."""

    def __init__(self, session: Session):
        self._sim = session._sim

    def finish(self) -> dict:
        """Play out any remaining days with the current settings, then return the truth."""
        return self._sim.finish()

    def log_lines(self) -> list[str]:
        return self._sim.log_lines()

    @property
    def simulator(self) -> Simulator:
        return self._sim
