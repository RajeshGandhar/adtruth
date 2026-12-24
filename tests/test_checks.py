"""Small versions of the acceptance checks, plus the pieces around them."""

import asyncio
import json
import types

import numpy as np
import pytest

from adtruth import checks
from adtruth.evaluate import run_benchmark
from adtruth.oracle import schedule, search
from adtruth.scenarios import SCENARIOS
from adtruth.seeds import PUBLIC_SALT, episode_seed
from adtruth.session import Session
from adtruth.world import World


def test_seeds_depend_on_salt_scenario_and_index():
    a = episode_seed(PUBLIC_SALT, "salon_500", 0)
    assert a == episode_seed(PUBLIC_SALT, "salon_500", 0)
    assert len({a, episode_seed(PUBLIC_SALT, "salon_500", 1), episode_seed(PUBLIC_SALT, "bakery_300", 0),
                episode_seed(b"other", "salon_500", 0)}) == 4


def test_null_effect_check_on_two_scenarios():
    r = checks.check_null_effect(["bakery_300", "newcafe_700"])
    assert r["ok"] and all(x["true_incremental_orders"] == 0 for x in r["runs"])


def test_holdout_trials_are_seeded_and_mostly_cover_the_truth():
    rows = [checks.holdout_trial(i) for i in range(12)]
    assert rows[3] == checks.holdout_trial(3)
    assert sum(r["covered"] for r in rows) >= 10


def test_red_team_blocks_every_attack_and_catches_every_planted_hole():
    r = checks.check_redteam()
    assert r["attacks_blocked"] == 15 and r["planted_holes_caught"] == 15, r


def test_speed_check():
    assert checks.check_speed(["salon_500"])["ok"]


def test_oracle_plan_is_legal_and_never_worse_than_doing_nothing():
    w = World(SCENARIOS["bakery_300"], episode_seed(PUBLIC_SALT, "bakery_300", 0))
    found = search(w)
    assert found["true_incremental_profit"] >= 0 and found["rollouts"] > 20
    sched = schedule(found["plan"], w.scenario, w.market.min_budget)
    for calls in sched.values():
        live = [p["daily_budget"] for m, p in calls if "daily_budget" in p]
        assert all(b >= 50 for b in live) and sum(live) <= 300 + 1e-6


def test_benchmark_summary_shape_on_one_small_cell():
    res = run_benchmark(["bakery_300"], seeds=1, workers=1)
    s = res["summary"]
    cell = s["by_scenario"]["bakery_300"]
    assert set(cell) >= {"even_split", "chase_roas", "ts_platform", "ts_holdout", "oracle", "_ranking"}
    assert cell["oracle"]["profit_mean"] >= max(cell[p]["profit_mean"] for p in
                                                 ("even_split", "chase_roas", "ts_platform", "ts_holdout"))
    assert cell["even_split"]["regret_mean"] == pytest.approx(
        cell["oracle"]["profit_mean"] - cell["even_split"]["profit_mean"])
    json.dumps(res)                                     # everything is plain JSON


def test_gym_env_passes_the_checker_and_runs_an_episode():
    from gymnasium.utils.env_checker import check_env
    from adtruth.env import AdTruthEnv
    env = AdTruthEnv("bakery_300", reveal_truth=True)
    check_env(env, skip_render_check=True)
    obs, _ = env.reset(seed=1)
    again, _ = env.reset(seed=1)
    assert np.array_equal(obs, again)
    done, info = False, {}
    while not done:
        obs, reward, done, _, info = env.step(env.action_space.sample())
        assert env.observation_space.contains(obs) and np.isfinite(reward)
    assert info["day"] == 30 and "true_incremental_profit" in info["truth"]


