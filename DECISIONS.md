# Decisions

A running record of choices that shape the results. Newest at the bottom.

Written during the build by the model that wrote the code (Claude Fable 5.2 in Claude Code).
"I" in this file is the model.

## 1. Ground truth comes from two worlds that share their dice

Every person-day has one set of random draws, made before any ad is bought (`world.py`).
The no-ads world and the with-ads world read the same draws. Ads can only raise a
person's chance of ordering on a day. So with the ad effect set to zero the two worlds
are identical, order for order, and any difference between them is caused by ads.

True incremental orders are counted per day as orders that exist only with ads, minus
orders that exist only without ads. The second term is real: an ad can pull an order
forward, and the 14-day repeat gap then removes an order the shop would have had later.
The count runs for 7 days after the agent's last day so that late effects are included.

## 2. Every mechanism number is assumed, not measured

None of the numbers in `adtruth/params.py` or `adtruth/scenarios.py` comes from a real ad
account. I set them by looking only at descriptive outputs of single test campaigns, and
I aimed for ranges that practitioners commonly quote:

| Output of one test campaign on a third of the budget | Range across the 12 scenarios |
|---|---|
| Cost per 1,000 impressions, conversion campaigns | ₹127 to ₹250 |
| Cost per 1,000 impressions, reach campaign on the broad audience | ₹51 to ₹69 |
| Click rate, conversion campaigns | 0.28% to 0.90% |
| Platform ROAS, prospecting (broad, interest, lookalike) | 1.2 to 21.2 |
| Platform ROAS, retargeting | 4.4 to 23.3 |
| Platform ROAS, past customers | 4.0 to 23.6 |
| True incremental ROAS, prospecting | 1.0 to 5.2 |
| True incremental ROAS, retargeting | 1.3 to 3.1 |
| True incremental ROAS, past customers | 1.0 to 3.1 |
| Share of impressions shown outside the shop's market, broad conversion campaign | 31% to 60% |

`python -m adtruth.describe` writes this table's numbers to
`results/market_description.json` (three seeds pooled per cell). While setting the numbers
I used scratch scripts that computed the same things. The repo script reproduces what I
saw then, with one exception: my scratch notes had the click rate at 0.4% to 1.3%. I
could not reconstruct how that figure was computed, so the script's definition (clicks
over all impressions, including those shown outside the market) is the one that stands.

These numbers describe the simulated market. They are not benchmark results and they are
not forecasts for any real shop.

What I looked at while setting them: the table above, plus whether at least one simple
plan made money in most scenarios and whether spending the whole budget on one audience
lost money in most. What I did not look at: any baseline policy, the oracle, or the
ranking comparison in acceptance check 5. None of that code existed when the numbers
were frozen, in commit `d5d3680`. Since then
`git diff d5d3680 HEAD -- adtruth/params.py adtruth/scenarios.py` shows only text: the
`brief` each agent is told, and one story sentence corrected to match its number
(decision 10).

## 3. Most of the town is a pool, not people

A shop's ads reach many people who will not buy from it this month. Simulating each of
them would make runs slow. They are kept as one pool with known price and score
distributions, so the number and cost of their impressions above any ranking cut-off has
a closed form (`Simulator._deliver`). They absorb money and impressions, they click a
little, and they never order. Without this pool one campaign reached half the market
every day and claimed almost every organic sale, which is not how small budgets behave.

Limit: people in the pool never move into the market, and their clicks do not join the
retargeting audience.

## 4. Holdout tests fix their population on the first day

A holdout test compares pixel-observed orders per person between a random control group
(no ads from that campaign) and the rest, then scales by pixel coverage. The test covers
people who were in the audience on its first day. If it kept adding people who joined
later, the two groups would stop being comparable for retargeting: ads create clicks,
clicks create site visitors, and only the test group can get them.

The cost of a test is the sales the control group does not get. There is no fee.

## 5. Tracking is a scenario fact

`track_rate` is the share of buyers whose orders the pixel can see. It is high for
online stores and lower for shops that mostly sell in person. So the platform can claim
more sales than ads caused (credit for organic buyers) and also see fewer sales than
ads caused (orders it cannot track). Both happen in this benchmark, and both are
reported.

## 6. The oracle is a search with hindsight, and it is reported as that

`oracle.py` knows the world it plays in. It tries plans by running the real simulator and
keeps the best one: every audience with either objective at five budget levels, then
combinations by coordinate ascent, then finer budgets, the second-best creative and three
ten-day phases with their own budget multipliers. The plan it finds is then played
through the public API, so it is a legal plan with a true score.

Two limits follow, and both are stated wherever the oracle's numbers appear:

- It is a lower bound on the best possible plan. The search is not exhaustive.
- It is an upper reference for agents, not a target. It knows which days were lucky.
  `evaluate.py` replays each oracle plan on a different seed of the same scenario and
  reports that number next to the oracle's own (`results/tables.md`).

The search is not started from any baseline's choices, so acceptance check 4 can fail: a
baseline could find a plan the search missed. `verify.py` reports how often that
happened.

## 7. What "the agent cannot read hidden state" covers

- One door. `Session.call(method, params)` is the only way in. It checks every field's
  type and range, refuses unknown methods and unknown fields, and builds every reply
  from a fixed list of public values.
- Another process for agents that are not trusted. `protocol.serve` starts the agent in
  an empty folder with a clean environment and talks to it over a pipe, with limits on
  line size, number of calls and time. A watchdog ends the agent at the time limit even
  if the referee is blocked writing to it.
