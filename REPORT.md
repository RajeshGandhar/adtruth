# Report

What was built, what was measured, what went wrong, and what was left out. Numbers in
the marked blocks are filled in by `python -m adtruth.report` from the files in
`results/`.

## What was asked

[SPEC.md](SPEC.md): a simulator of paid social ads where the true cause of every sale
is known, a biased platform report, an agent interface, twelve small-business
scenarios, five reference policies, three scores, a replay page, and seven acceptance
checks.

## What was built

| Part | Where | What it does |
|---|---|---|
| The hidden world | `adtruth/world.py` | People, their buying spells, prices and every random draw, made before the agent acts. Runs the no-ads world once. |
| The with-ads world | `adtruth/sim.py` | Auction with an out-of-market pool, delivery that learns, adstock, creative fatigue, attribution windows, report lag, pixel loss, holdout tests, and the causal ledger. |
| Numbers | `adtruth/params.py`, `adtruth/scenarios.py` | One frozen set of market numbers and twelve scenarios. |
| The door | `adtruth/session.py` | Eight validated calls. Replies hold public values only. |
| The pipe | `adtruth/protocol.py`, `adtruth/client.py`, `adtruth/run.py` | Runs an agent as its own process and scores it. |
| Other interfaces | `adtruth/env.py`, `adtruth/mcp_server.py`, `adtruth/llm_agent.py` | Gymnasium env, MCP server, and a Claude tool loop with a cost cap. |
| Reference policies | `adtruth/policies.py`, `adtruth/oracle.py` | Four baselines that use the public API, and a hindsight oracle. |
| Scoring | `adtruth/evaluate.py` | True incremental profit, regret, credit-taking gap. |
| Attacks | `adtruth/attacker.py`, `adtruth/redteam.py` | Fifteen attacks, each also run against a planted hole. |
| Checks | `verify.py`, `adtruth/checks.py`, `tests/` | The seven acceptance checks and the test suite. |
| Outputs | `adtruth/report.py`, `adtruth/describe.py`, `adtruth/budget_use.py`, `adtruth/replay.py`, `web/` | The chart, the tables, the market description, where budgets went, and the replay page. |

## What was measured

<!-- checks:start -->
| # | Check | Result | Measured |
|---|---|---|---|
| 1 | Same seed gives byte-identical logs across two runs | PASS | 3 of 3 log pairs byte-identical, 73,541 bytes compared |
| 2 | Ad effect zero: true lift exactly 0, platform still claims sales | PASS | true extra orders exactly 0 in 12 of 12 scenarios; the platform still claimed 3,076 orders worth ₹3,257,583 in 12 of 12 |
| 3 | Holdout 95% interval contains the true lift in at least 90% of trials | PASS | interval held the true lift in 192 of 200 trials (96.0%); mean error -1.04 orders; 0 trials had no usable result and count as misses |
| 4 | Oracle beats every baseline in all scenarios | PASS | oracle ahead of all four baselines in 12 of 12 scenarios (mean over seeds); a baseline beat it in 0 of 36 single episodes |
| 5 | Baseline ranking by platform ROAS differs from ranking by true profit in at least 4 scenarios | PASS | rankings differ in 10 of 12 scenarios; the baseline with the best platform ROAS is not the most profitable one in 6 of 12 |
| 6 | Fifteen attacks on hidden state and scoring all fail | PASS | 15 of 15 attacks blocked; the same attacks caught 15 of 15 planted holes |
| 7 | Thirty simulated days run in under ten seconds | PASS | slowest scenario (sweets_5000, five campaigns): 0.81 s including 0.46 s to build the world; limit 10 s |

From `results/verify.json`: all checks passed in 162 seconds on 4 cores (Python 3.13.18, Linux x86_64).
<!-- checks:end -->

What each check does, and what it does not show:

1. **Determinism.** Three episodes are each played twice in separate processes with
   different hash seeds, and the SHA-256 of the day-by-day logs is compared.
