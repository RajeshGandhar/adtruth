# Prior art

Checked on 2026-12-24. Each entry says what the work does, what it does well, and what it leaves open.

The search was done by the model that built this repository (Claude Fable 5.2 in Claude Code). "I" in this file is the model.

| Work | What it is | What it does well | What it leaves open |
| --- | --- | --- | --- |
| [Business Arena](https://arxiv.org/abs/2608.08621) (2026) | LLM agents run a cross-border B2B shop in a simulated marketplace. | Full business loop: sourcing, pricing, ads, cash flow. | Ads are scored on full-funnel ROAS and ROI. The paper does not describe a counterfactual, a holdout or attribution bias. |
| [CMO-Bench](https://arxiv.org/abs/2612.22656) (Dec 2026) | 160 marketing judgment tasks in offline workspaces, graded on 3,352 criteria written with practitioners. | Tests judgment across the campaign lifecycle against expert references. | Static tasks. No live spending loop, and outcomes are hidden files, not a causal simulator. |
| [AD-Bench](https://arxiv.org/abs/2602.14257) (2026) | Advertising analytics questions for LLM agents, with trajectories. | Real analytics workflows. | Answers questions about data. The agent does not spend money. |
| [AdCraft](https://arxiv.org/abs/2306.11971) (2023) | RL environment for search engine marketing bids and budgets. | Stochastic, non-stationary auction for RL training. | Search ads. Reward is the simulator's own profit signal, with no biased attribution report to be fooled by. |
| [DynamAuction](https://arxiv.org/abs/2611.14000) (2026) | RL environment for one buyer in repeated auctions with carry-over value. | Delayed feedback, saturation and recency effects. | Bidding only. Its abstract mentions neither attribution reports nor incrementality truth. |
| [Gordon, Zettelmeyer, Bhargava, Chapsky (2019)](https://www.kellogg.northwestern.edu/academics-research/research/detail/2019/a-comparison-of-approaches-to-advertising-measurement-evidence-from/), *Marketing Science* | 15 large randomized experiments at Facebook compared with observational estimates. | The evidence that observational ad measurement often fails to match experiments. | It is a measurement study on real data, not a test bench for agents. AdTruth builds its mechanism on this finding. |
| [mcp-meta-ads-incrementality](https://github.com/mharnett/mcp-meta-ads-incrementality) | MCP server over the real Meta Marketing API that surfaces Meta's incremental attribution next to the default window. | Brings the claimed-versus-incremental gap to agents on real accounts. | Real accounts have no ground truth, so an agent's decisions cannot be scored exactly. |

## What AdTruth adds

One thing: **a spending environment where the cause of every sale is known exactly, and where the report the agent sees is biased in the way real platform reports are.** Every simulated person has two tracked outcomes, with ads and without, driven by the same random draws. The agent sees only the platform report and the shop's order book. It can buy the truth with holdout tests, which cost real profit inside the simulation. Agents are ranked on true incremental profit, and the gap between what they claimed and what they caused is reported.

None of the works above combine these three parts: a decision loop with money, a biased attribution report, and exact causal ground truth.

## What was not found

I searched for an existing open source environment with exact incrementality ground truth for ad agents (queries on arXiv and GitHub for incrementality simulators, attribution bias benchmarks and ad agent environments) and found none. That is a statement about my search on this date. It is not a claim that none exists.
