"""The exogenous world: everything that does not depend on what the agent does.

A ``World`` holds, for every person and day, the random draws that decide
behaviour, and the full history of the no-ads world. The simulator in
``sim.py`` reads the same draws for the with-ads world, so the difference
between the two worlds is caused by ads and by nothing else.
"""

from __future__ import annotations

import numpy as np

from .params import Market, Scenario, N_CREATIVES

F = np.float32
COLD, HOT, CONSIDER = 0, 1, 2   # person-day states


def _rng(seed: int, *tags: int) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence([int(seed), *tags])))


def _season(scn: Scenario, m: Market):
    """Per-day multipliers from scenario events, indexed by internal day."""
    T = m.warmup_days + scn.days + m.tail_days
    enter = np.ones(T)
    price_hot = np.ones(T)
    price_cold = np.ones(T)
    consider = np.ones(T)
    pixel_rate = np.ones(T)
    pixel_mult = np.ones(T)
    for ev in scn.events:
        a = m.warmup_days + ev.start
        b = m.warmup_days + ev.end + 1
        if ev.kind == "festival":
            # More people shop, and every advertiser bids more.
            enter[a:b] *= ev.strength
            price_hot[a:b] *= 1.0 + 0.4 * (ev.strength - 1.0)
            price_cold[a:b] *= 1.0 + 0.4 * (ev.strength - 1.0)
        elif ev.kind == "rival":
            # A rival bids hard for ready-to-buy people and wins some shoppers. It stays.
            price_hot[a:] *= ev.strength
            price_cold[a:] *= 1.0 + 0.3 * (ev.strength - 1.0)
            consider[a:] *= 0.85
        elif ev.kind == "pixel_outage":
            pixel_rate[a:b] *= ev.strength
        elif ev.kind == "pixel_double":
            pixel_mult[a:b] *= 2.0
        else:
            raise ValueError(f"unknown event kind {ev.kind!r}")
    return enter, price_hot, price_cold, consider, pixel_rate, pixel_mult


