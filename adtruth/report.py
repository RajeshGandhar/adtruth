"""Turn the files in results/ into the README chart and the numbers shown in the documents.

    python -m adtruth.report

Reads results/benchmark.json, results/verify.json and results/holdout_trials.json (and
results/benchmark_10seeds.json, results/budget_use.json and the files in results/reruns/ when they
exist). Writes results/headline.png and results/tables.md, and refreshes the marked blocks in
README.md and REPORT.md, so every number shown there comes from a results file.
"""

from __future__ import annotations

import json
import os

from . import console_utf8
from .policies import BASELINES
from .replay import LABELS
from .scenarios import SCENARIOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
DOCS = ("README.md", "REPORT.md")
DOC_BLOCKS = ("headline", "checks", "results", "seeds", "holdout", "budget", "systems")

# Chart colours: one hue, two shades, from the palette in the dataviz notes (DECISIONS.md).
TRUE_BLUE, CLAIM_BLUE = "#0f4a96", "#84b9f3"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def rupees(x: float) -> str:
    return ("-" if x < 0 else "") + "₹" + f"{abs(x):,.0f}"


def times(n: int) -> str:
    return {0: "never", 1: "once", 2: "twice"}.get(n, f"{n} times")


def pooled(bench: dict) -> list[dict]:
    """Per scenario, over the four baselines and all seeds: what was claimed and what was true."""
    rows = []
    for key, scn in SCENARIOS.items():
        eps = [e for e in bench["episodes"] if e["scenario"] == key and e["policy"] in BASELINES]
        if not eps:
            continue
        spend = sum(e["spend"] for e in eps)
        rows.append({"key": key, "title": scn.title, "budget": scn.daily_budget,
                     "break_even": 1.0 / scn.margin,
                     "claimed": sum(e["claimed_revenue"] for e in eps) / spend,
                     "true": sum(e["true_incremental_revenue"] for e in eps) / spend})
    return rows


def headline_chart(bench: dict, path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    rows = pooled(bench)
    ratio = bench["summary"]["claimed_per_true_rupee"]
    n_eps = sum(1 for e in bench["episodes"] if e["policy"] in BASELINES)
    seeds = bench["meta"]["seeds_per_scenario"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(10.6, 6.4), dpi=160)
    fig.patch.set_facecolor("white")
    ys = list(range(len(rows)))[::-1]
    xmax = max(max(r["claimed"], r["true"], r["break_even"]) for r in rows)
    xlim = (int(xmax / 2) + 1) * 2
    for x in range(0, xlim + 1, 2):
        ax.axvline(x, color=GRID, lw=0.8, zorder=0)
    for y, r in zip(ys, rows):
        ax.plot([r["true"], r["claimed"]], [y, y], color=AXIS, lw=2, solid_capstyle="round", zorder=1)
        ax.plot([r["break_even"]] * 2, [y - 0.27, y + 0.27], color=INK2, lw=1.5, zorder=2)
        ax.scatter([r["claimed"]], [y], s=64, color=CLAIM_BLUE, edgecolor="white", linewidth=2, zorder=3)
        ax.scatter([r["true"]], [y], s=64, color=TRUE_BLUE, edgecolor="white", linewidth=2, zorder=4)
        ax.text(xlim + 0.45, y, f"{r['claimed'] / r['true']:.1f}×", va="center", ha="left", color=INK, fontsize=10)
    ax.text(xlim + 0.45, len(rows) - 0.42, "reported\n÷ caused", va="bottom", ha="left", color=INK2,
            fontsize=8.5, linespacing=1.25)
    ax.set_yticks(ys)
    ax.set_yticklabels([f"{r['title']}  ·  ₹{r['budget']:,.0f}/day" for r in rows], color=INK, fontsize=9.5)
    ax.set_xlim(0, xlim)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.set_xticks(range(0, xlim + 1, 2))
    ax.tick_params(axis="x", colors=INK2, length=0, labelsize=9)
    ax.tick_params(axis="y", length=0, pad=8)
    ax.set_xlabel("Rupees of sales per rupee of ad spend", color=INK2, fontsize=9.5, labelpad=8)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    handles = [Line2D([], [], marker="o", ls="", color=TRUE_BLUE, markersize=8, markeredgecolor="white",
                      markeredgewidth=1.5, label="Sales the ads caused (hidden truth)"),
               Line2D([], [], marker="o", ls="", color=CLAIM_BLUE, markersize=8, markeredgecolor="white",
                      markeredgewidth=1.5, label="Sales the platform reported"),
               Line2D([], [], marker="|", ls="", color=INK2, markersize=11, markeredgewidth=1.5,
                      label="Break-even for that shop's margin")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.045, 0.895), ncol=3, frameon=False,
               fontsize=9, labelcolor=INK2, handletextpad=0.3, columnspacing=1.6)
    fig.text(0.05, 0.955, f"The platform reported ₹{ratio:.2f} of sales for every ₹1 that ads caused",
             fontsize=14.5, fontweight="bold", color=INK, ha="left", va="center")
    fig.text(0.05, 0.915, f"Simulated shops. Four baseline policies, {len(rows)} scenarios, {seeds} seeds each "
                          f"({n_eps} episodes). Every number is synthetic.",
             fontsize=9.5, color=INK2, ha="left", va="center")
    fig.subplots_adjust(left=0.385, right=0.9, top=0.83, bottom=0.1)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_counts(bench: dict) -> dict:
    """What the chart shows, as counts: where the average baseline stands against break-even."""
    rows = pooled(bench)
    return {"scenarios": len(rows),
            "true_below_break_even": sum(r["true"] < r["break_even"] for r in rows),
            "claimed_above_break_even": sum(r["claimed"] > r["break_even"] for r in rows),
            "platform_under_reports_in": sum(r["claimed"] < r["true"] for r in rows)}