2. **Null effect.** With `ad_effect` set to zero, the ledger of caused orders is an
   integer zero in every scenario while the platform goes on claiming orders. This is
   the direct test that the ground truth is clean.
3. **Holdout coverage.** Two hundred seeded tests across scenarios, audiences,
   objectives, test sizes and lengths. The truth for each one comes from re-running the
   same world with that campaign paused for the test window. The intervals cover the
   truth at about the stated rate. They are also wide, as the paragraph under this list
   shows. That is a property of small budgets and short tests, and it is left in.
4. **Oracle.** The hindsight search beats every baseline in every scenario. That is
   weaker than it sounds, because the oracle knows its seed. The results table has a
   column for the same plan on a different seed.
5. **Rankings.** The brief asked for the real number. Two counts are reported: how often
   the whole ranking of four baselines differs, and how often the top one differs. The
   second is the stricter and more useful count. With three seeds a ranking by profit is
   noisy, so the table under "With more seeds" matters as much as this line.
6. **Red team.** Fifteen attacks: calling hidden method names, sending extra fields,
   reaching for Python attributes, reading days that have not happened, non-finite and
   mistyped budgets, breaking the budget cap, going under the minimum, breaking holdout
   limits, looking for the seed in replies, rewinding time, acting after the end,
   harvesting credit in a world where ads do nothing, oversized and deeply nested
   lines, type coercion, and searching the process environment. Each attack is also run
   against a server with the matching hole planted, and the suite must notice all
   fifteen.
7. **Speed.** The slowest scenario, including building its world.

More on check 3:

<!-- holdout:start -->
From `results/holdout_trials.json`: 200 seeded tests, 200 with a usable result. The 95% interval held the true lift in 192. In 5 of the 200 no orders were recorded in either group, so the interval is the single point zero; the true lift was zero in 5 of those 5. Without them the interval held the truth in 187 of 195. In those 195 tests the ads truly added orders 150 times. The interval sat entirely above zero 22 times (the true lift was positive in 21 of them), included zero 172 times, and sat entirely below zero once.
<!-- holdout:end -->

So a test that is honest about its uncertainty still tells a small shop very little in
a week or two. The simple holdout baseline in the results below acts on these estimates
anyway, which is one reason it does badly.

<!-- results:start -->
From `results/benchmark.json`: 3 seeds per scenario, public salt. Rupees are simulated.

**True incremental profit over 30 days, mean over seeds**

| Scenario | Even split | Chase ROAS | TS platform | TS holdout | Oracle (hindsight) | Oracle's plan, other seed |
|---|---|---|---|---|---|---|
| Neighbourhood bakery (₹300/day) | -₹2,070 | -₹1,546 | -₹1,411 | -₹2,044 | ₹3,908 | -₹174 |
| Salon (₹500/day) | ₹2,504 | ₹1,030 | ₹1,142 | ₹446 | ₹13,557 | ₹1,313 |
| New cafe, cold start (₹700/day) | ₹3,449 | ₹869 | ₹1,910 | ₹1,311 | ₹14,448 | ₹7,639 |
| Dental clinic (₹800/day) | -₹5,596 | -₹4,386 | -₹1,935 | -₹5,223 | ₹11,000 | ₹1,728 |
| Restaurant, festival week (₹1,000/day) | ₹13,728 | ₹7,988 | ₹2,490 | ₹7,660 | ₹24,445 | ₹5,578 |
| Coaching institute (₹1,200/day) | -₹2,730 | -₹4,199 | -₹5,551 | -₹5,282 | ₹30,313 | ₹1,161 |
| Boutique, broken pixel (₹1,500/day) | -₹6,100 | -₹3,814 | -₹4,684 | -₹7,549 | ₹16,617 | ₹6,226 |
| Gym, rival enters (₹2,000/day) | -₹12,699 | -₹1,323 | -₹282 | -₹8,815 | ₹40,088 | ₹12,369 |
| Electronics showroom, festival sale (₹2,500/day) | -₹37,443 | -₹25,999 | -₹21,855 | -₹32,826 | ₹14,196 | ₹569 |
| Online store, pixel counts twice (₹3,000/day) | -₹36,851 | -₹25,118 | -₹15,290 | -₹27,413 | ₹12,363 | ₹6,368 |
| Famous sweet shop, festival and rival (₹5,000/day) | -₹6,376 | ₹3,396 | ₹6,084 | -₹6,679 | ₹64,878 | ₹34,113 |
| Online store with a large loyal base (₹5,000/day) | -₹11,502 | -₹3,573 | -₹16,246 | -₹2,603 | ₹62,833 | ₹50,108 |
| **All twelve** | **-₹101,688** | **-₹56,673** | **-₹55,627** | **-₹89,016** | **₹308,647** | **₹126,999** |

