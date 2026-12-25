"""A finished episode must give its memory back at once, not when the cycle collector next runs."""
import gc
import weakref

from adtruth.evaluate import run_cell
from adtruth.seeds import PUBLIC_SALT
from adtruth.session import Session
from adtruth.world import World


def test_a_dropped_session_frees_its_world_without_the_cycle_collector():
    gc.collect()
    gc.disable()
    try:
        session = Session("bakery_300", 1)
        assert session.call("get_account")["ok"]
        assert session.call("advance_day")["ok"]
        world = weakref.ref(session._sim.world)
        del session
        assert world() is None, "something still points at the world of a session that is gone"
    finally:
        gc.enable()


def test_a_finished_benchmark_cell_leaves_no_world_behind():
    gc.collect()
    gc.disable()
    try:
        before = sum(isinstance(thing, World) for thing in gc.get_objects())
        rows = run_cell(("bakery_300", 0, PUBLIC_SALT, False))
        after = sum(isinstance(thing, World) for thing in gc.get_objects())
    finally:
        gc.enable()
    assert len(rows) == 4
    assert after == before, f"{after - before} world(s) survive a finished cell"
