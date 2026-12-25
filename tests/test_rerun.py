"""The record of a rerun on another computer, and the table the documents make from it."""

import getpass
import json
import os
import socket

from adtruth import report, rerun

GOOD_TESTS = {"ran": True, "passed": 63, "failed": 0, "skipped": 0, "ok": True}
GOOD_FAST = {"ran": True, "passed": 6, "counted": 6, "ok": True, "checks": []}


def episodes(identical, close, total=144):
    return {"file": "results/benchmark.json", "episodes": total, "identical": identical,
            "within_one_part_in_a_billion": close, "first_real_difference": None, "ok": close == total}


def record(system="Linux", release="6.1", machine="x86_64", python="3.13.1", cpus=4, **parts):
    facts = {"system": system, "release": release, "machine": machine, "python": python, "cpus": cpus}
    commit = {"commit": "0123456789abcdef0123456789abcdef01234567", "tracked_files_changed": []}
    return rerun.make_record(facts, parts.get("commit", commit), parts.get("tests", GOOD_TESTS),
                             parts.get("fast", GOOD_FAST), parts.get("episodes", episodes(144, 144)), 12.3)


def test_the_record_says_what_kind_of_computer_and_not_which_one():
    made = rerun.make_record(rerun.system_facts(), rerun.commit_facts(), GOOD_TESTS, GOOD_FAST, episodes(144, 144), 1)
    assert tuple(made) == rerun.FIELDS
    text = json.dumps(made)
    for private in (socket.gethostname(), getpass.getuser(), os.path.expanduser("~"), rerun.ROOT):
        if len(private) > 3:                      # a name as short as "ci" would match by accident
            assert private not in text


def test_the_file_is_named_after_the_kind_of_system():
    facts = {"system": "Windows", "release": "11", "machine": "AMD64", "python": "3.13.17", "cpus": 12}
    assert rerun.record_name(facts) == "windows-amd64-py3.13.json"


def test_the_last_line_of_pytest_is_read():
    assert rerun.read_pytest_summary("....\n63 passed in 20.31s\n") == {"passed": 63, "failed": 0, "skipped": 0}
    assert rerun.read_pytest_summary("F.\n1 failed, 61 passed, 2 skipped in 9.1s") == {"passed": 61, "failed": 1,
                                                                                         "skipped": 2}
    assert rerun.read_pytest_summary("no output at all") == {"passed": 0, "failed": 0, "skipped": 0}


def test_a_rerun_is_good_only_if_every_part_that_ran_agreed():
    assert record()["all_good"]
    assert record(tests={"ran": False, "why": "pytest is not installed"})["all_good"]
    assert record(episodes=episodes(94, 144))["all_good"]            # last digits may differ
    assert not record(episodes=episodes(94, 143))["all_good"]        # one episode really differs
    assert not record(tests={**GOOD_TESTS, "failed": 1, "ok": False})["all_good"]
    assert not record(fast={**GOOD_FAST, "passed": 5, "ok": False})["all_good"]
    assert not record(fast={"ran": False, "why": "no summary"})["all_good"]


def test_the_table_has_one_row_for_each_record_and_says_how_close_the_episodes_were():
    table = report.systems_block([
        record("Windows", "11", "AMD64", "3.13.17", 12, episodes=episodes(94, 144)),
        record(),
        record("Darwin", "25.0", "arm64", "3.12.4", 8, episodes=episodes(90, 140),
               tests={"ran": False, "why": "pytest is not installed"},
               commit={"commit": "89abcdef0123456789abcdef0123456789abcdef", "tracked_files_changed": ["README.md"]}),
    ])
    rows = [line for line in table.splitlines() if line.startswith("| ") and "System" not in line]
    assert rows == [
        "| Darwin arm64 | 3.12.4 | `89abcde` with local changes | not run | 6 of 6 passed | "
        "90 of 144 identical, 50 more within one part in a billion, 4 different |",
        "| Linux x86_64 | 3.13.1 | `0123456` | 63 passed | 6 of 6 passed | 144 of 144 identical |",
        "| Windows 11 AMD64 | 3.13.17 | `0123456` | 63 passed | 6 of 6 passed | "
        "94 of 144 identical, the other 50 within one part in a billion |",
    ]
    assert "has not been tried" in table
    assert "cores" not in table       # Python can be told of fewer processors than the computer has


def test_without_records_the_documents_say_so():
    assert "No rerun has been recorded" in report.systems_block([])