- Seeds come from a salt. The code is public, so anyone who knows a seed can rebuild the
  truth. Results in this repository use a public salt so they can be reproduced. To test
  an agent you do not trust, give `--salt-file` a secret it has never seen.

Not covered, and said so in the README: an agent running as the same operating-system
user can attack the referee process itself, and an agent inside the same Python process
(the Gymnasium env, `LocalClient`) can read any object. For a hostile agent, run the
referee in a container or as another user.

The red-team suite also runs every attack against a server with one hole planted for it.
If the suite ever stops noticing a planted hole, check 6 fails. A check that cannot fail
proves nothing.

## 8. Baselines are simple, and were not optimised

Each baseline is a few lines with settings chosen by reasoning: review every three days,
move a fifth of a budget, ten-day tests on 30% of an audience. I ran trial benchmarks
while writing them, to fix bugs and to see that each did what its description says, so
they are not blind to the simulator. No grid search or tuning loop was run on them.

`policies.py` changed once after the first full results, to fix a crash (decision 10).
The fix changes no decision rule, and the acceptance run's 144 baseline episodes came
out identical before and after it.

Thompson sampling with holdout tests does not beat the simpler baselines in total. I
left that as it is. At these budgets a ten-day test on one audience is noisy and costs
sales, and turning measured lift into profit is the problem this benchmark poses.

## 9. The replay page and the chart: form first, colour last

The headline chart is a dot plot of two ratios per scenario on one axis, because the
claim is a comparison of two numbers of the same unit. The replay page draws both sales
lines on one rupee axis and shades the gap between them. Neither uses a second y-axis.
Colours are two fixed series colours, checked for colour-blind separation and contrast
on both the light and the dark surface with a palette validator before use. Orange on
white is under 3:1 contrast, so the page always shows direct labels and offers the same
numbers as a table.

## 10. Small corrections after the freeze

- The `d2c_5000` story said one person in five had bought before. The frozen number is
  `customer_frac=0.14`, about one in seven. I corrected the sentence, not the number.
- Running ten seeds instead of three crashed the chase-ROAS baseline on two episodes
  of `gym_2000`: moving budgets in steps had summed to ₹2000.0000000000002, a hair over
  the cap, and the API rightly refused it. The baseline now clamps a budget to the cap.
  The same run showed that an API refusal inside a worker process hung the benchmark
  instead of reporting the error, because the exception could not be pickled. Fixed.
- The referee could be stalled by an agent that sent requests and never read the
  replies. The fifteen attacks did not include this. It is fixed with a watchdog and
  covered by `tests/test_run.py`.
- `protocol.serve` used POSIX-only calls. It now reads the pipe on a thread and has a
  Windows branch for stopping the agent. The Windows branch was not run on Windows while
  the project was being built; the CI file runs the tests and the fast checks on Windows
  and Linux, and runs made on other computers since are recorded in `results/reruns/`.
- A session kept a table of its own bound methods, so every session pointed at itself.
  A finished session, its simulator and its world then stayed in memory until Python's
  cycle collector happened to run, and a benchmark piled up one finished world after
  another. The table now lives on the class and holds names. Measured on Linux with four
  processors, as the summed resident memory of the process tree sampled once a second:
  `python -m adtruth.evaluate --no-oracle --workers 1 --check results/benchmark.json`
  went from 1.86 GB to 0.29 GB, the same command with four workers from 3.01 GB to
  1.12 GB, and `pytest -q` from 1.18 GB to 0.29 GB. No result changed: the 144 published
  episodes are still identical. `tests/test_memory.py` fails on the old code. This was
  found in a review on 25 December 2026, before the project had run on a Windows PC.
- `results/redteam.json` is not the same byte for byte after another run of `verify.py`,
  and it is not meant to be. The red team draws a fresh random salt for every attack, so
  that no attacker can know the world in advance. The fifteen verdicts and every count
  stay the same. One sentence does not: the planted hole for a claimed score quotes the
  score that the leaky referee accepted, and that number comes from the random world. It
  is 11674 in the published file and was between 18652 and 31589 in seven more runs
  during the review of 25 December 2026. No document quotes it.
- "It also runs on Windows" is a sentence nobody can check, so reruns on other computers
  are recorded by a script. `python -m adtruth.rerun` runs the unit tests, the fast checks
  and the published episodes, and writes one file to `results/reruns/`; the table in the
  README is made from those files and from nothing else. The file holds the kind of
  system, the commit and the counts. It deliberately holds no computer name, no user name
  and no path, and a test checks that. The comparison of episodes keeps two counts
  apart: identical to the last digit, and equal to within one part in a billion. The
  second exists because numpy may round the last digit of a float differently on another
  processor or operating system. An episode outside that tolerance fails the rerun.
- The table of reruns does not print a processor count. The record keeps `cpus`, which is
  what Python reported, and `PYTHON_CPU_COUNT` can make Python report fewer processors
  than the computer has. A rerun on a busy computer is started that way on purpose, so
  the number would have read as a fact about the computer when it was a setting of the
  run. The table names the system, the Python version, the commit and the counts.
- INTERVIEW.md is not kept in this repository. CLAUDE.md asks for it. It holds the owner's
  own notes for explaining the project, and nothing the benchmark needs, so it stays with
  the owner.
