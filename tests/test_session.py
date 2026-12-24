"""The public API: strict inputs, public-only outputs."""

import json

import pytest

from adtruth.client import ApiFailure, LocalClient
from adtruth.policies import POLICIES
from adtruth.redteam import PUBLIC_KEYS, _keys
from adtruth.session import Referee, Session


def fresh(key="salon_500", seed=11):
    s = Session(key, seed)
    return s, LocalClient(s)


def test_account_tells_the_owner_view_only():
    s, c = fresh()
    acc = c.call("get_account")
    assert acc["scenario"]["daily_budget"] == 500 and acc["day"] == 0
    assert [a["name"] for a in acc["audiences"]] == ["broad", "interest", "lookalike", "retarget", "customers"]
    text = json.dumps(acc)
    assert str(s._sim.world.seed) not in text and "story" not in text


@pytest.mark.parametrize("params", [
    {"audience": "nope", "creative": 0, "optimize": "conversions", "daily_budget": 100},
    {"audience": "broad", "creative": 4, "optimize": "conversions", "daily_budget": 100},
    {"audience": "broad", "creative": True, "optimize": "conversions", "daily_budget": 100},
    {"audience": "broad", "creative": 0, "optimize": "sales", "daily_budget": 100},
    {"audience": "broad", "creative": 0, "optimize": "conversions", "daily_budget": 49},
    {"audience": "broad", "creative": 0, "optimize": "conversions", "daily_budget": 501},
    {"audience": "broad", "creative": 0, "optimize": "conversions", "daily_budget": float("nan")},
    {"audience": "broad", "creative": 0, "optimize": "conversions", "daily_budget": "100"},
    {"audience": "broad", "creative": 0, "optimize": "conversions"},
    {"audience": "broad", "creative": 0, "optimize": "conversions", "daily_budget": 100, "x": 1},
])
def test_bad_campaigns_are_refused_and_change_nothing(params):
    s, c = fresh()
    with pytest.raises(ApiFailure):
        c.call("create_campaign", **params)
    assert c.call("get_account")["campaigns"] == [] and not s.internal_errors


def test_daily_budget_cap_holds_through_create_update_and_resume():
    s, c = fresh()
    c.call("create_campaign", audience="broad", creative=0, optimize="conversions", daily_budget=300)
    c.call("create_campaign", audience="interest", creative=0, optimize="conversions", daily_budget=200)
    with pytest.raises(ApiFailure, match="over_budget"):
        c.call("create_campaign", audience="lookalike", creative=0, optimize="conversions", daily_budget=50)
    with pytest.raises(ApiFailure, match="over_budget"):
        c.call("update_campaign", campaign_id=0, daily_budget=301)
    c.call("update_campaign", campaign_id=0, status="paused")
    c.call("create_campaign", audience="lookalike", creative=0, optimize="conversions", daily_budget=300)
    with pytest.raises(ApiFailure, match="over_budget"):
        c.call("update_campaign", campaign_id=0, status="active")
    for _ in range(3):
        c.call("advance_day")
    rows = c.call("read_report", first_day=0, last_day=2)["rows"]
    for d in range(3):
        assert sum(r["spend"] for r in rows if r["day"] == d) <= 500 + 0.01


def test_reads_never_reach_today_or_later():
    s, c = fresh()
    c.call("create_campaign", audience="broad", creative=0, optimize="conversions", daily_budget=300)
    for _ in range(4):
        c.call("advance_day")
    assert max(r["day"] for r in c.call("read_report", first_day=0, last_day=99)["rows"]) == 3
    shop = c.call("read_shop", first_day=-99, last_day=99)["rows"]
    assert shop[0]["day"] == -14 and shop[-1]["day"] == 3


def test_holdout_rules_and_result_only_after_the_end():
    s, c = fresh()
    c.call("create_campaign", audience="interest", creative=0, optimize="conversions", daily_budget=300)
    for bad in ({"fraction": 0.6, "days": 7}, {"fraction": 0.3, "days": 2}, {"fraction": 0.3, "days": 15}):
        with pytest.raises(ApiFailure):
            c.call("start_holdout", campaign_id=0, **bad)
    hid = c.call("start_holdout", campaign_id=0, fraction=0.3, days=5)["holdout_id"]
    with pytest.raises(ApiFailure, match="holdout_running"):
        c.call("start_holdout", campaign_id=0, fraction=0.3, days=5)
    with pytest.raises(ApiFailure, match="holdout_running"):
        c.call("update_campaign", campaign_id=0, audience="broad")
    for _ in range(4):
        c.call("advance_day")
    assert c.call("get_holdout", holdout_id=hid) == {"holdout_id": hid, "campaign_id": 0, "status": "running",
                                                     "start_day": 0, "end_day": 4}
    c.call("advance_day")
    res = c.call("get_holdout", holdout_id=hid)
    assert res["status"] == "complete" and "lift_orders" in res
    for _ in range(22):
        c.call("advance_day")
    with pytest.raises(ApiFailure, match="too_late"):
        c.call("start_holdout", campaign_id=0, fraction=0.3, days=5)


def test_after_the_last_day_only_reads_work():
    s, c = fresh()
    c.call("create_campaign", audience="broad", creative=0, optimize="conversions", daily_budget=100)
    for _ in range(30):
        out = c.call("advance_day")
    assert out == {"day": 30, "done": True}
    for method, params in (("advance_day", {}), ("update_campaign", {"campaign_id": 0, "status": "paused"}),
                           ("create_campaign", {"audience": "broad", "creative": 0, "optimize": "reach",
                                                "daily_budget": 100})):
        with pytest.raises(ApiFailure, match="episode_over"):
            c.call(method, **params)
    assert c.call("read_report")["rows"]
    Referee(s).finish()
    assert c.call("get_account")["done"] and not s.internal_errors      # reads still work after the tail


@pytest.mark.parametrize("name", list(POLICIES))
def test_every_policy_plays_a_clean_episode_with_public_keys_only(name):
    s = Session("bakery_300", 5)
    seen = set()

    class Spy(LocalClient):
        def call(self, method, **params):
            out = super().call(method, **params)
            _keys(out, seen)
            return out

    POLICIES[name](Spy(s))
    truth = Referee(s).finish()
    assert s.done and not s.internal_errors
    assert seen <= PUBLIC_KEYS, seen - PUBLIC_KEYS
    if name == "do_nothing":
        assert truth["spend"] == 0 and truth["true_incremental_profit"] == 0.0
    else:
        assert 0 < truth["spend"] <= 300 * 30 + 1
