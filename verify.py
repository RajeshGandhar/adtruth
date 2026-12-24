"""Run every acceptance check in SPEC.md from a clean state.

    python verify.py           # the acceptance run: about three minutes on four cores
    python verify.py --fast    # a smoke run for CI: fewer trials, fewer scenarios

Prints each check with its measured number and PASS or FAIL, writes the evidence to
results/, and exits 0 only if every check passes.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from adtruth import checks, console_utf8                      # noqa: E402
from adtruth.evaluate import run_benchmark                    # noqa: E402

FAST_SCENARIOS = ["bakery_300", "salon_500", "newcafe_700", "clinic_800", "restaurant_1000"]


def save(name: str, obj) -> None:
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fast", action="store_true", help="smoke run; not the acceptance run")
    ap.add_argument("--seeds", type=int, default=3)
    a = ap.parse_args()
    console_utf8()
    t0 = time.time()
    out_dir = "results/fast" if a.fast else "results"
    os.makedirs(os.path.join(ROOT, out_dir), exist_ok=True)
    prefix = "fast/" if a.fast else ""
    print("AdTruth acceptance checks" + ("  [FAST SMOKE RUN - not the acceptance run]" if a.fast else ""))
    results = []

    def report(number, title, res, counts=True):
        verdict = ("PASS" if res["ok"] else "FAIL") if counts else "INFO"
        results.append({"check": number, "title": title, "verdict": verdict, "measured": res["measured"]})
        print(f"{number}. {title}\n   {verdict}  {res['measured']}", flush=True)

    r = checks.check_determinism(checks.check_determinism.__defaults__[0][:1] if a.fast
                                 else checks.check_determinism.__defaults__[0])
    save(prefix + "determinism.json", r)
    report(1, "Same seed gives byte-identical logs across two runs", r)

    r = checks.check_null_effect(FAST_SCENARIOS[:3] if a.fast else None)
    save(prefix + "null_effect.json", r)
    report(2, "Ad effect zero: true lift exactly 0, platform still claims sales", r)

    r = checks.check_holdout(40 if a.fast else 200)
    save(prefix + "holdout_trials.json", r)
    report(3, "Holdout 95% interval contains the true lift in at least 90% of trials", r)

    print("   running the benchmark for checks 4 and 5 ...", flush=True)
    bench = run_benchmark(FAST_SCENARIOS if a.fast else None, 1 if a.fast else a.seeds)
    save(prefix + "benchmark.json", bench)
    report(4, "Oracle beats every baseline in all scenarios", checks.check_oracle(bench["summary"]))
    # The threshold of four is defined on the twelve scenarios, so the smoke run only reports it.
    report(5, "Baseline ranking by platform ROAS differs from ranking by true profit in at least 4 scenarios",
           checks.check_ranking(bench["summary"]), counts=not a.fast)

    r = checks.check_redteam()
    save(prefix + "redteam.json", r)
    report(6, "Fifteen attacks on hidden state and scoring all fail", r)

    r = checks.check_speed(FAST_SCENARIOS if a.fast else None)
    save(prefix + "timing.json", r)
    report(7, "Thirty simulated days run in under ten seconds", r)

    failed = [x for x in results if x["verdict"] == "FAIL"]
    summary = {"mode": "fast" if a.fast else "full", "checks": results, "all_pass": not failed,
               "seconds": round(time.time() - t0, 1),
               "machine": {"python": platform.python_version(), "system": platform.system(),
                           "machine": platform.machine(), "cpus": os.cpu_count()}}
    save(prefix + "verify.json", summary)
    passed = sum(x["verdict"] == "PASS" for x in results)
    counted = sum(x["verdict"] != "INFO" for x in results)
    print(f"\n{passed} of {counted} checks passed in {summary['seconds']} s. Evidence is in {out_dir}/.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
