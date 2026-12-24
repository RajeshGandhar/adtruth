# Decisions

A running record of choices that shape the results. Newest at the bottom.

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

| Output | Where it landed (3 seeds, 12 scenarios) |
|---|---|
| Cost per 1,000 impressions, conversion campaigns | ₹127 to ₹250 |
| Cost per 1,000 impressions, reach campaigns | ₹51 to ₹69 |
| Click rate | 0.4% to 1.3% |
| Platform ROAS, one prospecting campaign on a third of the budget | 1.2 to 21 |
| Platform ROAS, one retargeting campaign | 4 to 23 |
| True incremental ROAS, same campaigns | 1.0 to 5.2 |
| Share of impressions shown to people outside the shop's market, broad conversion campaign | 31% to 60% |

These came from `/tmp` scratch scripts during development and are not benchmark results.
The numbers a reader should rely on are the ones `verify.py` and `evaluate.py` write to
`results/`.

What I looked at while setting them: the table above, plus whether at least one simple
plan made money in most scenarios and whether spending the whole budget on one audience
lost money in most. What I did not look at: any baseline policy, the oracle, or the
ranking comparison in acceptance check 5. None of that code existed when the numbers
were frozen (the commit that adds this file).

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