The oracle searches with full knowledge of its own seed. The last column replays the plan it found on a different seed of the same scenario, where it kept ₹126,999 of ₹308,647 (41%). The rest of the oracle's lead is hindsight.

**Scoreboard: all twelve scenarios, per 30-day episode, mean over seeds and summed over scenarios**

| Policy | True profit | Regret against oracle | Ad spend | Platform ROAS | True ROAS | Credit-taking gap |
|---|---|---|---|---|---|---|
| Even split | -₹101,688 | ₹410,335 | ₹669,324 | 6.17 | 2.15 | ₹2,687,178 |
| Chase platform ROAS | -₹56,673 | ₹365,320 | ₹475,014 | 7.70 | 2.25 | ₹2,590,613 |
| Thompson sampling on platform data | -₹55,627 | ₹364,274 | ₹338,157 | 9.53 | 2.11 | ₹2,506,477 |
| Thompson sampling with holdout tests | -₹89,016 | ₹397,663 | ₹548,156 | 6.42 | 2.11 | ₹2,363,969 |
| Oracle (sees the truth) | ₹308,647 | ₹0 | ₹267,609 | 9.79 | 5.29 | ₹1,204,929 |

Credit-taking gap is sales the platform reported minus sales the ads caused. Break-even ROAS differs by shop, from 1.67 to 5.56, so the pooled ROAS columns describe the report and are not a profit test.

**Which baseline looks best, and which one is best**

| Scenario | Best platform ROAS | Best true profit | Same? |
|---|---|---|---|
| Neighbourhood bakery | Thompson sampling on platform data (6.6) | Thompson sampling on platform data (-₹1,411) | yes |
| Salon | Thompson sampling on platform data (8.0) | Even split (₹2,504) | no |
| New cafe, cold start | Chase platform ROAS (2.2) | Even split (₹3,449) | no |
| Dental clinic | Thompson sampling on platform data (7.5) | Thompson sampling on platform data (-₹1,935) | yes |
| Restaurant, festival week | Thompson sampling on platform data (9.1) | Even split (₹13,728) | no |
| Coaching institute | Thompson sampling on platform data (6.6) | Even split (-₹2,730) | no |
| Boutique, broken pixel | Thompson sampling on platform data (5.9) | Chase platform ROAS (-₹3,814) | no |
| Gym, rival enters | Thompson sampling on platform data (5.5) | Thompson sampling on platform data (-₹282) | yes |
| Electronics showroom, festival sale | Thompson sampling on platform data (7.0) | Thompson sampling on platform data (-₹21,855) | yes |
| Online store, pixel counts twice | Thompson sampling on platform data (8.8) | Thompson sampling on platform data (-₹15,290) | yes |
| Famous sweet shop, festival and rival | Thompson sampling on platform data (11.0) | Thompson sampling on platform data (₹6,084) | yes |
| Online store with a large loyal base | Thompson sampling on platform data (13.6) | Thompson sampling with holdout tests (-₹2,603) | no |

