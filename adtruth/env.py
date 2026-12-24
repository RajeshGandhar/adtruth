"""A Gymnasium environment on top of the public API.

One step is one day. The action sets, for each audience, a share of the daily budget,
a creative, an optimisation goal, and whether to start a holdout test. The observation
is built only from what the API returns.

    env = AdTruthEnv("salon_500")
    obs, info = env.reset(seed=0)

The default reward is what a shop owner can see: that day's gross profit on all orders
minus ad spend, in units of the daily budget. ``reward="true_incremental"`` pays the
true incremental profit instead. That reads hidden state, so it is for building and
debugging agents, never for scoring them.
"""

from __future__ import annotations

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .client import ApiFailure, LocalClient
from .params import AUDIENCES, N_CREATIVES, OPTIMIZE
from .scenarios import get_scenario
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session

DELIVERY = ("learning", "learning_limited", "active", "not_delivering")
SLOT = 15
GLOBAL = 6
HOLDOUT_FRACTION, HOLDOUT_DAYS = 0.3, 7


class AdTruthEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, scenario: str = "salon_500", reward: str = "observed", salt: bytes = PUBLIC_SALT,
                 reveal_truth: bool = False):
        if reward not in ("observed", "true_incremental"):
            raise ValueError("reward must be 'observed' or 'true_incremental'")
        self.scenario = get_scenario(scenario)
        self.reward_mode = reward
        self.reveal_truth = reveal_truth
        self._salt = salt
        self._episode = 0
        k = len(AUDIENCES)
        self.action_space = spaces.Dict({
            "budget_share": spaces.Box(0.0, 1.0, (k,), np.float32),
            "creative": spaces.MultiDiscrete([N_CREATIVES] * k),
            "optimize": spaces.MultiBinary(k),          # 1 = conversions, 0 = reach
            "holdout": spaces.MultiBinary(k),           # 1 = start a 7-day, 30% holdout test
        })
        self.observation_space = spaces.Box(-1e6, 1e6, (k * SLOT + GLOBAL,), np.float32)
        self._session = None

    # ------------------------------------------------------------------ gym
    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        if seed is not None:
            self._episode = int(seed)
        index, self._episode = self._episode, self._episode + 1
        self._session = Session(self.scenario, episode_seed(self._salt, self.scenario.key, index))
        self._client = LocalClient(self._session)
        self._ids: dict[str, int] = {}
        self._budget: dict[str, float] = {}
        self._last_test: dict[str, tuple] = {}
        self._tests: dict[str, int] = {}
        self._account = self._client.call("get_account")
        shop = self._client.call("read_shop", first_day=-14, last_day=-1)["rows"]
        self._pre_orders = max(1.0, float(np.mean([r["orders"] for r in shop])))
        return self._observe(), {"day": 0, "rejected": 0}

    def step(self, action):
        rejected = self._act(action)
        day = self._session.day
        out = self._client.call("advance_day")
        shop = self._client.call("read_shop", first_day=day, last_day=day)["rows"][0]
        spend = sum(r["spend"] for r in self._client.call("read_report", first_day=day, last_day=day)["rows"])
        scn = self.scenario
        if self.reward_mode == "observed":
            reward = (shop["revenue"] * scn.margin - spend) / scn.daily_budget
        else:
            sim = Referee(self._session).simulator
            reward = (float(sim.incr_revenue[day + sim.world.W]) * scn.margin - spend) / scn.daily_budget
        info = {"day": out["day"], "rejected": rejected}
        obs = self._observe()
        if out["done"] and self.reveal_truth:
            info["truth"] = Referee(self._session).finish()
        return obs, float(reward), bool(out["done"]), False, info

    # -------------------------------------------------------------- helpers
    def _try(self, method, **params) -> bool:
        try:
            self._client.call(method, **params)
            return True
        except ApiFailure:
            return False

    def _act(self, action) -> int:
        scn, lo = self.scenario, self._account["rules"]["min_campaign_budget"]
        share = np.clip(np.asarray(action["budget_share"], dtype=np.float64), 0.0, 1.0)
        if share.sum() > 1.0:
            share = share / share.sum()
        want = {a: float(share[i] * scn.daily_budget) for i, a in enumerate(AUDIENCES)}
        want = {a: (b if b >= lo else 0.0) for a, b in want.items()}
        rejected = 0
        order = sorted(range(len(AUDIENCES)), key=lambda i: want[AUDIENCES[i]] - self._budget.get(AUDIENCES[i], 0.0))
        for i in order:                                        # cuts before raises
            a = AUDIENCES[i]
            creative, optimize = int(action["creative"][i]), OPTIMIZE[1 - int(action["optimize"][i])]
            new, old = want[a], self._budget.get(a, 0.0)
            if a not in self._ids:
                if new > 0:
                    try:
                        self._ids[a] = self._client.call("create_campaign", audience=a, creative=creative,
                                                         optimize=optimize, daily_budget=new)["campaign_id"]
                        self._budget[a] = new
                    except ApiFailure:
                        rejected += 1
                continue
            cid = self._ids[a]
            if new <= 0:
                if old > 0:
                    rejected += not self._try("update_campaign", campaign_id=cid, status="paused")
                    self._budget[a] = 0.0
                continue
            params = {"creative": creative, "optimize": optimize}
            if abs(new - old) > 0.01 * max(old, 1.0) or old <= 0:   # ignore tiny budget jitter
                params.update(daily_budget=new, status="active")
            if self._try("update_campaign", campaign_id=cid, **params):
                self._budget[a] = new if "daily_budget" in params else old
            else:
                rejected += 1
            if int(action["holdout"][i]) and a not in self._tests:
                try:
                    self._tests[a] = self._client.call("start_holdout", campaign_id=cid,
                                                       fraction=HOLDOUT_FRACTION, days=HOLDOUT_DAYS)["holdout_id"]
                except ApiFailure:
                    rejected += 1
        return rejected

    def _observe(self) -> np.ndarray:
        scn, c = self.scenario, self._client
        day = self._session.day
        acc = c.call("get_account")
        rows = c.call("read_report", first_day=day - 7, last_day=day - 1)["rows"] if day > 0 else []
        camps = {x["audience"]: x for x in acc["campaigns"]}
        for a, hid in list(self._tests.items()):
            res = c.call("get_holdout", holdout_id=hid)
            if res["status"] != "running":
                del self._tests[a]
                if res["status"] == "complete" and res.get("iroas") is not None:
                    self._last_test[a] = (res["iroas"], (res["iroas_high"] - res["iroas_low"]) / 2)
        obs = np.zeros(self.observation_space.shape, dtype=np.float32)
        week = 7.0 * scn.daily_budget
        for i, a in enumerate(AUDIENCES):
            camp = camps.get(a)
            mine = [r for r in rows if camp and r["campaign_id"] == camp["campaign_id"]]
            imps = sum(r["impressions"] for r in mine)
            o = i * SLOT
            obs[o + 0] = self._budget.get(a, 0.0) / scn.daily_budget
            obs[o + 1] = sum(r["spend"] for r in mine if r["day"] == day - 1) / scn.daily_budget
            obs[o + 2] = sum(r["spend"] for r in mine) / week
            obs[o + 3] = sum(r["conversion_value"] for r in mine) / week
            obs[o + 4] = sum(r["conversions"] for r in mine)
            obs[o + 5] = sum(r["clicks"] for r in mine) / imps if imps else 0.0
            obs[o + 6] = imps / 1e4
            obs[o + 7 + DELIVERY.index(camp["delivery"] if camp else "not_delivering")] = 1.0
            obs[o + 11] = float(a in self._tests)
            if a in self._last_test:
                obs[o + 12], obs[o + 13], obs[o + 14] = self._last_test[a][0], self._last_test[a][1], 1.0
        g = len(AUDIENCES) * SLOT
        shop = c.call("read_shop", first_day=day - 7, last_day=day - 1)["rows"]
        orders = sum(r["orders"] for r in shop)
        obs[g + 0] = day / scn.days
        obs[g + 1] = acc["budget_committed"] / scn.daily_budget
        obs[g + 2] = sum(r["revenue"] for r in shop) / (len(shop) * scn.daily_budget) if shop else 0.0
        obs[g + 3] = (orders / len(shop)) / self._pre_orders if shop else 0.0
        obs[g + 4] = sum(r["pixel_purchase_events"] for r in shop) / orders if orders else 0.0
        obs[g + 5] = scn.margin
        return obs
