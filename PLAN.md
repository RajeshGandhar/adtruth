# Plan

## Architecture

```
world.py     exogenous randomness: people, in-market spells, prices, all uniform draws.
             Also runs the no-ads world once. Nothing here depends on the agent.
sim.py       the with-ads world: auction, delivery, clicks, purchases, attribution,
             holdouts, truth accounting. Privileged. Holds hidden state.
session.py   the only door for agents: validated dict-in, dict-out calls. Never returns truth.
protocol.py  JSON lines over pipes, so an untrusted agent lives in another process.
env.py       Gymnasium wrapper (client side of the pipe).
mcp_server.py  the same calls as MCP tools.
policies.py  four baselines that use only the session, and the clairvoyant oracle.
evaluate.py  runs policies on scenarios and seeds, writes results/.
redteam.py   15 attacks, plus the same attacks against a deliberately leaky server.
replay.py    builds the static replay page data.
verify.py    the seven acceptance checks.
```

## Why truth is exact

All randomness that decides behaviour is drawn before the agent acts and is indexed by (day, person). The no-ads world and the with-ads world read the same draws. A person buys on a day when their draw is below their purchase hazard. Ads can only raise the hazard. So with ad effect zero the two worlds are identical, and with ad effect on, the difference in orders is the effect of ads and nothing else.

## Order of work

1. world.py and sim.py, with a calibration script that prints CPM, CTR, claimed ROAS and true incremental share.
2. Freeze global parameters and the 12 scenarios. Record this in DECISIONS.md before running checks 4 and 5.
3. session.py, protocol.py, env.py, mcp_server.py.
4. policies.py and evaluate.py.
5. redteam.py.
6. verify.py, tests, CI.
7. Replay page, README chart, REPORT.md, INTERVIEW.md.

## Risks

| Risk | Plan |
| --- | --- |
| Scenarios tuned until check 5 passes would be rigging. | Calibrate only on descriptive market numbers. Freeze, then run check 5 once and report the count. |
| The oracle is a search, not a proof of optimality. | Give it the true simulator and perfect foresight, do not seed it with baseline traces, and report it as a lower bound on the optimum. |
| An in-process agent can read any Python object. | Untrusted agents run in a separate process and get a pipe. OS-level snooping is out of scope and stated in the README. |
| Holdout confidence intervals may under-cover with rare purchases. | Measure coverage over 200 seeded trials and publish the number. |
| Parameters for the Indian market are not measured. | Mark each as "assumed" in the scenario docs. Do not present outputs as forecasts. |
