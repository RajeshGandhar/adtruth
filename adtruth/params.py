"""Mechanism parameters and scenario definitions.

Every number in ``Market`` is an assumption about how paid social works for a
small business. None is measured from a real account. They were set so that
descriptive outputs (cost per thousand impressions, click rate, claimed return
on ad spend) land in ranges that practitioners commonly quote, and were frozen
before the benchmark checks were run. See DECISIONS.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field

AUDIENCES = ("broad", "interest", "lookalike", "retarget", "customers")
OPTIMIZE = ("conversions", "reach")
N_CREATIVES = 4


@dataclass(frozen=True)
class Market:
    # Calendar
    warmup_days: int = 14          # days before the agent starts; no ads; builds visitor pools
    tail_days: int = 7             # days after the agent stops; no ads; lets late effects settle

    # Ad inventory and prices
    slots: int = 2                 # most impressions one person can get from us in a day
    slot_avail: float = 0.75       # chance that a slot is open to us
    cpm: float = 160.0             # rupees per 1,000 impressions, typical cold user
    price_sigma: float = 0.45      # spread of prices (lognormal)
    hot_price_premium: float = 1.0 # rivals pay more for people who look ready to buy

    # People outside the shop's market. They can be shown ads and can click, but they do not
    # buy this month. They are tracked as one pool, not one by one.
    outside_interest: float = 0.05   # share of them inside the "interest" audience
    outside_lookalike: float = 0.01  # share of them inside the "lookalike" audience
    outside_score: float = -0.7      # how the platform's conversion score rates them, on average
    outside_score_sd: float = 0.9
    outside_ctr: float = 0.7         # their click rate relative to an average person in the market

    # Demand
    spell_mean_days: float = 5.0   # how long a person stays in the market
    h_cold: float = 2e-5           # daily purchase chance when not shopping
    visit_consider: float = 0.25   # daily site visit chance when shopping and considering us
    visit_cold: float = 0.003      # daily site visit chance otherwise
    cooldown_days: int = 14        # no repeat order within this many days

    # What ads can do. Each is the largest daily effect at full exposure.
    kappa: float = 0.15            # lift on a shopper who already considers us, as a share of their hazard
    conquest_frac: float = 0.14    # hazard added to a shopper who did not consider us, as a share of h_hot
    demand_frac: float = 0.03      # hazard added to a person who was not shopping, as a share of
                                   # the category's average daily purchase rate among people who consider the shop
    adstock_decay: float = 0.75    # share of ad memory kept each day
    adstock_half: float = 2.0      # exposure scale in 1 - exp(-A / adstock_half)
    fatigue_half: float = 8.0      # views of one creative at which its effect halves
    fatigue_power: float = 1.5

    # Clicks
    ctr: float = 0.009             # click rate for an average cold user and average creative

    # Platform measurement
    click_window: int = 7          # days: a click this recent takes credit for an order
    view_window: int = 1           # days: a view this recent takes credit when there was no click
    retarget_window: int = 14      # days a visitor stays in the retargeting pool
    lag_probs: tuple = (0.6, 0.3, 0.1)  # report delay of 0, 1, 2 days
    hot_detect: float = 0.5        # chance per day the platform flags a real shopper
    hot_false_pos: float = 0.04    # chance per day it flags a non-shopper

    # Delivery optimisation. Score = exp(strength * b . features + noise * e).
    b_visit: float = 1.0
    b_customer: float = 0.5
    b_hot: float = 2.0
    b_prop: float = 0.8
    b_click: float = 0.3
    learn_days: int = 7
    learn_conversions: int = 10
    learn_strength: tuple = (0.4, 0.7, 1.0)   # learning, learning limited, active
    learn_noise: tuple = (1.5, 1.2, 1.0)
    learn_cost: tuple = (1.12, 1.05, 1.0)
    reach_learn_days: int = 3
    big_edit: float = 0.20         # budget change beyond this share restarts learning

    # Account rules
    min_budget: float = 50.0
    max_campaigns: int = 6
    holdout_min_days: int = 3
    holdout_max_days: int = 14
    holdout_min_frac: float = 0.1
    holdout_max_frac: float = 0.5

    # Global switch for the null test: 0 turns every ad effect off.
    ad_effect: float = 1.0


@dataclass(frozen=True)
class Event:
    kind: str          # festival | rival | pixel_outage | pixel_double
    start: int         # first agent day, inclusive
    end: int           # last agent day, inclusive
    strength: float = 1.0


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    story: str               # for people reading results; may mention things the owner cannot know
    daily_budget: float      # rupees per day the agent may spend
    population: int          # people in the shop's market, simulated one by one
    aov: float               # average order value, rupees
    margin: float            # share of order value kept as gross profit
    enter_rate: float        # daily chance an average person starts shopping in this category
    h_hot: float             # daily purchase chance of a shopper who considers this shop
    awareness: float         # chance a shopper who is not a customer considers this shop
    customer_frac: float     # share of people who are past customers at the start
    track_rate: float = 0.8  # share of buyers whose orders the pixel can see
    outside_ratio: float = 4.0   # people in town outside the shop's market, per person inside it
    days: int = 30
    brief: str = ""          # what the agent is told: only what a shop owner would know
    events: tuple = field(default_factory=tuple)
    audiences: tuple = AUDIENCES