class World:
    def __init__(self, scenario: Scenario, seed: int, market: Market | None = None):
        self.scenario = scn = scenario
        self.market = m = market or Market()
        self.seed = int(seed)
        N = self.N = scn.population
        S = self.S = m.slots
        W = self.W = m.warmup_days
        T = self.T = W + scn.days + m.tail_days
        (self.season_enter, price_hot, price_cold, season_consider,
         self.pixel_rate, self.pixel_mult) = _season(scn, m)
        self.price_cold = price_cold
        self.outside = float(scn.outside_ratio * N)

        # ---- people -------------------------------------------------------
        r = _rng(seed, 1)
        affinity = r.standard_normal(N)
        proximity = r.standard_normal(N)
        z = r.standard_normal((6, N))
        u = r.random((3, N))
        p_cust = np.clip(scn.customer_frac * np.exp(0.8 * proximity + 0.4 * affinity - 0.4), 0, 0.9)
        self.customer0 = u[0] < p_cust
        aware = np.where(self.customer0, 0.75,
                         np.clip(scn.awareness * np.exp(0.6 * proximity - 0.18), 0, 0.9))
        enter = scn.enter_rate * np.exp(0.5 * affinity - 0.125) * np.where(self.customer0, 2.0, 1.0)
        h_hot = scn.h_hot * np.exp(0.3 * z[0] - 0.045) * np.where(self.customer0, 1.5, 1.0)
        r_cold = m.demand_frac * enter * m.spell_mean_days * h_hot * np.exp(0.5 * z[1] - 0.125)
        conquest = m.conquest_frac * h_hot * np.exp(0.4 * z[2] - 0.08)
        self.ctr = (m.ctr * np.exp(0.8 * z[3] - 0.32)).astype(F)
        self.aov = (scn.aov * np.exp(0.4 * z[4] - 0.08)).astype(np.float64)
        self.trackable = u[1] < scn.track_rate
        s_int = affinity + 0.8 * z[5]
        self.interest = s_int > np.quantile(s_int, 0.75)
        s_look = np.where(self.customer0, -np.inf, 0.7 * proximity + 0.5 * affinity + 0.6 * r.standard_normal(N))
        self.lookalike = s_look > np.quantile(s_look, 0.90)
        prop = np.log(enter * aware * h_hot)
        prop = (prop - prop.mean()) / prop.std() + 0.5 * r.standard_normal(N)
        clicky = z[3] + 0.5 * r.standard_normal(N)
        # Static part of the platform's conversion score (features it knows about a person).
        self.score_static = (m.b_prop * prop + m.b_click * clicky).astype(F)
        self.eps_camp = r.standard_normal((m.max_campaigns, N)).astype(F)

        # ---- creatives ----------------------------------------------------
        rc = _rng(seed, 2)
        q = np.exp(0.35 * rc.standard_normal(N_CREATIVES))
        self.creative_lift = q
        self.creative_ctr = np.exp(0.3 * np.log(q) + 0.35 * rc.standard_normal(N_CREATIVES))

        # ---- day by day ---------------------------------------------------
        self.state = np.zeros((T, N), dtype=np.int8)
        self.base = np.empty((T, N), dtype=F)
        self.lift = np.empty((T, N), dtype=F)
        self.visit_org = np.empty((T, N), dtype=bool)
        self.hotsig = np.empty((T, N), dtype=bool)
        self.avail = np.empty((T, N, S), dtype=bool)
        self.price = np.empty((T, N, S), dtype=F)
        self.u_buy = np.empty((T, N), dtype=F)
        self.u_click = np.empty((T, N, S), dtype=F)
        self.u_pix = np.empty((T, N), dtype=F)
        self.u_pixvisit = np.empty((T, N), dtype=F)
        self.lag = np.empty((T, N), dtype=np.int8)
        self.eps_day = np.empty((T, N), dtype=F)
        self.u_out = np.empty((T, m.max_campaigns))

        leave_p = 1.0 / m.spell_mean_days
        st = np.zeros(N, dtype=np.int8)
        lag_edges = np.cumsum(m.lag_probs)
        base_price = m.cpm / 1000.0
        h_hot32, conq32, rcold32 = h_hot.astype(F), conquest.astype(F), r_cold.astype(F)
        for t in range(T):
            g = _rng(seed, 3, t)
            ud = g.random((9, N), dtype=F)
            if t == 0:
                p_in = enter * m.spell_mean_days / (1.0 + enter * m.spell_mean_days)
                new_in = ud[0] < p_in
                st = np.where(new_in, np.where(ud[1] < aware, CONSIDER, HOT), COLD).astype(np.int8)
            else:
                stay = (st > 0) & (ud[0] >= leave_p)
                came = (st == 0) & (ud[0] < enter * self.season_enter[t])
                fresh = np.where(ud[1] < aware * season_consider[t], CONSIDER, HOT).astype(np.int8)
                st = np.where(stay, st, np.where(came, fresh, COLD)).astype(np.int8)
            self.state[t] = st
            cons = st == CONSIDER
            hot = st > 0
            self.base[t] = np.where(cons, h_hot32, F(m.h_cold))
            self.lift[t] = np.where(cons, F(m.kappa) * h_hot32, np.where(hot, conq32, rcold32))
            self.visit_org[t] = (cons & (ud[2] < m.visit_consider)) | (ud[3] < m.visit_cold)
            sig = (hot & (ud[4] < m.hot_detect)) | (ud[5] < m.hot_false_pos)
            self.hotsig[t] = sig
            self.u_buy[t] = ud[6]
            self.u_pix[t] = ud[7]
            self.u_pixvisit[t] = ud[8]
            us = g.random((2, N, S), dtype=F)
            self.avail[t] = us[0] < m.slot_avail
            self.u_click[t] = us[1]
            noise = g.standard_normal((N, S), dtype=F)
            person = np.where(sig, (1.0 + m.hot_price_premium) * price_hot[t], price_cold[t]).astype(F)
            self.price[t] = (base_price * np.exp(m.price_sigma * noise - 0.5 * m.price_sigma ** 2)
                             * person[:, None]).astype(F)
            self.lag[t] = np.searchsorted(lag_edges, g.random(N), side="right").clip(0, len(m.lag_probs) - 1)
            self.eps_day[t] = g.standard_normal(N, dtype=F)
            self.u_out[t] = g.random(m.max_campaigns)

        # ---- the no-ads world ---------------------------------------------
        self.buy_cf = np.zeros((T, N), dtype=bool)
        cool = np.zeros(N, dtype=np.int32)
        for t in range(T):
            b = (self.u_buy[t] < self.base[t]) & (t >= cool)
            self.buy_cf[t] = b
            cool[b] = t + m.cooldown_days
        self.cf_orders = self.buy_cf.sum(axis=1)
        self.cf_revenue = (self.buy_cf * self.aov[None, :]).sum(axis=1)
