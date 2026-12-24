"""The documents may only show numbers that the scripts produced."""

import os
import re

import pytest

from adtruth import report
from adtruth.scenarios import SCENARIOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("doc", report.DOCS)
def test_marked_blocks_match_the_results_files(doc):
    # If this fails, someone edited a number by hand or forgot `python -m adtruth.report`.
    want = report.build_blocks()
    got = report.marked(os.path.join(ROOT, doc))
    assert got, f"{doc} has no marked blocks"
    for name, text in got.items():
        assert text == want[name].strip("\n"), f"{doc}: block '{name}' is out of date"


def test_the_scenario_table_in_the_readme_matches_the_code():
    rows = re.findall(r"^\| ([^|]+) \| ₹([\d,]+) \| ([\d.]+) \|", read("README.md"), flags=re.M)
    table = {title.strip(): (float(budget.replace(",", "")), float(roas)) for title, budget, roas in rows}
    assert len(table) == len(SCENARIOS)
    for scn in SCENARIOS.values():
        budget, roas = table[scn.title]
        assert budget == scn.daily_budget
        assert roas == pytest.approx(1.0 / scn.margin, abs=0.005)


def test_no_number_claims_outside_the_marked_blocks_of_the_readme():
    # Results belong in the marked blocks. Outside them the README may state design facts only,
    # so no rupee amount and no percentage may appear there, apart from the scenario table.
    body = read("README.md")
    for name in report.DOC_BLOCKS:
        a, b = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
        if a in body:
            body = body[: body.index(a)] + body[body.index(b) + len(b):]
    body = re.sub(r"^\| [^|]+ \| ₹[\d,]+ \| [\d.]+ \|.*$", "", body, flags=re.M)
    body = body.replace("95% interval", "")          # the confidence level is part of the design
    assert not re.findall(r"₹\s?\d|\d\s?%|\b\d+ of \d+\b", body)
