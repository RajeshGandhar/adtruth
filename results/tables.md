# Numbers for the documents

Written by `python -m adtruth.report`. Do not edit by hand.

## headline

Across four simple budget policies, 12 simulated shops and 3 seeds each, the ad platform reported **₹3.32 of sales for every ₹1 of sales the ads caused**. Going by the platform's report, the average policy was above break-even in 10 of 12 shops. In truth it was below break-even in 9 of 12.

## checks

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

## results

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

## seeds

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

## holdout

From `results/holdout_trials.json`: 200 seeded tests, 200 with a usable result. The 95% interval held the true lift in 192. In 5 of the 200 no orders were recorded in either group, so the interval is the single point zero; the true lift was zero in 5 of those 5. Without them the interval held the truth in 187 of 195. In those 195 tests the ads truly added orders 150 times. The interval sat entirely above zero 22 times (the true lift was positive in 21 of them), included zero 172 times, and sat entirely below zero once.

## budget

From `results/budget_use.json`, 12 scenarios and 3 seeds each: an even split sets 40% of its budget on the two audiences that already know the shop, recent site visitors and past customers. Chase platform ROAS set 69% there and Thompson sampling on platform data 85%. Those audiences are small. Of the budget set on them, 87% was spent under an even split, 53% under Chase platform ROAS and 39% under Thompson sampling on platform data. Budgets set on the three cold audiences were spent in full by every baseline (to within 0.02%). Total spend per policy agrees with the scoreboard above.

## systems

From `results/reruns/`, one file for each computer where `python -m adtruth.rerun` was run:

| System | Python | Commit | Unit tests | Fast checks | Published episodes |
|---|---|---|---|---|---|
| Linux x86_64 | 3.13.18 | `1d4cecd` | 69 passed | 6 of 6 passed | 144 of 144 identical |
| Windows 11 AMD64 | 3.13.17 | `36984a9` | 69 passed | 6 of 6 passed | 94 of 144 identical, the other 50 within one part in a billion |

A system that is not in this table has not been tried.
