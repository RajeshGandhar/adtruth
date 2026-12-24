"""The with-ads world. Privileged code: it holds hidden state and the truth.

Agents never import this module. They talk to ``session.Session``.
"""

from __future__ import annotations

import copy
import json
import math

import numpy as np

from .params import AUDIENCES, OPTIMIZE, N_CREATIVES
from .world import World, F

NEVER = -10 ** 6
LEARNING, LIMITED, ACTIVE = 0, 1, 2
LEARN_NAMES = ("learning", "learning_limited", "active")
CTR_MULT = np.array([1.0, 2.0, 4.0], dtype=F)   # cold, shopping, shopping and considering us
Z95 = 1.959963984540054
_SQRT2 = math.sqrt(2.0)


def _phi(x: float) -> float:
    """Standard normal distribution function."""
    return 0.5 * math.erfc(-x / _SQRT2)


class Holdout:
    def __init__(self, hid, campaign_id, fraction, start, end, control, elig, outside):
        self.id = hid
        self.campaign_id = campaign_id
        self.fraction = fraction
        self.start = start          # internal days, inclusive
        self.end = end
        self.control = control      # bool per person
        self.elig = elig            # bool per person: in the audience on the first day
        self.outside = outside      # people outside the market in the audience on the first day
        n = control.size
        self.y_obs = np.zeros(n, dtype=np.float64)   # pixel-observed orders in window
        self.y_all = np.zeros(n, dtype=np.int32)     # all orders in window (hidden)
        self.spend = 0.0
        self.obs_total = 0.0
        self.shop_total = 0
        self.shop_revenue = 0.0
        self.result = None


class Campaign:
    def __init__(self, cid, audience, creative, optimize, budget, day, T):
        self.id = cid
        self.audience = audience
        self.creative = creative
        self.optimize = optimize
        self.budget = float(budget)
        self.status = "active"
        self.learn_start = day
        self.learn_ref = float(budget)
        self.learn_done = False
        self.paused_on = None
        self.holdout = None
        self.spend = np.zeros(T)
        self.imps = np.zeros(T, dtype=np.int64)
        self.reach = np.zeros(T, dtype=np.int64)
        self.clicks = np.zeros(T, dtype=np.int64)
        self.imps_out = np.zeros(T, dtype=np.int64)   # hidden: impressions on people outside the market
        self.conv = np.zeros((T, 3))
        self.value = np.zeros((T, 3))
        self.learn_log = np.full(T, -1, dtype=np.int8)
        self.budget_log = np.zeros(T)


