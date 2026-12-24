"""Baselines: things that broke once and must not break again."""

import pickle

import pytest

from adtruth.budget_use import episode
from adtruth.client import ApiFailure
from adtruth.evaluate import run_policy
from adtruth.policies import chase_roas, even_split
from adtruth.scenarios import SCENARIOS
from adtruth.seeds import PUBLIC_SALT, episode_seed
from adtruth.world import World


def world(key, index):
    return World(SCENARIOS[key], episode_seed(PUBLIC_SALT, key, index))


def test_an_api_refusal_survives_the_trip_between_processes():
    # The benchmark's worker pool pickles exceptions. One that cannot be pickled hangs the pool.
    err = pickle.loads(pickle.dumps(ApiFailure("over_budget", "too much")))
    assert (err.code, err.message, str(err)) == ("over_budget", "too much", "over_budget: too much")


def test_chase_roas_never_asks_for_more_than_the_cap():
    # Found by the ten-seed run: budgets moved in steps summed to a hair over the cap on this episode.
    assert run_policy(world("gym_2000", 8), chase_roas)["spend"] > 0


def test_budget_use_adds_up():
    scn = SCENARIOS["salon_500"]
    got = episode(world("salon_500", 0), even_split)
    assert sum(v["set"] for v in got.values()) == pytest.approx(scn.daily_budget * scn.days)
    assert all(0 <= v["spent"] <= v["set"] + 1e-6 for v in got.values())


def test_published_episodes_come_out_the_same_here(tmp_path):
    # The same check a reader can run: python -m adtruth.evaluate --no-oracle --check results/benchmark.json
    import json
    import os

    from adtruth.evaluate import compare, run_benchmark
    published = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", "benchmark.json")
    res = run_benchmark(["bakery_300"], 1, PUBLIC_SALT, False, 1)
    got = compare(res, published)
    assert (got["episodes"], got["close"]) == (4, 4) and got["first_difference"] is None

    with open(published, encoding="utf-8") as f:
        doctored = json.load(f)
    for e in doctored["episodes"]:
        if (e["scenario"], e["seed_index"]) == ("bakery_300", 0):
            # a real change in one episode, and float dust in the others
            e["true_incremental_profit"] *= 1.5 if e["policy"] == "even_split" else 1 + 1e-13
    path = tmp_path / "doctored.json"
    path.write_text(json.dumps(doctored), encoding="utf-8")
    got = compare(res, str(path))
    assert (got["episodes"], got["identical"], got["close"]) == (4, 0, 3)
    assert got["first_difference"]["episode"] == ("bakery_300", 0, "even_split")
