"""Run the checks again on this computer and record how they ended.

    python -m adtruth.rerun               # unit tests, fast checks, published episodes
    python -m adtruth.rerun --no-tests    # without the unit tests

Writes one file, results/reruns/<system>-<machine>-py<version>.json: which system this
is, which commit was run, and how each part ended. `python -m adtruth.report` turns the
files in results/reruns/ into the table "Run again on other computers" in the README, so
a system is listed there only if this script ran on it.

The file names no computer, no user and no folder.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
import time

from . import console_utf8
from .evaluate import compare, run_benchmark
from .seeds import PUBLIC_SALT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "results", "reruns")
PUBLISHED = os.path.join("results", "benchmark.json")
FIELDS = ("system", "release", "machine", "python", "cpus", "date", "commit", "tracked_files_changed",
          "tests", "fast_checks", "episodes", "seconds", "all_good")


def system_facts() -> dict:
    """What kind of computer this is. Deliberately not its name.

    `cpus` is the number of processors Python was told about. PYTHON_CPU_COUNT and
    `-X cpu_count` can make that smaller than the computer has, so the documents do not
    print it as a fact about the computer.
    """
    return {"system": platform.system(), "release": platform.release(), "machine": platform.machine(),
            "python": platform.python_version(), "cpus": os.cpu_count()}


def record_name(facts: dict) -> str:
    major_minor = ".".join(facts["python"].split(".")[:2])
    return f"{facts['system']}-{facts['machine']}-py{major_minor}.json".lower()


def _git(*args: str) -> str | None:
    try:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def commit_facts() -> dict:
    """The commit that was run, and the tracked files that differ from it."""
    changed = _git("status", "--porcelain", "--untracked-files=no")
    return {"commit": _git("rev-parse", "HEAD"),
            "tracked_files_changed": None if changed is None else [line[3:] for line in changed.splitlines()]}


def read_pytest_summary(text: str) -> dict:
    """Counts from the last line pytest prints, such as '63 passed, 1 skipped in 20.31s'."""
    last = ([line for line in text.splitlines() if re.search(r"\b(passed|failed|error|errors|no tests ran)\b", line)]
            or [""])[-1]

    def count(word: str) -> int:
        found = re.search(rf"(\d+) {word}", last)
        return int(found.group(1)) if found else 0

    return {"passed": count("passed"), "failed": count("failed") + count("errors?"), "skipped": count("skipped")}


def run_tests() -> dict:
    if importlib.util.find_spec("pytest") is None:
        return {"ran": False, "why": "pytest is not installed"}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    counts = read_pytest_summary(done.stdout)
    return {"ran": True, **counts, "ok": done.returncode == 0 and counts["passed"] > 0 and counts["failed"] == 0}


def run_fast_checks() -> dict:
    done = subprocess.run([sys.executable, os.path.join(ROOT, "verify.py"), "--fast"], cwd=ROOT)
    path = os.path.join(ROOT, "results", "fast", "verify.json")
    if not os.path.exists(path):
        return {"ran": False, "why": f"verify.py --fast ended with status {done.returncode} and wrote no summary"}
    with open(path, encoding="utf-8") as f:
        summary = json.load(f)
    counted = [c for c in summary["checks"] if c["verdict"] != "INFO"]
    return {"ran": True, "passed": sum(c["verdict"] == "PASS" for c in counted), "counted": len(counted),
            "ok": done.returncode == 0 and bool(summary["all_pass"]),
            "checks": [{"check": c["check"], "title": c["title"], "verdict": c["verdict"]} for c in summary["checks"]]}


def run_episodes(workers: int) -> dict:
    """Play the published baseline episodes again and set them against results/benchmark.json."""
    with open(os.path.join(ROOT, PUBLISHED), encoding="utf-8") as f:
        seeds = json.load(f)["meta"]["seeds_per_scenario"]
    res = run_benchmark(None, seeds, PUBLIC_SALT, False, workers,
                        progress=lambda n, m: print(f"  {n}/{m} scenario-seed cells done", flush=True))
    got = compare(res, os.path.join(ROOT, PUBLISHED))
    first = got["first_difference"]
    return {"file": PUBLISHED.replace(os.sep, "/"), "episodes": got["episodes"], "identical": got["identical"],
            "within_one_part_in_a_billion": got["close"],
            "first_real_difference": None if first is None else {"episode": list(first["episode"]),
                                                               "values": sorted(first["values"])},
            "ok": bool(got["episodes"]) and got["close"] == got["episodes"]}


def make_record(facts: dict, commit: dict, tests: dict, fast: dict, episodes: dict, seconds: float) -> dict:
    good = all(part.get("ok", False) for part in (fast, episodes)) and (tests.get("ok", False) or not tests["ran"])
    return {**facts, "date": time.strftime("%Y-%m-%d", time.gmtime()), **commit, "tests": tests,
            "fast_checks": fast, "episodes": episodes, "seconds": round(seconds), "all_good": good}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-tests", action="store_true", help="leave the unit tests out")
    ap.add_argument("--workers", type=int, default=1,
                    help="processes for the published episodes; 1 keeps memory low (default)")
    ap.add_argument("--out", default=None, help="where to write the record; default is results/reruns/<system>.json")
    a = ap.parse_args(argv)
    console_utf8()
    t0 = time.time()
    facts = system_facts()
    commit = commit_facts()
    print(f"Running the checks again on {facts['system']} {facts['release']} {facts['machine']}, "
          f"Python {facts['python']}", flush=True)

    if a.no_tests:
        tests = {"ran": False, "why": "left out with --no-tests"}
    else:
        print("1 of 3: unit tests ...", flush=True)
        tests = run_tests()
    print("2 of 3: fast checks ...", flush=True)
    fast = run_fast_checks()
    print("3 of 3: the published episodes ...", flush=True)
    episodes = run_episodes(a.workers)

    record = make_record(facts, commit, tests, fast, episodes, time.time() - t0)
    out = a.out or os.path.join(OUT_DIR, record_name(facts))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(record, f, indent=1)
        f.write("\n")

    print()
    print("unit tests:         " + (f"{tests['passed']} passed, {tests['failed']} failed" if tests["ran"]
                                    else f"not run ({tests['why']})"))
    print("fast checks:        " + (f"{fast['passed']} of {fast['counted']} passed" if fast["ran"]
                                    else f"not run ({fast['why']})"))
    print(f"published episodes: {episodes['identical']} of {episodes['episodes']} identical, "
          f"{episodes['within_one_part_in_a_billion']} of {episodes['episodes']} within one part in a billion")
    print(f"wrote {os.path.relpath(out, ROOT)} in {record['seconds']} s. "
          f"{'Everything agreed.' if record['all_good'] else 'NOT everything agreed.'}")
    return 0 if record["all_good"] else 1


if __name__ == "__main__":
    sys.exit(main())
