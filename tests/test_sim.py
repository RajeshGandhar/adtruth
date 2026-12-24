"""The simulator's core promises."""

import dataclasses

import numpy as np
import pytest

from adtruth.params import AUDIENCES, Market
from adtruth.scenarios import SCENARIOS
from adtruth.sim import Simulator
from adtruth.world import World

SCN = SCENARIOS["salon_500"]


def five_campaigns(world):
    sim = Simulator(world)
    for i, a in enumerate(AUDIENCES):
        sim.create_campaign(a, i % 4, "conversions", SCN.daily_budget / 5)
    return sim


@pytest.fixture(scope="module")
def world():
    return World(SCN, 7)


def test_twelve_scenarios_cover_the_budget_range():
    budgets = [s.daily_budget for s in SCENARIOS.values()]
    assert len(SCENARIOS) == 12 and min(budgets) == 300 and max(budgets) == 5000
    kinds = {e.kind for s in SCENARIOS.values() for e in s.events}
    assert {"festival", "rival", "pixel_outage", "pixel_double"} <= kinds


def test_no_ads_means_no_difference(world):
    sim = Simulator(world)
    truth = sim.finish()
    assert truth["spend"] == 0 and truth["true_incremental_orders"] == 0
    assert truth["true_incremental_revenue"] == 0.0 and truth["true_incremental_profit"] == 0.0
    assert (sim.orders == world.cf_orders).all()


def test_zero_ad_effect_gives_exactly_zero_lift_but_the_platform_still_claims():
    w = World(SCN, 7, dataclasses.replace(Market(), ad_effect=0.0))
    sim = five_campaigns(w)
    truth = sim.finish()
    assert truth["spend"] > 0
    assert truth["true_incremental_orders"] == 0 and truth["true_incremental_revenue"] == 0.0
    assert not sim.incr_orders.any() and not sim.incr_revenue.any()
    assert truth["claimed_conversions"] > 0


def test_same_seed_same_log_and_other_seed_other_log(world):
    a = five_campaigns(world); a.finish()
    b = five_campaigns(World(SCN, 7)); b.finish()
    c = five_campaigns(World(SCN, 8)); c.finish()
    assert a.log_lines() == b.log_lines()
    assert a.log_lines() != c.log_lines()


def test_ads_add_orders_and_the_ledger_balances(world):
    sim = five_campaigns(world)
    truth = sim.finish()
    assert truth["true_incremental_orders"] > 0
    assert truth["total_orders"] - truth["organic_orders"] == truth["true_incremental_orders"]
    assert truth["true_incremental_profit"] == pytest.approx(
        truth["true_incremental_revenue"] * SCN.margin - truth["spend"])


def test_a_campaign_never_spends_more_than_its_budget(world):
    sim = five_campaigns(world)
    sim.finish()
    for c in sim.campaigns:
        assert (c.spend <= SCN.daily_budget / 5 + 1e-6).all()
        assert c.spend[: world.W].sum() == 0 and c.spend[world.W + SCN.days:].sum() == 0


def test_broad_campaigns_waste_impressions_outside_the_market_and_narrow_ones_do_not(world):
    sim = Simulator(world)
    broad = sim.create_campaign("broad", 0, "reach", 100)
    retarget = sim.create_campaign("retarget", 0, "conversions", 100)
    sim.finish()
    b, r = sim.campaigns[broad], sim.campaigns[retarget]
    assert b.imps_out.sum() > 0.5 * b.imps.sum()
    assert r.imps_out.sum() == 0


def test_report_hides_late_conversions_until_they_arrive(world):
    sim = five_campaigns(world)
    for _ in range(10):
        sim.step()
    early = {(r["day"], r["campaign_id"]): r["conversions"] for r in sim.report(0, 9)}
    for _ in range(3):
        sim.step()
    late = {(r["day"], r["campaign_id"]): r["conversions"] for r in sim.report(0, 9)}
    assert all(late[k] >= early[k] for k in early)
    assert sum(late.values()) > sum(early.values())
    assert sim.report(13, 40) == []                      # nothing from today or the future


def test_big_budget_edit_restarts_learning_and_small_one_does_not(world):
    sim = Simulator(world)
    cid = sim.create_campaign("broad", 0, "conversions", 100)
    for _ in range(5):
        sim.step()
    start = sim.campaigns[cid].learn_start
    sim.update_campaign(cid, budget=110)
    assert sim.campaigns[cid].learn_start == start
    sim.update_campaign(cid, budget=200)
    assert sim.campaigns[cid].learn_start == sim.t


def test_holdout_keeps_control_people_free_of_that_campaign(world):
    sim = Simulator(world)
    cid = sim.create_campaign("interest", 0, "conversions", 300)
    hid = sim.start_holdout(cid, 0.5, 7)
    h = sim.holdouts[hid]
    for _ in range(7):
        sim.step()
    control = h.elig & h.control
    assert control.sum() > 100
    assert (sim.seen[0][control] == 0).all()             # never shown the ad
    assert (sim.seen[0][h.elig & ~h.control] > 0).any()
    res = sim.holdout_result(hid)
    assert res["status"] == "complete" and res["lift_orders_low"] < res["lift_orders"] < res["lift_orders_high"]


def test_one_holdout_at_a_time_and_no_audience_change_during_it(world):
    sim = Simulator(world)
    cid = sim.create_campaign("interest", 0, "conversions", 300)
    sim.start_holdout(cid, 0.3, 7)
    with pytest.raises(ValueError):
        sim.start_holdout(cid, 0.3, 7)
    with pytest.raises(ValueError):
        sim.update_campaign(cid, audience="broad")


def test_snapshot_is_independent(world):
    sim = five_campaigns(world)
    for _ in range(5):
        sim.step()
    twin = sim.snapshot()
    twin.update_campaign(0, status="paused")
    a, b = sim.finish(), twin.finish()
    assert a["spend"] > b["spend"]
    assert np.shares_memory(sim.world.u_buy, twin.world.u_buy)