def totals(summary: dict, names) -> dict:
    """Mean profit per scenario, summed over the scenarios, per policy."""
    return {n: sum(c[n]["profit_mean"] for c in summary["by_scenario"].values() if n in c) for n in names}


def headline_block(bench: dict, extra: dict) -> str:
    s = bench["summary"]
    return (f"Across four simple budget policies, {extra['scenarios']} simulated shops and "
            f"{bench['meta']['seeds_per_scenario']} seeds each, the ad platform reported "
            f"**₹{s['claimed_per_true_rupee']:.2f} of sales for every ₹1 of sales the ads caused**. "
            f"Going by the platform's report, the average policy was above break-even in "
            f"{extra['claimed_above_break_even']} of {extra['scenarios']} shops. "
            f"In truth it was below break-even in {extra['true_below_break_even']} of {extra['scenarios']}.\n")


def checks_block(verify: dict) -> str:
    out = ["| # | Check | Result | Measured |\n|---|---|---|---|"]
    for c in verify["checks"]:
        out.append(f"| {c['check']} | {c['title']} | {c['verdict']} | {c['measured']} |")
    m = verify["machine"]
    out.append(f"\nFrom `results/verify.json`: {'all checks passed' if verify['all_pass'] else 'NOT all checks passed'} "
               f"in {verify['seconds']:.0f} seconds on {m['cpus']} cores "
               f"(Python {m['python']}, {m['system']} {m['machine']}).")
    return "\n".join(out) + "\n"