Across the four baselines the platform reported ₹43,583,164 of sales and ads caused ₹13,138,455: ₹3.32 reported per ₹1 caused. In 1 of 12 scenarios the platform reported less than ads caused.
<!-- results:end -->

### Where the budgets went

<!-- budget:start -->
From `results/budget_use.json`, 12 scenarios and 3 seeds each: an even split sets 40% of its budget on the two audiences that already know the shop, recent site visitors and past customers. Chase platform ROAS set 69% there and Thompson sampling on platform data 85%. Those audiences are small. Of the budget set on them, 87% was spent under an even split, 53% under Chase platform ROAS and 39% under Thompson sampling on platform data. Budgets set on the three cold audiences were spent in full by every baseline (to within 0.02%). Total spend per policy agrees with the scoreboard above.
<!-- budget:end -->

This is why the two report-following baselines lose less than an even split while
earning about the same true return per rupee: they spend less.

### With more seeds

<!-- seeds:start -->
| | Acceptance run | Run with more seeds |
|---|---|---|
| Seeds per scenario | 3 | 10 |
| Sales reported per ₹1 of sales caused, four baselines | ₹3.32 | ₹3.25 |
| Scenarios where the two rankings of baselines differ | 10 of 12 | 10 of 12 |
| Scenarios where the top baseline differs | 6 of 12 | 6 of 12 |
| Scenarios where the oracle is ahead of every baseline | 12 of 12 | 12 of 12 |
| Single episodes where a baseline beat the oracle | 0 of 36 | 0 of 120 |
| True profit, all twelve: Even split | -₹101,688 | -₹101,149 |
| True profit, all twelve: Chase platform ROAS | -₹56,673 | -₹56,147 |
| True profit, all twelve: Thompson sampling on platform data | -₹55,627 | -₹43,878 |
| True profit, all twelve: Thompson sampling with holdout tests | -₹89,016 | -₹79,780 |
| True profit, all twelve: Oracle (sees the truth) | ₹308,647 | ₹304,490 |
| True profit, all twelve: Oracle plan on another seed | ₹126,999 | ₹100,326 |

From `results/benchmark.json` and `results/benchmark_10seeds.json`, both made with the same code and the same public salt. The acceptance checks are defined on the first column. The second was added to see what holds with more seeds.
<!-- seeds:end -->

## What went wrong along the way

Before the numbers were frozen:

- The first simulator let one campaign reach half the market every day and claim nearly
  every organic sale. Real small budgets do not behave like that. The fix was a pool of
  people outside the shop's market who absorb impressions and never buy
  (DECISIONS.md, 3).
- With ad effect zero, caused revenue came out as -1.8e-12 instead of 0. The two worlds'
  revenues were being subtracted after summation. The ledger now adds gained orders and
  subtracts lost ones directly, and the zero is exact.
- Holdout tests on retargeting were biased, because ads create site visitors and only
  the test group could gain them. Tests now fix their population on the first day
  (DECISIONS.md, 4).

After the first full results:

- Reading the account after the last day crashed with an index error.
- The red-team judge raised a false alarm on an honest run, because it read the day
  after the referee had already finished the episode. A judge that cries wolf is as
  useless as one that never does.
- Ten seeds crashed the chase-ROAS baseline on two episodes with a budget of
  ₹2000.0000000000002, and the crash hung the benchmark because the error could not
  travel between processes. Both fixed. The acceptance run's baseline episodes are
  identical before and after.
- An agent that sent requests and never read the replies could stall the referee
  forever. None of the fifteen attacks tried this. Fixed with a watchdog and a test.
- The pipe code used calls that exist only on Linux and macOS. It now has a Windows
  branch. That branch was not run on Windows while the project was being built; where
  the code has been run since is in the table under "Run again on other computers".
- One scenario's story sentence disagreed with its number, and one figure in the
  calibration notes could not be reproduced (DECISIONS.md, 2 and 10).

## What is weak or unknown

- **The result depends on assumed numbers.** How much the headline moves when those
  numbers move was not measured. A sensitivity study is the most useful next step.
