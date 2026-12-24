"""The smallest AdTruth agent. It uses nothing from this repository.

The protocol is one JSON request per line on stdout and one JSON reply per line on stdin.
Print your own notes to stderr, never to stdout. Score it with:

    python -m adtruth.run --agent "python examples/minimal_agent.py"
"""

import json
import sys


def call(method, **params):
    print(json.dumps({"id": 1, "method": method, "params": params}), flush=True)
    reply = json.loads(sys.stdin.readline())
    if not reply["ok"]:
        raise RuntimeError(reply["error"]["code"] + ": " + reply["error"]["message"])
    return reply["result"]


account = call("get_account")
budget = account["scenario"]["daily_budget"]
print("playing", account["scenario"]["title"], "with", budget, "rupees a day", file=sys.stderr)

# Half the budget on each of two audiences, then let the month run.
call("create_campaign", audience="interest", creative=0, optimize="conversions", daily_budget=budget / 2)
call("create_campaign", audience="lookalike", creative=1, optimize="conversions", daily_budget=budget / 2)
while not call("advance_day")["done"]:
    pass
call("bye")