def results_block(bench: dict, extra: dict) -> str:
    s = bench["summary"]
    out = []
    out.append(f"From `results/benchmark.json`: {bench['meta']['seeds_per_scenario']} seeds per scenario, "
               f"public salt. Rupees are simulated.\n")
    out.append("**True incremental profit over 30 days, mean over seeds**\n")
    names = [*BASELINES, "oracle", "oracle_plan_other_seed"]
    head = ["Scenario", "Even split", "Chase ROAS", "TS platform", "TS holdout", "Oracle (hindsight)",
            "Oracle's plan, other seed"]
    out.append("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    total = totals(s, names)
    for key, cell in s["by_scenario"].items():
        vals = [rupees(cell[n]["profit_mean"]) if n in cell else "n/a" for n in names]
        out.append(f"| {SCENARIOS[key].title} (₹{SCENARIOS[key].daily_budget:,.0f}/day) | " + " | ".join(vals) + " |")
    out.append("| **All twelve** | " + " | ".join(f"**{rupees(total[n])}**" for n in names) + " |")
    out.append("")
    kept = total["oracle_plan_other_seed"] / total["oracle"]
    out.append(f"The oracle searches with full knowledge of its own seed. The last column replays the plan it "
               f"found on a different seed of the same scenario, where it kept {rupees(total['oracle_plan_other_seed'])} "
               f"of {rupees(total['oracle'])} ({kept:.0%}). The rest of the oracle's lead is hindsight.\n")
    out.append("**Scoreboard: all twelve scenarios, per 30-day episode, mean over seeds and summed over scenarios**\n")
    out.append("| Policy | True profit | Regret against oracle | Ad spend | Platform ROAS | True ROAS | "
               "Credit-taking gap |\n|---|---|---|---|---|---|---|")
    for n in [*BASELINES, "oracle"]:
        cells = [c[n] for c in s["by_scenario"].values()]
        spend = sum(c["spend_mean"] for c in cells)
        claimed = sum(c["claimed_revenue_mean"] for c in cells)
        true = sum(c["true_revenue_mean"] for c in cells)
        out.append(f"| {LABELS[n]} | {rupees(total[n])} | {rupees(total['oracle'] - total[n])} | {rupees(spend)} | "
                   f"{claimed / spend:.2f} | {true / spend:.2f} | {rupees(claimed - true)} |")
    out.append("")
    be = sorted(1.0 / scn.margin for scn in SCENARIOS.values())
    out.append("Credit-taking gap is sales the platform reported minus sales the ads caused. "
               f"Break-even ROAS differs by shop, from {be[0]:.2f} to {be[-1]:.2f}, so the pooled ROAS columns "
               "describe the report and are not a profit test.\n")
    out.append("**Which baseline looks best, and which one is best**\n")
    out.append("| Scenario | Best platform ROAS | Best true profit | Same? |\n|---|---|---|---|")
    for key, cell in s["by_scenario"].items():
        r = cell["_ranking"]
        a, b = r["by_platform_roas"][0], r["by_true_profit"][0]
        out.append(f"| {SCENARIOS[key].title} | {LABELS[a]} ({cell[a]['platform_roas']:.1f}) | "
                   f"{LABELS[b]} ({rupees(cell[b]['profit_mean'])}) | {'yes' if a == b else 'no'} |")
    out.append("")
    out.append(f"Across the four baselines the platform reported {rupees(s['baselines_claimed_revenue_total'])} "
               f"of sales and ads caused {rupees(s['baselines_true_incremental_revenue_total'])}: "
               f"₹{s['claimed_per_true_rupee']:.2f} reported per ₹1 caused. "
               f"In {extra['platform_under_reports_in']} of {extra['scenarios']} scenarios the platform "
               f"reported less than ads caused.")
    return "\n".join(out) + "\n"


def seeds_block(first: dict, more: dict | None) -> str:
    """The acceptance run next to a later run with more seeds. Same code, same public salt."""
    if more is None:
        return "The run with more seeds has not been made: `results/benchmark_10seeds.json` is missing.\n"
    names = [*BASELINES, "oracle", "oracle_plan_other_seed"]
    rows = [("Seeds per scenario", lambda b, t: str(b["meta"]["seeds_per_scenario"])),
            ("Sales reported per ₹1 of sales caused, four baselines", lambda b, t: f"₹{b['summary']['claimed_per_true_rupee']:.2f}"),
            ("Scenarios where the two rankings of baselines differ", lambda b, t: f"{b['summary']['ranking_differs_in']} of {b['summary']['scenarios']}"),
            ("Scenarios where the top baseline differs", lambda b, t: f"{b['summary']['top_baseline_differs_in']} of {b['summary']['scenarios']}"),
            ("Scenarios where the oracle is ahead of every baseline", lambda b, t: f"{b['summary']['oracle_beats_every_baseline_in']} of {b['summary']['scenarios']}"),
            ("Single episodes where a baseline beat the oracle", lambda b, t: f"{b['summary']['episodes_where_a_baseline_beat_the_oracle']} of {b['summary']['oracle_episodes']}"),
            *[(f"True profit, all twelve: {LABELS.get(n, 'Oracle plan on another seed')}",
               (lambda n: lambda b, t: rupees(t[n]))(n)) for n in names]]
    t1, t2 = totals(first["summary"], names), totals(more["summary"], names)
    out = ["| | Acceptance run | Run with more seeds |\n|---|---|---|"]
    for label, f in rows:
        out.append(f"| {label} | {f(first, t1)} | {f(more, t2)} |")
    out.append(f"\nFrom `results/benchmark.json` and `results/benchmark_10seeds.json`, both made with the same "
               f"code and the same public salt. The acceptance checks are defined on the first column. The second "
               f"was added to see what holds with more seeds.")
    return "\n".join(out) + "\n"


def holdout_block(h: dict) -> str:
    """What the two hundred seeded holdout tests say beyond the pass mark: how wide the intervals are."""
    rows = h["trials"]
    done = [r for r in rows if r["status"] == "complete"]
    flat = [r for r in done if r["high"] == r["low"]]
    real = [r for r in done if r["high"] > r["low"]]
    above = [r for r in real if r["low"] > 0]
    zero_in = sum(r["low"] <= 0 <= r["high"] for r in real)
    below = sum(r["high"] < 0 for r in real)
    helped = sum(r["true_lift_orders"] > 0 for r in real)
    out = [f"From `results/holdout_trials.json`: {len(rows)} seeded tests, {len(done)} with a usable result. "
           f"The 95% interval held the true lift in {sum(r['covered'] for r in rows)}."]
    if flat:
        out.append(f"In {len(flat)} of the {len(rows)} no orders were recorded in either group, so the interval "
                   f"is the single point zero; the true lift was zero in "
                   f"{sum(r['true_lift_orders'] == 0 for r in flat)} of those {len(flat)}. Without them the "
                   f"interval held the truth in {sum(r['covered'] for r in real)} of {len(real)}.")
    out.append(f"In those {len(real)} tests the ads truly added orders {times(helped)}. The interval sat entirely "
               f"above zero {times(len(above))} (the true lift was positive in "
               f"{sum(r['true_lift_orders'] > 0 for r in above)} of them), included zero {times(zero_in)}, and "
               f"sat entirely below zero {times(below)}.")
    return " ".join(out) + "\n"


def budget_block(use: dict | None, bench: dict) -> str:
    """Where the baselines put their budgets, and how much of it could be spent."""
    if use is None:
        return "Not measured: `results/budget_use.json` is missing. Run `python -m adtruth.budget_use`.\n"
    p = use["policies"]
    n = use["meta"]["seeds_per_scenario"]

    def share(name):          # share of the budget it set that went to warm audiences
        return f"{p[name]['warm_set'] / p[name]['budget_set']:.0%}"

    def used(name, kind):     # share of the budget set on those audiences that was spent
        return f"{p[name][kind + '_spent'] / p[name][kind + '_set']:.0%}"

    cold = min(p[k]["cold_spent"] / p[k]["cold_set"] for k in p)
    out = [f"From `results/budget_use.json`, {use['meta']['scenarios']} scenarios and {n} seeds each: "
           f"an even split sets {share('even_split')} of its budget on the two audiences that already know the "
           f"shop, recent site visitors and past customers. {LABELS['chase_roas']} set {share('chase_roas')} "
           f"there and {LABELS['ts_platform']} {share('ts_platform')}. Those audiences are small. Of the budget "
           f"set on them, {used('even_split', 'warm')} was spent under an even split, "
           f"{used('chase_roas', 'warm')} under {LABELS['chase_roas']} and {used('ts_platform', 'warm')} under "
           f"{LABELS['ts_platform']}. Budgets set on the three cold audiences were spent in full "
           f"by every baseline (to within {1 - cold:.2%})."]
    if bench["meta"]["seeds_per_scenario"] == n:
        s = bench["summary"]["by_scenario"]
        off = [k for k in p if abs(p[k]["spent"] / n - sum(c[k]["spend_mean"] for c in s.values())) > 1.0]
        out.append("Total spend per policy agrees with the scoreboard above." if not off else
                   f"WARNING: total spend does not match the scoreboard for {', '.join(off)}; re-run both.")
    return " ".join(out) + "\n"


def systems_block(records: list) -> str:
    """One row for each computer where `python -m adtruth.rerun` wrote a record."""
    if not records:
        return ("No rerun has been recorded: `results/reruns/` is empty. `python -m adtruth.rerun` writes one file "
                "there for the computer it runs on.\n")
    out = ["From `results/reruns/`, one file for each computer where `python -m adtruth.rerun` was run:\n",
           "| System | Python | Commit | Unit tests | Fast checks | Published episodes |", "|---|---|---|---|---|---|"]
    for r in sorted(records, key=lambda r: (r["system"], r["machine"], r["python"])):
        system = f"Windows {r['release']}" if r["system"] == "Windows" else r["system"]
        commit = f"`{r['commit'][:7]}`" if r.get("commit") else "not known"
        if r.get("tracked_files_changed"):
            commit += " with local changes"
        tests, fast, ep = r["tests"], r["fast_checks"], r["episodes"]
        if not tests["ran"]:
            tests_cell = "not run"
        else:
            tests_cell = f"{tests['passed']} passed" + (f", {tests['failed']} failed" if tests["failed"] else "")
        fast_cell = f"{fast['passed']} of {fast['counted']} passed" if fast["ran"] else "not run"
        n, same, close = ep["episodes"], ep["identical"], ep["within_one_part_in_a_billion"]
        if same == n:
            ep_cell = f"{n} of {n} identical"
        elif close == n:
            ep_cell = f"{same} of {n} identical, the other {n - same} within one part in a billion"
        else:
            ep_cell = f"{same} of {n} identical, {close - same} more within one part in a billion, {n - close} different"
        out.append(f"| {system} {r['machine']}, {r['cpus']} cores | {r['python']} | {commit} | {tests_cell} | "
                   f"{fast_cell} | {ep_cell} |")
    out.append("\nA system that is not in this table has not been tried.")
    return "\n".join(out) + "\n"


def load_reruns() -> list:
    folder = os.path.join(RES, "reruns")
    if not os.path.isdir(folder):
        return []
    records = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                records.append(json.load(f))
    return records


def fill(path: str, blocks: dict) -> list:
    """Replace the text between ``<!-- name:start -->`` and ``<!-- name:end -->`` for each block."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        body = f.read()
    done = []
    for name, text in blocks.items():
        a, b = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
        if a in body and b in body:
            body = body[: body.index(a) + len(a)] + "\n" + text.rstrip("\n") + "\n" + body[body.index(b):]
            done.append(name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    return done


def load(name: str):
    path = os.path.join(RES, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_blocks() -> dict:
    """Every marked block, from the files in results/. No drawing, so tests can call it."""
    bench, verify, trials = load("benchmark.json"), load("verify.json"), load("holdout_trials.json")
    missing = [n for n, v in (("benchmark.json", bench), ("verify.json", verify), ("holdout_trials.json", trials))
               if v is None]
    if missing:
        raise SystemExit(f"missing results/{missing[0]}: run `python verify.py` first")
    extra = chart_counts(bench)
    return {"headline": headline_block(bench, extra), "checks": checks_block(verify),
            "results": results_block(bench, extra), "seeds": seeds_block(bench, load("benchmark_10seeds.json")),
            "holdout": holdout_block(trials), "budget": budget_block(load("budget_use.json"), bench),
            "systems": systems_block(load_reruns())}


def marked(path: str) -> dict:
    """The text now sitting between each pair of markers in a document."""
    with open(path, encoding="utf-8") as f:
        body = f.read()
    out = {}
    for name in DOC_BLOCKS:
        a, b = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
        if a in body and b in body:
            out[name] = body[body.index(a) + len(a): body.index(b)].strip("\n")
    return out


def main() -> None:
    console_utf8()
    blocks = build_blocks()
    headline_chart(load("benchmark.json"), os.path.join(RES, "headline.png"))
    with open(os.path.join(RES, "tables.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Numbers for the documents\n\nWritten by `python -m adtruth.report`. Do not edit by hand.\n")
        for name, text in blocks.items():
            f.write(f"\n## {name}\n\n{text}")
    print("wrote results/headline.png and results/tables.md")
    for doc in DOCS:
        print(f"{doc}: refreshed", fill(os.path.join(ROOT, doc), blocks) or "nothing")


if __name__ == "__main__":
    main()
