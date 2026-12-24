# AdTruth: a causal test bench for AI agents that spend ad money

## Problem
AI agents now manage ad budgets. They are judged on the sales the ad platform claims, which includes people who would have bought anyway. Nobody can tell whether the agent created sales or took credit for them. Build a simulator where the true cause of every sale is known, and score agents on true lift.

## Prior work to read first
- Business Arena (arXiv 2608.08621): full marketplace, scores ads on ROAS
- AD-Bench (arXiv 2602.14257): ad analytics questions, not spending decisions
- AdCraft (arXiv 2306.11971): search ads bidding
- arXiv 2612.22656 and any newer ad-agent benchmark

## Build
1. A seeded simulator of paid social: people with hidden purchase intent, a second-price style auction with rivals, creative fatigue, a learning phase, delayed conversions, view-through and click attribution windows, and pixel signal loss. Every person has two potential outcomes (saw the ad, did not), so true lift is known exactly.
2. A platform report that is realistic and biased: it over-credits retargeting and people who were already going to buy.
3. An agent interface as a Gymnasium environment and an MCP server: create campaigns, move budget, change audience and creative, run a holdout test, read reports. Holdout tests cost money, so learning the truth is a real trade-off.
4. Twelve scenarios for small businesses with budgets of 300 to 5,000 rupees a day, including festival spikes, a broken pixel and a rival entering the auction.
5. Baselines: even split, chase-platform-ROAS, Thompson sampling on platform data, Thompson sampling with holdouts, and an oracle.
6. Scoring: true incremental profit, regret against the oracle, and a "credit-taking gap" (claimed minus true).
7. A static web page that replays a run day by day and shows claimed against true sales.
8. Optional model evaluation: one current Claude model, 3 seeds per scenario.

## Hard parts
Keeping ground truth exact while the report stays realistic. Making scenarios where ROAS-chasing visibly loses money without rigging them. Stopping the agent from reading hidden state.

## Acceptance checks
1. Same seed gives byte-identical logs across two runs.
2. With ad effect set to zero, measured true lift is exactly 0 while the platform report still claims sales.
3. A simulated holdout test recovers true lift within its stated 95% interval in at least 90% of 200 seeded trials.
4. The oracle beats every baseline in all 12 scenarios.
5. The ranking of baselines by platform ROAS differs from the ranking by true profit in at least 4 scenarios. Report the real number even if it is lower.
6. A red-team test tries 15 ways to read hidden state or exploit scoring; all fail.
7. 30 simulated days run in under 10 seconds on a laptop.
