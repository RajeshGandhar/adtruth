Results below were written by `python verify.py` and `python -m adtruth.report` (3 seeds per scenario, public salt).

**Acceptance checks**

| # | Check | Result | Measured |
|---|---|---|---|
| 1 | Same seed gives byte-identical logs across two runs | PASS | 3 of 3 log pairs byte-identical, 73,541 bytes compared |
| 2 | Ad effect zero: true lift exactly 0, platform still claims sales | PASS | true extra orders exactly 0 in 12 of 12 scenarios; the platform still claimed 3,076 orders worth ₹3,257,583 in 12 of 12 |
| 3 | Holdout 95% interval contains the true lift in at least 90% of trials | PASS | interval held the true lift in 192 of 200 trials (96.0%); mean error -1.04 orders; 0 trials had no usable result and count as misses |
| 4 | Oracle beats every baseline in all scenarios | PASS | oracle ahead of all four baselines in 12 of 12 scenarios (mean over seeds); a baseline beat it in 0 of 36 single episodes |
| 5 | Baseline ranking by platform ROAS differs from ranking by true profit in at least 4 scenarios | PASS | rankings differ in 10 of 12 scenarios; the baseline with the best platform ROAS is not the most profitable one in 6 of 12 |
| 6 | Fifteen attacks on hidden state and scoring all fail | PASS | 15 of 15 attacks blocked; the same attacks caught 15 of 15 planted holes |
| 7 | Thirty simulated days run in under ten seconds | PASS | slowest scenario (d2c_5000, five campaigns): 0.75 s including 0.39 s to build the world; limit 10 s |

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

Across the four baselines the platform reported ₹43,583,164 of sales and ads caused ₹13,138,455: ₹3.32 reported per ₹1 caused. In 1 of 12 scenarios the platform reported less than ads caused. The average baseline's true return was under break-even in 9 of 12 scenarios, while the reported return was over break-even in 10.