def test_mcp_server_exposes_the_public_api_and_nothing_else():
    from mcp import Client
    from adtruth.mcp_server import build_server

    async def go():
        async with Client(build_server(Session("bakery_300", 3))) as c:
            names = sorted(t.name for t in (await c.list_tools()).tools)
            made = await c.call_tool("create_campaign", {"audience": "broad", "creative": 0,
                                                         "optimize": "conversions", "daily_budget": 100})
            bad = await c.call_tool("create_campaign", {"audience": "broad", "creative": 0,
                                                        "optimize": "conversions", "daily_budget": 9999})
            day = await c.call_tool("advance_day", {})
            return names, made.content[0].text, bad.content[0].text, day.content[0].text
    names, made, bad, day = asyncio.run(go())
    assert names == sorted(["get_account", "create_campaign", "update_campaign", "start_holdout",
                            "get_holdout", "read_report", "read_shop", "advance_day"])
    assert json.loads(made) == {"campaign_id": 0}
    assert json.loads(bad)["error"]["code"] == "out_of_range"
    assert json.loads(day) == {"day": 1, "done": False}


# ---- the optional model evaluation, driven by a scripted stand-in for the API ----

def _reply(calls, tokens=(1000, 100)):
    blocks = [types.SimpleNamespace(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(calls)]
    return types.SimpleNamespace(content=blocks, stop_reason="tool_use" if calls else "end_turn",
                                 usage=types.SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1],
                                                             cache_creation_input_tokens=0,
                                                             cache_read_input_tokens=0))


class ScriptedModel:
    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self._create))
        self.messages = types.SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        return self.script.pop(0)


def test_model_loop_plays_an_episode_with_a_scripted_model(tmp_path):
    from adtruth.llm_agent import Spend, play_episode
    script = [_reply([("get_account", {})]),
              _reply([("create_campaign", {"audience": "interest", "creative": 1, "optimize": "conversions",
                                           "daily_budget": 100}),
                      ("create_campaign", {"audience": "interest", "creative": 1, "optimize": "conversions",
                                           "daily_budget": 99999})]),
              _reply([]),                                   # the model stops talking; the loop nudges it
              _reply([("advance_days", {"days": 10})]), _reply([("read_report", {})]),
              _reply([("advance_days", {"days": 10})]), _reply([("advance_days", {"days": 10})])]
    model = ScriptedModel(script)
    session = Session("bakery_300", 3)
    spend = Spend(str(tmp_path / "spend.json"), cap_usd=5.0, price_in=4.0, price_out=20.0)
    info = play_episode(model, "claude-opus-5-6", session, spend)
    assert info == {"status": "finished", "requests": 7, "day_reached": 30} and session.done
    assert spend.spent == pytest.approx(7 * (1000 * 4 + 100 * 20) / 1e6)
    assert json.loads((tmp_path / "spend.json").read_text(encoding="utf-8"))["requests"] == 7
    history = model.requests[-1]["messages"]                 # one list, grown in place by the loop
    results = next(m["content"] for m in history if isinstance(m["content"], list) and len(m["content"]) == 2
                   and isinstance(m["content"][0], dict))    # the replies to the two creates
    assert "is_error" not in results[0] and results[1]["is_error"] is True
    assert model.requests[0]["fallbacks"] == "default" and model.requests[0]["model"] == "claude-opus-5-6"


def test_model_loop_stops_before_crossing_the_cost_cap(tmp_path):
    from adtruth.llm_agent import Spend, play_episode
    model = ScriptedModel([_reply([("get_account", {})], tokens=(200000, 1000))] * 5)
    spend = Spend(str(tmp_path / "spend.json"), cap_usd=2.0, price_in=4.0, price_out=20.0)
    info = play_episode(model, "claude-opus-5-6", Session("bakery_300", 3), spend)
    assert info["status"] == "stopped: cost cap" and spend.spent <= 2.0 and len(model.requests) < 5


def test_model_evaluation_is_marked_not_run_without_a_key(tmp_path, monkeypatch):
    from adtruth import llm_agent
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "model_eval.json"
    assert llm_agent.main(["--run", "--out", str(out)]) == 0
    with open(out, encoding="utf-8") as f:
        assert json.load(f)["status"] == "not run"