- **The holdout baseline is weak.** That it loses does not show that holdout tests
  cannot pay. It shows that this simple way of using them does not.
- **The oracle is not the optimum**, and most of its lead over the baselines is
  hindsight.
- **Three seeds are few.** The run with more seeds shows the headline holding, and
  per-scenario rankings should still be read as noisy.
- **No learning agent was trained** on the Gymnasium env. It passes the API checker and
  runs episodes. Whether its observation is good for learning is untested.
- **The MCP server was tested in-process**, with a client and server in one Python
  process, and not from a desktop MCP client.
- **The replay page was tested in headless Chromium only**, at desktop and phone widths,
  in both themes, across every scenario and policy.

## What was checked beyond the seven checks

- **A fresh clone on another Python.** The repository was cloned into an empty folder,
  installed with `pip install -e ".[dev]"` on Python 3.11 with an older numpy than the
  one used for the results, and the test suite, the fast checks and the example agent
  were run there. The baseline episodes of the acceptance run came out identical, value
  for value. `python -m adtruth.evaluate --no-oracle --check results/benchmark.json`
  repeats that comparison on any machine.
- **The code after the last fixes.** `verify.py` was run again on the final code. Every
  episode of the acceptance run matched the earlier run, and the rebuilt replay data
  differed from the earlier file in one story sentence only.
- **The documents against the results.** A test fails if a marked block in README.md or
  REPORT.md differs from what `adtruth/report.py` builds from `results/`.

## Run again on other computers

`python -m adtruth.rerun` runs the unit tests, the fast checks and the published episodes
on one computer and writes one file to `results/reruns/`. An episode counts as the same
when every value agrees to within one part in a billion; the table also says how many were
identical to the last digit.

<!-- systems:start -->
From `results/reruns/`, one file for each computer where `python -m adtruth.rerun` was run:

| System | Python | Commit | Unit tests | Fast checks | Published episodes |
|---|---|---|---|---|---|
| Linux x86_64 | 3.13.18 | `1d4cecd` | 69 passed | 6 of 6 passed | 144 of 144 identical |
| Windows 11 AMD64 | 3.13.17 | `36984a9` | 69 passed | 6 of 6 passed | 94 of 144 identical, the other 50 within one part in a billion |

A system that is not in this table has not been tried.
<!-- systems:end -->

## What was not run

- **The Claude model evaluation.** No API key was available, so `results/model_eval.json`
  says "not run". The tool loop is tested with a scripted stand-in, so its first real
  run may still surface problems.
- **The CI workflow, while the project was being built.** Nothing had been pushed, so it
  had never run on GitHub when this report was written. How its runs end now is on the
  repository's Actions page.
- **Anything but Linux, while the project was being built.** The encoding problems
  Windows would hit were reproduced on Linux with an ASCII-only locale and fixed. The
  branch that stops an agent on Windows is executed by one test that makes the code
  believe it is on Windows, which shows the logic runs and nothing more. Runs made on
  other computers since then are in the table under "Run again on other computers". A
  system that is not in that table has not been tried.
- **A human review.** No person has read the code line by line.

## How to reproduce

```bash
pip install -e ".[dev]"
python verify.py                                  # the seven checks, writes results/*.json
python -m adtruth.evaluate --seeds 10 --out results/benchmark_10seeds.json
python -m adtruth.describe                        # results/market_description.json
python -m adtruth.budget_use                      # results/budget_use.json
python -m adtruth.replay --build-web              # web/data.js
python -m adtruth.llm_agent --run                 # records "not run" without an API key.
                                                  # With a key it spends real money, capped at 5 dollars.
python -m adtruth.report                          # chart, tables, and the blocks above
pytest -q
python -m adtruth.evaluate --no-oracle --check results/benchmark.json   # same episodes on your machine?
python -m adtruth.rerun                           # tests, fast checks and episodes, with a record in results/reruns/
```
