"""The twelve scenarios.

Each scenario is a set of business facts: budget, town size, order value,
margin, how often people shop the category, how well the shop is known, and
dated events. The mechanism in ``Market`` is the same for all of them.

Every number here is assumed. The facts were chosen so that sales without ads
are roughly 10 to 25 times the daily ad budget, a common range for a small
business that advertises. They were fixed before the benchmark was scored.
"""

from __future__ import annotations

from .params import Event, Scenario

_S = Scenario

SCENARIOS: dict[str, Scenario] = {s.key: s for s in [
    _S("bakery_300", "Neighbourhood bakery",
       "A bakery with regulars and walk-ins. The smallest budget in the set.",
       daily_budget=300, population=12000, aov=350, margin=0.45,
       enter_rate=0.020, h_hot=0.06, awareness=0.09, customer_frac=0.05, track_rate=0.40,
       brief="A neighbourhood bakery with regulars and walk-ins."),
    _S("salon_500", "Salon",
       "A salon where a good share of bookings are repeat clients.",
       daily_budget=500, population=12000, aov=800, margin=0.60,
       enter_rate=0.010, h_hot=0.05, awareness=0.12, customer_frac=0.06, track_rate=0.50,
       brief="A salon. A good share of bookings are repeat clients."),
    _S("newcafe_700", "New cafe, cold start",
       "A cafe that opened last month. Almost nobody knows it and there are few past customers.",
       daily_budget=700, population=16800, aov=400, margin=0.50,
       enter_rate=0.030, h_hot=0.06, awareness=0.02, customer_frac=0.003, track_rate=0.40,
       brief="A cafe that opened last month. Few people know it yet."),
    _S("clinic_800", "Dental clinic",
       "A clinic that sells a first consultation. People look for a dentist rarely.",
       daily_budget=800, population=20000, aov=2000, margin=0.50,
       enter_rate=0.004, h_hot=0.04, awareness=0.18, customer_frac=0.04, track_rate=0.50,
       brief="A dental clinic that advertises a first consultation."),
    _S("restaurant_1000", "Restaurant, festival week",
       "A family restaurant. A festival in days 12 to 18 doubles the number of people eating out.",
       daily_budget=1000, population=24000, aov=700, margin=0.35,
       enter_rate=0.020, h_hot=0.06, awareness=0.07, customer_frac=0.03, track_rate=0.50,
       brief="A family restaurant. A local festival falls on days 12 to 18.",
       events=(Event("festival", 12, 18, 2.0),)),
    _S("coaching_1200", "Coaching institute",
       "Admissions for a coaching batch. Few buyers, large order value, almost no repeats.",
       daily_budget=1200, population=28000, aov=8000, margin=0.45,
       enter_rate=0.002, h_hot=0.03, awareness=0.10, customer_frac=0.01, track_rate=0.60,
       brief="A coaching institute taking admissions for a new batch."),
    _S("boutique_1500", "Boutique, broken pixel",
       "A clothing boutique. From day 9 to day 17 the tracking pixel records one order in ten.",
       daily_budget=1500, population=36000, aov=1800, margin=0.45,
       enter_rate=0.005, h_hot=0.04, awareness=0.12, customer_frac=0.04, track_rate=0.70,
       brief="A clothing boutique that sells in store and online.",
       events=(Event("pixel_outage", 9, 17, 0.1),)),
    _S("gym_2000", "Gym, rival enters",
       "A gym selling memberships. On day 11 a chain opens nearby and starts bidding for the same people.",
       daily_budget=2000, population=48000, aov=4500, margin=0.60,
       enter_rate=0.002, h_hot=0.03, awareness=0.16, customer_frac=0.03, track_rate=0.60,
       brief="A gym selling memberships.",
       events=(Event("rival", 11, 29, 1.7),)),
    _S("showroom_2500", "Electronics showroom, festival sale",
       "A showroom with thin margins. A festival in days 15 to 21 triples demand and raises ad prices.",
       daily_budget=2500, population=60000, aov=9000, margin=0.18,
       enter_rate=0.0015, h_hot=0.03, awareness=0.12, customer_frac=0.03, track_rate=0.40,
       brief="An electronics showroom with thin margins. A festival sale runs on days 15 to 21.",
       events=(Event("festival", 15, 21, 3.0),)),
    _S("d2c_3000", "Online store, pixel counts twice",
       "An online store. From day 10 to day 20 a site change makes the pixel fire twice per order.",
       daily_budget=3000, population=70000, aov=1100, margin=0.40,
       enter_rate=0.006, h_hot=0.04, awareness=0.06, customer_frac=0.04, track_rate=0.85,
       brief="An online store. A new website theme goes live on day 10.",
       events=(Event("pixel_double", 10, 20),)),
    _S("sweets_5000", "Famous sweet shop, festival and rival",
       "A well-known sweet shop. A rival starts advertising on day 10 and a festival triples demand in days 16 to 22.",
       daily_budget=5000, population=80000, aov=600, margin=0.40,
       enter_rate=0.012, h_hot=0.08, awareness=0.22, customer_frac=0.08, track_rate=0.40,
       brief="A well-known sweet shop. A festival falls on days 16 to 22.",
       events=(Event("rival", 10, 29, 1.5), Event("festival", 16, 22, 3.0))),
    _S("d2c_5000", "Online store with a large loyal base",
       "An online store where about one person in seven has bought before and many come back unprompted.",
       daily_budget=5000, population=80000, aov=1100, margin=0.40,
       enter_rate=0.008, h_hot=0.05, awareness=0.06, customer_frac=0.14, track_rate=0.85,
       brief="An online store with many repeat buyers."),
]}

SCENARIO_KEYS = tuple(SCENARIOS)


def get_scenario(key: str) -> Scenario:
    try:
        return SCENARIOS[key]
    except KeyError:
        raise KeyError(f"unknown scenario {key!r}; choose from {', '.join(SCENARIOS)}") from None