class Simulator:
    def __init__(self, world: World):
        self.world = w = world
        m = w.market
        N = w.N
        self.t = 0
        self.done = False
        self.finished = False
        self.campaigns: list[Campaign] = []
        self.holdouts: list[Holdout] = []
        self.cool = np.zeros(N, dtype=np.int32)
        self.adstock = np.zeros(N, dtype=F)
        self.last_visit = np.full(N, NEVER, dtype=np.int32)
        self.last_seen_buy = np.full(N, NEVER, dtype=np.int32)   # last order the pixel saw
        self.last_click_day = np.full(N, NEVER, dtype=np.int32)
        self.last_click_camp = np.full(N, -1, dtype=np.int32)
        self.last_imp_day = np.full(N, NEVER, dtype=np.int32)
        self.last_imp_camp = np.full(N, -1, dtype=np.int32)
        self.customer = w.customer0.copy()
        self.seen = np.zeros((N_CREATIVES, N), dtype=np.int32)
        T = w.T
        self.orders = np.zeros(T, dtype=np.int64)
        self.revenue = np.zeros(T)
        self.pix_events = np.zeros(T)
        self.incr_orders = np.zeros(T, dtype=np.int64)
        self.incr_revenue = np.zeros(T)
        self._cache_day = -1
        self._aud = {}
        self._feat = None
        self._pending_visits = []
        self._out_left = 1.0
        for _ in range(m.warmup_days):
            self._run_day(self.t, ads=False)
            self.t += 1

    # ------------------------------------------------------------------ time
    @property
    def day(self) -> int:
        """Agent day: 0 is the first day the agent can advertise."""
        return self.t - self.world.W

    def step(self) -> None:
        if self.done:
            raise RuntimeError("episode is over")
        self._run_day(self.t, ads=True)
        self.t += 1
        if self.day >= self.world.scenario.days:
            self.done = True

    def finish(self) -> dict:
        """Run the no-ads tail and return the truth. Privileged."""
        while not self.done:
            self.step()
        if not self.finished:
            while self.t < self.world.T:
                self._run_day(self.t, ads=False)
                self.t += 1
            self.finished = True
        return self.truth()

    def snapshot(self) -> "Simulator":
        return copy.deepcopy(self, {id(self.world): self.world})

    # ------------------------------------------------------------- campaigns
    def create_campaign(self, audience: str, creative: int, optimize: str, budget: float) -> int:
        assert audience in AUDIENCES and optimize in OPTIMIZE and 0 <= creative < N_CREATIVES
        c = Campaign(len(self.campaigns), audience, creative, optimize, budget, self.t, self.world.T)
        self.campaigns.append(c)
        return c.id

    def update_campaign(self, cid: int, budget=None, audience=None, creative=None,
                        optimize=None, status=None) -> None:
        c = self.campaigns[cid]
        m = self.world.market
        restart = False
        if audience is not None and audience != c.audience:
            if self.holdout_active(cid):
                raise ValueError("cannot change the audience while a holdout test is running")
            c.audience, restart = audience, True
        if creative is not None and creative != c.creative:
            c.creative, restart = creative, True
        if optimize is not None and optimize != c.optimize:
            c.optimize, restart = optimize, True
        if budget is not None and budget != c.budget:
            c.budget = float(budget)
            if c.learn_ref <= 0 or abs(c.budget - c.learn_ref) / c.learn_ref > m.big_edit:
                restart = True
        if status is not None and status != c.status:
            if status == "paused":
                c.paused_on = self.t
            elif c.paused_on is not None and self.t - c.paused_on >= m.learn_days:
                restart = True
            c.status = status
        if restart:
            c.learn_start = self.t
            c.learn_ref = c.budget
            c.learn_done = False

    def start_holdout(self, cid: int, fraction: float, days: int) -> int:
        """Hold back a random share of the campaign's audience for ``days`` days, from today.

        The test covers the people who are in the audience today. Later joiners still get
        ads but are left out of the analysis, so the two groups stay comparable.
        """
        w = self.world
        if self.holdout_active(cid):
            raise ValueError("this campaign already has a holdout test running")
        hid = len(self.holdouts)
        rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([w.seed, 4, hid])))
        control = rng.random(w.N) < fraction
        if self._cache_day != self.t:
            self._prepare_day(self.t)
        c = self.campaigns[cid]
        h = Holdout(hid, cid, fraction, self.t, self.t + days - 1, control,
                    self._aud[c.audience].copy(), self._outside(c.audience))
        self.holdouts.append(h)
        c.holdout = h
        return hid

    def holdout_active(self, cid: int) -> bool:
        h = self.campaigns[cid].holdout
        return h is not None and h.result is None

    # --------------------------------------------------------------- one day
    def _learn_state(self, c: Campaign, t: int) -> int:
        m = self.world.market
        age = t - c.learn_start
        if c.optimize == "reach":
            return LEARNING if age < m.reach_learn_days else ACTIVE
        if not c.learn_done:
            lo = max(c.learn_start, t - m.learn_days)
            if c.conv[lo:t].sum() >= m.learn_conversions:
                c.learn_done = True
        if c.learn_done:
            return ACTIVE
        return LEARNING if age < m.learn_days else LIMITED

    def _prepare_day(self, t: int) -> None:
        w, m = self.world, self.world.market
        visited = (t - self.last_visit) <= m.retarget_window
        self._aud = {
            "broad": np.ones(w.N, dtype=bool),
            "interest": w.interest,
            "lookalike": w.lookalike,
            "retarget": visited & ((t - self.last_seen_buy) > m.retarget_window),
            "customers": self.customer.copy(),
        }
        signal = w.hotsig[min(t, w.T - 1)]        # reads after the last day reuse the last day
        self._feat = (F(m.b_visit) * visited + F(m.b_customer) * self.customer
                      + F(m.b_hot) * signal + w.score_static).astype(F)
        self._cache_day = t

    def _outside(self, audience: str) -> float:
        """People outside the shop's market who are in this audience."""
        w, m = self.world, self.world.market
        share = {"broad": 1.0, "interest": m.outside_interest, "lookalike": m.outside_lookalike}
        return w.outside * share.get(audience, 0.0)

    def audience_size(self, name: str) -> int:
        """Size as of the start of the current day. Sizes are visible to advertisers."""
        if self._cache_day != self.t:
            self._prepare_day(self.t)
        return int(self._aud[name].sum() + self._outside(name))

    def _deliver(self, t: int, c: Campaign, taken: np.ndarray) -> None:
        """One campaign buys impressions for one day.

        Open slots are ranked by score per rupee and bought from the top until the budget
        runs out. Slots of people in the market are ranked one by one. People outside the
        market are a pool whose scores and prices follow known distributions, so the number
        and cost of their slots above any cut-off has a closed form.
        """
        w, m = self.world, self.world.market
        N, S = w.N, w.S
        elig = self._aud[c.audience]
        out = self._outside(c.audience)
        h = c.holdout
        testing = h is not None and h.start <= t <= h.end
        if testing:
            elig = elig & ~h.control
            out *= 1.0 - h.fraction
        ls = self._learn_state(c, t)
        c.learn_log[t] = ls
        conv = c.optimize == "conversions"

        cand = w.avail[t] & elig[:, None]
        cand &= ~taken
        idx = np.flatnonzero(cand)
        price = w.price[t].ravel()[idx] * F(m.learn_cost[ls])
        if conv:
            noise = F(0.70710678) * (w.eps_camp[c.id % m.max_campaigns] + w.eps_day[t])
            logit = F(m.learn_strength[ls]) * self._feat + F(m.learn_noise[ls]) * noise
            key = logit[idx // S] - np.log(price)
        else:
            key = -np.log(price)

        # The pool outside the market.
        n_out = out * S * m.slot_avail * self._out_left     # open slots
        pbar = m.cpm / 1000.0 * float(w.price_cold[t]) * m.learn_cost[ls]
        sp2 = m.price_sigma ** 2
        if conv:
            st, nz = m.learn_strength[ls], m.learn_noise[ls]
            mid = st * m.outside_score - (math.log(pbar) - 0.5 * sp2)
            sd = math.sqrt((st * m.outside_score_sd) ** 2 + nz * nz + sp2)
        else:
            mid = -(math.log(pbar) - 0.5 * sp2)
            sd = m.price_sigma

        def inside(tau):          # slots of people in the market with key >= tau
            return int(np.searchsorted(neg, -tau, side="right"))

        def cost(tau):
            j = inside(tau)
            return (csum[j - 1] if j else 0.0) + n_out * pbar * _phi((mid - sp2 - tau) / sd)

        # Rank only as many slots as the budget could buy; widen if that was too few.
        budget = c.budget + 1e-9
        top = min(idx.size, int(3.0 * c.budget / pbar) + 64)
        while True:
            if top < idx.size:
                part = np.argpartition(-key, top - 1)[:top]
                order = part[np.argsort(-key[part], kind="stable")]
            else:
                order = np.argsort(-key, kind="stable")
            neg = (-key[order]).astype(np.float64)          # ascending
            csum = np.cumsum(price[order].astype(np.float64))
            if top >= idx.size or cost(-neg[-1]) > budget:
                break
            top = min(idx.size, top * 4)
        lo = min(mid - 9.0 * sd, -float(neg[-1]) if neg.size else mid) - 1.0
        hi = max(mid + 9.0 * sd, -float(neg[0]) if neg.size else mid) + 1.0
        if cost(lo) <= budget:
            tau = lo                                        # audience too small to spend the budget
        else:
            for _ in range(60):
                half = 0.5 * (lo + hi)
                if cost(half) <= budget:
                    hi = half
                else:
                    lo = half
            tau = hi
        k = inside(tau)
        imps_out = n_out * _phi((mid - tau) / sd)
        spend_out = n_out * pbar * _phi((mid - sp2 - tau) / sd)
        spend_in = float(csum[k - 1]) if k else 0.0
        if k == 0 and imps_out < 1.0:
            return

        if out > 0 and imps_out > 0:
            self._out_left = max(0.0, self._out_left - imps_out / (w.outside * S * m.slot_avail))
            share = min(1.0, imps_out / (out * S))
            reach_out = out * (1.0 - (1.0 - share) ** S)
            exp_clicks = imps_out * m.ctr * m.outside_ctr * float(w.creative_ctr[c.creative])
            clicks_out = int(exp_clicks + w.u_out[t, c.id % m.max_campaigns])
        else:
            reach_out, clicks_out = 0.0, 0
        c.spend[t] += spend_in + spend_out
        c.imps[t] += k + int(imps_out)
        c.imps_out[t] += int(imps_out)
        c.reach[t] += int(reach_out)
        c.clicks[t] += clicks_out
        if testing:
            h.spend += spend_out
        if k == 0:
            return

        win = idx[order[:k]]
        taken.ravel()[win] = True
        who = win // S
        cnt = np.bincount(who, minlength=N)
        p = np.flatnonzero(cnt)
        n0 = self.seen[c.creative][p].astype(F)
        f0 = 1.0 / (1.0 + (n0 / F(m.fatigue_half)) ** F(m.fatigue_power))
        f1 = 1.0 / (1.0 + ((n0 + 1) / F(m.fatigue_half)) ** F(m.fatigue_power))
        self.adstock[p] += (F(w.creative_lift[c.creative]) * (f0 + (cnt[p] == 2) * f1)).astype(F)
        self.seen[c.creative][p] += cnt[p].astype(np.int32)
        self.last_imp_day[p] = t
        self.last_imp_camp[p] = c.id
        fat = np.ones(N, dtype=F)
        fat[p] = f0
        pclick = w.ctr[who] * F(w.creative_ctr[c.creative]) * fat[who] * CTR_MULT[w.state[t][who]]
        clicked = w.u_click[t].ravel()[win] < pclick
        cp = np.unique(who[clicked])
        self.last_click_day[cp] = t
        self.last_click_camp[cp] = c.id
        self._pending_visits.append(cp[w.trackable[cp] & (w.u_pixvisit[t][cp] < w.pixel_rate[t])])
        c.reach[t] += p.size
        c.clicks[t] += int(clicked.sum())
        if testing:
            # Money spent on people the test analyses.
            h.spend += float(price[order[:k]][h.elig[who]].sum(dtype=np.float64))

    def _run_day(self, t: int, ads: bool) -> None:
        w, m = self.world, self.world.market
        for c in self.campaigns:
            c.budget_log[t] = c.budget if (ads and c.status == "active") else 0.0
        if ads:
            live = [c for c in self.campaigns if c.status == "active" and c.budget > 0]
            if live:
                if self._cache_day != t:
                    self._prepare_day(t)
                taken = np.zeros((w.N, w.S), dtype=bool)
                self._out_left = 1.0
                rot = t % len(live)
                for c in live[rot:] + live[:rot]:
                    self._deliver(t, c, taken)
        # Site visits are seen by the pixel and join the retargeting pool from tomorrow.
        seen = w.visit_org[t] & w.trackable & (w.u_pixvisit[t] < w.pixel_rate[t])
        self.last_visit[seen] = t
        for v in self._pending_visits:
            self.last_visit[v] = t
        self._pending_visits = []

        # Orders. Same draw as the no-ads world; ads can only raise the hazard.
        g = 1.0 - np.exp(-self.adstock / F(m.adstock_half))
        hazard = w.base[t] + (F(m.ad_effect) * g) * w.lift[t]
        buy = (w.u_buy[t] < hazard) & (t >= self.cool)
        obs = buy & w.trackable & (w.u_pix[t] < w.pixel_rate[t])
        mult = float(w.pixel_mult[t])
        b = np.flatnonzero(buy)
        if b.size:
            click_ok = (t - self.last_click_day[b]) <= m.click_window
            view_ok = (t - self.last_imp_day[b]) <= m.view_window
            camp = np.where(click_ok, self.last_click_camp[b],
                            np.where(view_ok, self.last_imp_camp[b], -1))
            att = obs[b] & (camp >= 0)
            if att.any():
                lags = w.lag[t][b]
                vals = w.aov[b]
                for cid in np.unique(camp[att]):
                    sel = att & (camp == cid)
                    c = self.campaigns[int(cid)]
                    c.conv[t] += np.bincount(lags[sel], minlength=3) * mult
                    c.value[t] += np.bincount(lags[sel], weights=vals[sel], minlength=3) * mult
            self.cool[b] = t + m.cooldown_days
            self.last_seen_buy[obs] = t
            self.customer[b] = True
        self.orders[t] = b.size
        self.revenue[t] = float(w.aov[b].sum())
        self.pix_events[t] = float(obs.sum()) * mult
        # The causal ledger: orders that exist only with ads, minus orders that exist only without.
        cf = w.buy_cf[t]
        gained, lost = buy & ~cf, cf & ~buy
        self.incr_orders[t] = int(gained.sum()) - int(lost.sum())
        self.incr_revenue[t] = float(w.aov[gained].sum()) - float(w.aov[lost].sum())

        for h in self.holdouts:
            if h.result is None and h.start <= t <= h.end:
                h.y_all[h.elig] += buy[h.elig]
                h.y_obs[h.elig] += obs[h.elig] * mult
                h.obs_total += self.pix_events[t]
                h.shop_total += b.size
                h.shop_revenue += self.revenue[t]
                if t == h.end:
                    self._close_holdout(h)
        self.adstock *= F(m.adstock_decay)
        self._cache_day = -1

    # -------------------------------------------------------------- holdouts
    def _close_holdout(self, h: Holdout) -> None:
        """Compare pixel-observed orders per person between the two groups.

        People outside the market count in both groups with zero orders, as a platform
        that cannot tell them apart would count them.
        """
        tmask = h.elig & ~h.control
        cmask = h.elig & h.control
        out_c = int(round(h.outside * h.fraction))
        out_t = int(round(h.outside)) - out_c
        nt, nc = int(tmask.sum()) + out_t, int(cmask.sum()) + out_c
        res = {"holdout_id": h.id, "campaign_id": h.campaign_id, "n_test": nt, "n_control": nc,
               "start_day": h.start - self.world.W, "end_day": h.end - self.world.W,
               "spend": round(h.spend, 2), "status": "complete"}
        if nt < 2 or nc < 2:
            res.update(status="too_small")
            h.result = res
            return
        yt, yc = h.y_obs[tmask], h.y_obs[cmask]
        mt, mc = float(yt.sum()) / nt, float(yc.sum()) / nc
        vt = (float((yt * yt).sum()) - nt * mt * mt) / (nt - 1)
        vc = (float((yc * yc).sum()) - nc * mc * mc) / (nc - 1)
        se = math.sqrt(vt / nt + vc / nc)
        cover = float(h.obs_total) / h.shop_total if h.shop_total > 0 else None
        res.update(orders_per_person_test=mt, orders_per_person_control=mc, pixel_coverage=cover)
        if cover is None or cover <= 0:
            res.update(status="no_signal")
            h.result = res
            return
        lift = (mt - mc) * nt / cover
        half = Z95 * se * nt / cover
        aov = float(h.shop_revenue) / h.shop_total
        res.update(lift_orders=lift, lift_orders_low=lift - half, lift_orders_high=lift + half,
                   lift_revenue=lift * aov,
                   iroas=(lift * aov / h.spend) if h.spend > 0 else None,
                   iroas_low=((lift - half) * aov / h.spend) if h.spend > 0 else None,
                   iroas_high=((lift + half) * aov / h.spend) if h.spend > 0 else None)
        h.result = res

    def holdout_orders(self, hid: int) -> int:
        """Privileged. All orders in the test window by people in the test group."""
        h = self.holdouts[hid]
        return int(h.y_all[h.elig & ~h.control].sum())

    # ------------------------------------------------------- agent-safe reads
    def report(self, d0: int, d1: int) -> list[dict]:
        """Platform report rows for agent days d0..d1, as known at the start of today."""
        w = self.world
        rows = []
        for c in self.campaigns:
            for d in range(d0, d1 + 1):
                t = d + w.W
                if t >= self.t or t < w.W:
                    continue
                if c.learn_log[t] < 0 and c.spend[t] == 0 and c.conv[t].sum() == 0:
                    continue
                known = min(3, self.t - t)           # lags 0..known-1 have arrived
                rows.append({
                    "day": d, "campaign_id": c.id,
                    "spend": round(float(c.spend[t]), 2),
                    "impressions": int(c.imps[t]), "reach": int(c.reach[t]), "clicks": int(c.clicks[t]),
                    "conversions": float(c.conv[t, :known].sum()),
                    "conversion_value": round(float(c.value[t, :known].sum()), 2),
                    "delivery": LEARN_NAMES[c.learn_log[t]] if c.learn_log[t] >= 0 else "not_delivering",
                })
        return rows

    def shop(self, d0: int, d1: int) -> list[dict]:
        w = self.world
        rows = []
        for d in range(d0, d1 + 1):
            t = d + w.W
            if 0 <= t < self.t:
                rows.append({"day": d, "orders": int(self.orders[t]),
                             "revenue": round(float(self.revenue[t]), 2),
                             "pixel_purchase_events": float(self.pix_events[t])})
        return rows

    def holdout_result(self, hid: int) -> dict:
        h = self.holdouts[hid]
        if h.result is None:
            return {"holdout_id": h.id, "campaign_id": h.campaign_id, "status": "running",
                    "start_day": h.start - self.world.W, "end_day": h.end - self.world.W}
        return dict(h.result)

    # ----------------------------------------------------------------- truth
    def truth(self) -> dict:
        """Privileged. Totals over the agent's days plus the tail."""
        w = self.world
        scn = w.scenario
        a, z = w.W, self.t
        spend = float(sum(c.spend[a:z].sum() for c in self.campaigns))
        claimed_conv = float(sum(c.conv[a:z].sum() for c in self.campaigns))
        claimed_rev = float(sum(c.value[a:z].sum() for c in self.campaigns))
        incr_orders = int(self.incr_orders[a:z].sum())
        incr_rev = float(self.incr_revenue[a:z].sum())
        return {
            "spend": spend,
            "claimed_conversions": claimed_conv,
            "claimed_revenue": claimed_rev,
            "platform_roas": claimed_rev / spend if spend > 0 else None,
            "true_incremental_orders": incr_orders,
            "true_incremental_revenue": incr_rev,
            "true_iroas": incr_rev / spend if spend > 0 else None,
            "true_incremental_profit": incr_rev * scn.margin - spend,
            "credit_gap_orders": claimed_conv - incr_orders,
            "credit_gap_revenue": claimed_rev - incr_rev,
            "organic_orders": int(w.cf_orders[a:z].sum()),
            "total_orders": int(self.orders[a:z].sum()),
        }

    def log_lines(self) -> list[str]:
        """Privileged day-by-day log. Deterministic text: same seed and actions, same bytes."""
        w = self.world
        out = [json.dumps({"scenario": w.scenario.key, "population": w.N, "days": w.scenario.days},
                          sort_keys=True)]
        for t in range(w.W, self.t):
            camps = []
            for c in self.campaigns:
                if c.learn_log[t] < 0 and c.conv[t].sum() == 0 and c.budget_log[t] == 0:
                    continue
                camps.append({"id": c.id, "budget": round(float(c.budget_log[t]), 2),
                              "spend": round(float(c.spend[t]), 4), "impressions": int(c.imps[t]),
                              "reach": int(c.reach[t]), "clicks": int(c.clicks[t]),
                              "impressions_outside_market": int(c.imps_out[t]),
                              "claimed": round(float(c.conv[t].sum()), 4),
                              "claimed_value": round(float(c.value[t].sum()), 2),
                              "delivery": int(c.learn_log[t])})
            out.append(json.dumps({
                "day": t - w.W, "campaigns": camps, "orders": int(self.orders[t]),
                "revenue": round(float(self.revenue[t]), 2), "no_ads_orders": int(w.cf_orders[t]),
                "incremental_orders": int(self.incr_orders[t]),
                "incremental_revenue": round(float(self.incr_revenue[t]), 2),
                "pixel_events": float(self.pix_events[t])}, sort_keys=True))
        if self.finished:
            tr = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in self.truth().items()}
            out.append(json.dumps({"truth": tr}, sort_keys=True))
        return out
