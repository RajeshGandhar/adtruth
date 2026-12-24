"""Turn the files in results/ into the README chart and the README results block.

    python -m adtruth.report

Reads results/benchmark.json and results/verify.json. Writes results/headline.png and
results/tables.md, and refreshes the block between the ``results`` markers in
README.md, so every number shown there comes from a results file.
"""

from __future__ import annotations

import json
import os

from .policies import BASELINES
from .replay import LABELS
from .scenarios import SCENARIOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
START, END = "<!-- results:start -->", "<!-- results:end -->"

# Chart colours: one hue, two shades, from the palette in the dataviz notes (DECISIONS.md).
TRUE_BLUE, CLAIM_BLUE = "#0f4a96", "#84b9f3"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def rupees(x: float) -> str:
    return ("-" if x < 0 else "") + "₹" + f"{abs(x):,.0f}"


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


def headline_chart(bench: dict, path: str) -> dict:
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
    below = sum(r["true"] < r["break_even"] for r in rows)
    claimed_above = sum(r["claimed"] > r["break_even"] for r in rows)
    return {"scenarios": len(rows), "true_below_break_even": below,
            "claimed_above_break_even": claimed_above,
            "platform_under_reports_in": sum(r["claimed"] < r["true"] for r in rows)}


def tables(bench: dict, verify: dict, extra: dict) -> str:
    s = bench["summary"]
    out = []
    out.append(f"Results below were written by `python verify.py` and `python -m adtruth.report` "
               f"({bench['meta']['seeds_per_scenario']} seeds per scenario, public salt).\n")
    out.append("**Acceptance checks**\n")
    out.append("| # | Check | Result | Measured |\n|---|---|---|---|")
    for c in verify["checks"]:
        out.append(f"| {c['check']} | {c['title']} | {c['verdict']} | {c['measured']} |")
    out.append("")
    out.append("**True incremental profit over 30 days, mean over seeds**\n")
    names = [*BASELINES, "oracle", "oracle_plan_other_seed"]
    head = ["Scenario", "Even split", "Chase ROAS", "TS platform", "TS holdout", "Oracle (hindsight)",
            "Oracle's plan, other seed"]
    out.append("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    total = {n: 0.0 for n in names}
    for key, cell in s["by_scenario"].items():
        vals = []
        for n in names:
            v = cell[n]["profit_mean"] if n in cell else None
            if v is not None:
                total[n] += v
            vals.append(rupees(v) if v is not None else "n/a")
        out.append(f"| {SCENARIOS[key].title} (₹{SCENARIOS[key].daily_budget:,.0f}/day) | " + " | ".join(vals) + " |")
    out.append("| **All twelve** | " + " | ".join(f"**{rupees(total[n])}**" for n in names) + " |")
    out.append("")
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
               f"reported less than ads caused. The average baseline's true return was under break-even in "
               f"{extra['true_below_break_even']} of {extra['scenarios']} scenarios, while the reported return "
               f"was over break-even in {extra['claimed_above_break_even']}.")
    return "\n".join(out) + "\n"


def main() -> None:
    bench = json.load(open(os.path.join(RES, "benchmark.json")))
    verify = json.load(open(os.path.join(RES, "verify.json")))
    extra = headline_chart(bench, os.path.join(RES, "headline.png"))
    text = tables(bench, verify, extra)
    with open(os.path.join(RES, "tables.md"), "w") as f:
        f.write(text)
    readme = os.path.join(ROOT, "README.md")
    if os.path.exists(readme):
        body = open(readme).read()
        if START in body and END in body:
            body = body[: body.index(START) + len(START)] + "\n" + text + body[body.index(END):]
            with open(readme, "w") as f:
                f.write(body)
    print("wrote results/headline.png and results/tables.md", extra)


if __name__ == "__main__":
    main()
