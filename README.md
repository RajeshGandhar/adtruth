# AdTruth

AI agents now manage ad budgets, and they are judged on the sales the ad platform reports, which include people who would have bought anyway. AdTruth is a simulator of paid social ads for small shops in which the true cause of every sale is known, so an agent can be scored on the sales it created and not on the credit it took.

## The main result

<!-- headline:start -->
Across four simple budget policies, 12 simulated shops and 3 seeds each, the ad platform reported **₹3.32 of sales for every ₹1 of sales the ads caused**. Going by the platform's report, the average policy was above break-even in 10 of 12 shops. In truth it was below break-even in 9 of 12.
<!-- headline:end -->

![For each of the twelve simulated shops, sales per rupee of ad spend as the platform reported it and as the ads caused it, with the break-even point for that shop's margin.](results/headline.png)

Everything here is simulated. The numbers that drive the simulator are assumptions, listed in [DECISIONS.md](DECISIONS.md), so this result is a property of the benchmark and not a measurement of any real ad platform. What the benchmark gives you is a place where the gap is known exactly, so you can test whether an agent sees through it.

## In plain words

**What it does.** AdTruth plays out a month of ads for a made-up small shop. Every person in the market is simulated twice, once with the ads and once without, so the difference between the two is exactly what the ads did. It then sets that truth beside what the ad platform claims.

**Who it is for**

- People building AI agents that spend ad money, who need a score that cannot be won by taking credit.
- Performance marketers and agencies who want to show why a high reported ROAS and a real profit are different things.
- Students and researchers working on attribution and incrementality.

**Why it is useful.** On a real ad account nobody can see which sales would have come anyway. Here you can, so you can watch a budget rule fail, and see why, without spending real money.

**How to use it**

1. **Look:** download the repository, open `web/index.html` in a browser and replay one run day by day. Nothing to install.
2. **Run:** follow the steps under [Try it](#try-it) to play an example agent on your own computer.
3. **Test your own agent:** any program that reads and writes JSON lines can play. See [Bring your own agent](#bring-your-own-agent).

The mechanism is explained under [How it works](#how-it-works).

## Try it

You need Python 3.11 or newer. It was built on Python 3.13 on Linux and checked again in a fresh clone on Python 3.11. The computers it has been run on since are listed under [Run again on other computers](#run-again-on-other-computers).

```bash
python -m venv .venv
source .venv/bin/activate            # on Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python verify.py --fast              # a quick smoke run of the seven checks
python -m adtruth.evaluate --no-oracle --check results/benchmark.json
                                     # do the published episodes come out the same on your machine?
python -m adtruth.run --agent "python examples/minimal_agent.py"
```

Then open `web/index.html` in a browser. It needs no server. It replays one run day by day: what the platform reported, what the ads caused, and where the budget went.

The acceptance run is `python verify.py`, followed by `python -m adtruth.report` to redraw the chart and refresh the numbers in this file.

`requirements-lock.txt` lists the package versions the published results were made with, on Python 3.13. On Python 3.11 pip installs an older numpy, and the baseline episodes still came out identical there.

## What was checked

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

### Run again on other computers

`python -m adtruth.rerun` runs the unit tests, the fast checks and the published episodes on the computer in front of you, and writes what happened to one file in `results/reruns/`. The file says what kind of system it is, never which computer or whose. Another processor or operating system can round a number differently in its last digits, so the comparison counts an episode as the same when every value agrees to within one part in a billion, and reports separately how many were identical to the last digit.

<!-- systems:start -->
From `results/reruns/`, one file for each computer where `python -m adtruth.rerun` was run:

| System | Python | Commit | Unit tests | Fast checks | Published episodes |
|---|---|---|---|---|---|
| Linux x86_64 | 3.13.18 | `1d4cecd` | 69 passed | 6 of 6 passed | 144 of 144 identical |
| Windows 11 AMD64 | 3.13.17 | `36984a9` | 69 passed | 6 of 6 passed | 94 of 144 identical, the other 50 within one part in a billion |

A system that is not in this table has not been tried.
<!-- systems:end -->

## Results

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

How to read this:

**The report's favourite is often not the shop's.** The last table shows, shop by shop, which baseline the platform's report puts first and which one earned the most. Check 5 counts how often the two differ.

**Following the report loses less mostly by spending less.** The two policies that chase reported results move their budget towards people who already know the shop. Those audiences are too small to take it, so much of the money is never spent. Per rupee spent, their true return is about the same as an even split's. Compare the ad spend and true ROAS columns of the scoreboard.

<!-- budget:start -->
From `results/budget_use.json`, 12 scenarios and 3 seeds each: an even split sets 40% of its budget on the two audiences that already know the shop, recent site visitors and past customers. Chase platform ROAS set 69% there and Thompson sampling on platform data 85%. Those audiences are small. Of the budget set on them, 87% was spent under an even split, 53% under Chase platform ROAS and 39% under Thompson sampling on platform data. Budgets set on the three cold audiences were spent in full by every baseline (to within 0.02%). Total spend per policy agrees with the scoreboard above.
<!-- budget:end -->

**Measuring the truth did not pay by itself.** Thompson sampling with holdout tests knows about incrementality and still loses money. At these budgets a ten-day test on one audience is too noisy to steer by, and the test costs sales. Turning measured lift into profit is the open problem this benchmark poses.

<!-- holdout:start -->
From `results/holdout_trials.json`: 200 seeded tests, 200 with a usable result. The 95% interval held the true lift in 192. In 5 of the 200 no orders were recorded in either group, so the interval is the single point zero; the true lift was zero in 5 of those 5. Without them the interval held the truth in 187 of 195. In those 195 tests the ads truly added orders 150 times. The interval sat entirely above zero 22 times (the true lift was positive in 21 of them), included zero 172 times, and sat entirely below zero once.
<!-- holdout:end -->

**Profit was there to be found.** The oracle is ahead in every scenario of the acceptance run, and part of its plan still works on a seed it has not seen.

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

## How it works

**Two worlds, one set of dice.** Every person has one random draw per day, made before any ad is bought. The world without ads and the world with ads read the same draws. An ad can only raise a person's chance of ordering. So when the ad effect is set to zero the two worlds match order for order, and any difference between them was caused by ads.

**What the platform sees.** It credits an order to an ad if the buyer clicked in the last 7 days or saw the ad in the last day. Its delivery system looks for people who are about to buy, which is exactly who would have bought anyway. Its pixel misses some orders, reports arrive up to two days late, and in two scenarios the pixel breaks. So the report is biased in both directions, as real ones are.

**What the agent can do.** Create up to six campaigns, each on one of five audiences (broad, interest, lookalike, retargeting, past customers) with one of four creatives and one of two objectives. Change budgets, pause, read the platform report and the shop's order book, and run holdout tests.

**Holdout tests cost money.** A test withholds a campaign's ads from a random share of its audience and compares the two groups. It is the agent's one direct measurement of what ads cause. The sales the control group does not get are gone, and the answer comes with a wide interval.

**Scoring.** True incremental profit (the shop's margin on sales the ads caused, minus ad spend), regret against a hindsight oracle, and the credit-taking gap (sales reported minus sales caused).

## Bring your own agent

An agent is any program that writes one JSON request per line to stdout and reads one JSON reply per line from stdin. [examples/minimal_agent.py](examples/minimal_agent.py) is a complete one that imports nothing from this repository.

```bash
python -m adtruth.run --agent "python my_agent.py" --scenarios salon_500 gym_2000 --seeds 3 --oracle
```

```text
> {"id": 1, "method": "get_account", "params": {}}
< {"id": 1, "ok": true, "result": {"scenario": {...}, "day": 0, "audiences": [...], "rules": {...}}}
> {"id": 2, "method": "create_campaign", "params": {"audience": "interest", "creative": 0, "optimize": "conversions", "daily_budget": 250}}
< {"id": 2, "ok": true, "result": {"campaign_id": 0}}
```

| Method | Parameters | Returns |
|---|---|---|
| `get_account` | none | the scenario brief, the day, the rules, audience sizes, your campaigns and tests |
| `create_campaign` | `audience`, `creative`, `optimize`, `daily_budget` | `campaign_id` |
| `update_campaign` | `campaign_id`, then any of `daily_budget`, `audience`, `creative`, `optimize`, `status` | the campaign |
| `start_holdout` | `campaign_id`, `fraction`, `days` | `holdout_id` |
| `get_holdout` | `holdout_id` | group sizes, lift in orders with a 95% interval, incremental ROAS with its interval |
| `read_report` | optional `first_day`, `last_day` | the platform's rows: spend, impressions, reach, clicks, conversions, conversion value |
| `read_shop` | optional `first_day`, `last_day` | the shop's own orders and revenue per day |
| `advance_day` | none | the new day, and whether the month is over |

A request that breaks a rule gets `{"ok": false, "error": {"code": ..., "message": ...}}` and nothing changes. `bye` ends the session.

The same calls are available three other ways:

- **Gymnasium:** `from adtruth.env import AdTruthEnv`. It passes `gymnasium.utils.env_checker.check_env`.
- **MCP:** `python -m adtruth.mcp_server --scenario salon_500` serves the eight calls as tools over stdio.
- **A Claude model:** `python -m adtruth.llm_agent --run` plays the scenarios through the Anthropic API with a hard cost cap written to `results/spend.json`. It was **not run** for this release because no API key was available. `results/model_eval.json` records that, and the loop is tested against a scripted stand-in only.

## The twelve scenarios

| Scenario | Daily budget | Break-even ROAS | What makes it different |
|---|---|---|---|
| Neighbourhood bakery | ₹300 | 2.22 | The smallest budget |
| Salon | ₹500 | 1.67 | Many repeat clients |
| New cafe, cold start | ₹700 | 2.00 | Almost nobody knows it yet |
| Dental clinic | ₹800 | 2.00 | People look for a dentist rarely |
| Restaurant, festival week | ₹1,000 | 2.86 | A festival doubles demand for a week |
| Coaching institute | ₹1,200 | 2.22 | Few buyers, large order value |
| Boutique, broken pixel | ₹1,500 | 2.22 | The pixel records one order in ten for nine days |
| Gym, rival enters | ₹2,000 | 1.67 | A rival starts bidding on day 11 |
| Electronics showroom, festival sale | ₹2,500 | 5.56 | Thin margin, festival triples demand |
| Online store, pixel counts twice | ₹3,000 | 2.50 | The pixel double-counts for eleven days |
| Famous sweet shop, festival and rival | ₹5,000 | 2.50 | Both at once |
| Online store with a large loyal base | ₹5,000 | 2.50 | Many buyers come back unprompted |

Days are counted from 0. The agent is told about festivals, as a shop owner would know them. It is not told about the rival or the pixel problems. One brief does mention that a new website theme goes live on the day the pixel starts counting twice.

## Limits

- **Every mechanism number is assumed.** None is fitted to a real ad account. [DECISIONS.md](DECISIONS.md) lists them and shows the market they produce.
- **The oracle is hindsight search.** It is a lower bound on the best plan and an upper reference for agents. The results table shows how much of it survives on another seed.
- **Baselines are simple and were not optimised.** A better holdout policy may well exist. Finding it is the point.
- **Per-scenario rankings are noisy.** The table under "With more seeds" shows what moves.
- **Truth is for all ads together.** The simulator does not split caused sales by campaign.
- **It is one stylised platform.** No bidding strategy beyond budget, audience, creative and objective, no creative generation, and people outside the shop's market never convert.
- **Not run:** the Claude model evaluation (no API key). The CI file runs the tests, the fast checks and the published episodes on Linux and Windows at every push; how those runs ended is on the repository's Actions page, not in this file.

## Threat model

An agent should not be able to read the truth or bend the score. What is in place: one validated entry point that returns only public values, a separate process with a clean environment for agents that are not trusted, limits on line size, calls and time, and seeds derived from a salt. `python -m adtruth.redteam` runs fifteen attacks, and runs each again against a server with a hole planted for it, to show the suite would notice.

What is not covered: an agent running as the same operating-system user can attack the referee process, and an agent inside the same Python process (the Gymnasium env) can read any object. The results in this repository use a public salt so that anyone can reproduce them, which also means anyone can rebuild their truth. To test an agent you do not trust, pass `--salt-file` with a secret and run the referee in a container.

## Related work

| Work | What it does | What AdTruth adds |
|---|---|---|
| [Business Arena](https://arxiv.org/abs/2608.08621) | LLM agents run a whole shop in a simulated marketplace | Ads there are scored on ROAS. Here they are scored on caused sales |
| [CMO-Bench](https://arxiv.org/abs/2612.22656) | 160 marketing judgment tasks graded against expert criteria | A live spending loop with a causal simulator behind it |
| [AD-Bench](https://arxiv.org/abs/2602.14257) | Ad analytics questions for agents | The agent spends money and lives with the result |
| [AdCraft](https://arxiv.org/abs/2306.11971) | RL environment for search ad bidding | A biased attribution report for the agent to be fooled by |
| [DynamAuction](https://arxiv.org/abs/2611.14000) | RL environment for repeated auctions with carry-over | Attribution bias and incrementality truth |
| [Gordon et al. 2019](https://www.kellogg.northwestern.edu/academics-research/research/detail/2019/a-comparison-of-approaches-to-advertising-measurement-evidence-from/) | Experiments at Facebook compared with observational estimates | The finding this simulator is built on, turned into a test bench |
| [mcp-meta-ads-incrementality](https://github.com/mharnett/mcp-meta-ads-incrementality) | Shows Meta's incremental attribution to agents on real accounts | Ground truth, so decisions can be scored exactly |

[PRIOR-ART.md](PRIOR-ART.md) has the longer version and says what was searched for and not found.

## How this was built and checked

This repository was built with [Claude Code](https://claude.com/claude-code), running Claude Fable 5.2. The owner chose the problem. The brief in [SPEC.md](SPEC.md) and the working rules in [CLAUDE.md](CLAUDE.md) were drafted with the model, and the model wrote the code, the tests and these documents.

It was checked by running it, not by reading it:

- `python verify.py` runs the seven acceptance checks from the brief and writes its evidence to `results/`.
- `pytest` covers the simulator, the API, the pipe protocol, the Gymnasium env, the MCP server and the model loop.
- The red-team suite attacks the referee and must also catch fifteen planted holes.
- Every result in this file sits in a marked block that `python -m adtruth.report` fills from `results/`, and a test fails if a block and the results files disagree. The scenario table repeats numbers from `adtruth/scenarios.py`, and a test checks that too.
- `python -m adtruth.rerun` repeats the tests, the fast checks and the published episodes on another computer and records how they ended. The table under [Run again on other computers](#run-again-on-other-computers) lists every computer where that was done.

[REPORT.md](REPORT.md) says what was built, what was measured, what went wrong along the way and what was left out. No person has reviewed the code line by line yet.

## Licence

MIT. See [LICENSE](LICENSE).
