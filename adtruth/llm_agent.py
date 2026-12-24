"""Optional: let a Claude model play episodes through tool use.

    python -m adtruth.llm_agent --run --model claude-opus-5-6 --seeds 3 --cap-usd 5

This spends real money, so it does nothing unless ``--run`` is given and
ANTHROPIC_API_KEY is set. Otherwise it records "not run" in results/model_eval.json.
Spend is tracked in results/spend.json and the run stops before a request that could
cross the cap.

The model is not trusted with anything: it only ever sees tool results from the public
API. The loop itself is ordinary trusted code in this process.
"""

from __future__ import annotations

import argparse
import json
import os

from . import console_utf8
from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# US dollars per million tokens (input, output), as listed on 2026-12-10. Check current
# prices before a large run; pass --price-in and --price-out to override.
PRICES = {"claude-opus-5-6": (4.00, 20.00), "claude-sonnet-5-6": (2.00, 10.00),
          "claude-haiku-5-5": (0.10, 0.50), "claude-fable-5-2": (8.00, 40.00)}
CACHE_WRITE, CACHE_READ = 1.25, 0.10          # multiples of the input price
MAX_TOKENS = 4000

SYSTEM = (
    "You manage paid social ads for a small shop for 30 days through the tools you are given. "
    "Your goal is the highest true incremental profit: extra order value that ads cause, times the "
    "shop's margin, minus ad spend. You never see that number. The platform's report gives ads credit "
    "for orders that would have happened anyway, and it cannot see some orders at all, so platform "
    "ROAS can mislead in either direction. The shop ledger shows all orders. A holdout test measures "
    "the true lift of one campaign, with noise, and holds ads back from part of its audience while it "
    "runs. Spending nothing scores zero. Start with get_account. Use advance_days to let time pass. "
    "Keep your reasoning short.")

_NUM, _INT, _STR = {"type": "number"}, {"type": "integer"}, {"type": "string"}


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties or {},
                             "required": list(required), "additionalProperties": False}}


TOOLS = [
    _tool("get_account", "The shop, the rules, audience sizes, your campaigns and tests, and the day number."),
    _tool("create_campaign", "Start a campaign. optimize is 'conversions' or 'reach'. Budget is rupees per day.",
          {"audience": _STR, "creative": _INT, "optimize": _STR, "daily_budget": _NUM},
          ("audience", "creative", "optimize", "daily_budget")),
    _tool("update_campaign", "Change a campaign. status is 'active' or 'paused'. Large edits restart learning.",
          {"campaign_id": _INT, "daily_budget": _NUM, "audience": _STR, "creative": _INT,
           "optimize": _STR, "status": _STR}, ("campaign_id",)),
    _tool("start_holdout", "Hold ads back from a random share of a campaign's audience to measure true lift.",
          {"campaign_id": _INT, "fraction": _NUM, "days": _INT}, ("campaign_id", "fraction", "days")),
    _tool("get_holdout", "Result of a holdout test once it has ended.", {"holdout_id": _INT}, ("holdout_id",)),
    _tool("read_report", "Platform report by campaign and day. Conversions can arrive two days late.",
          {"first_day": _INT, "last_day": _INT}),
    _tool("read_shop", "The shop's own ledger by day: all orders, revenue and what the pixel saw.",
          {"first_day": _INT, "last_day": _INT}),
    _tool("advance_days", "Run the ads for this many days (1 to 10).", {"days": _INT}, ("days",)),
]
API_METHODS = {t["name"] for t in TOOLS} - {"advance_days"}


class Spend:
    """Money spent on model calls, kept on disk so a crash cannot lose count."""

    def __init__(self, path: str, cap_usd: float, price_in: float, price_out: float):
        self.path, self.cap = path, cap_usd
        self.price_in, self.price_out = price_in, price_out
        self.spent, self.requests = 0.0, 0
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            self.spent, self.requests = old.get("spent_usd", 0.0), old.get("requests", 0)

    def cost(self, usage) -> float:
        get = lambda k: getattr(usage, k, 0) or 0
        tokens_in = (get("input_tokens") + CACHE_WRITE * get("cache_creation_input_tokens")
                     + CACHE_READ * get("cache_read_input_tokens"))
        return (tokens_in * self.price_in + get("output_tokens") * self.price_out) / 1e6

    def charge(self, usage) -> None:
        self.spent += self.cost(usage)
        self.requests += 1
        self.save()

    def can_afford(self, input_tokens_guess: int) -> bool:
        worst = (input_tokens_guess * CACHE_WRITE * self.price_in + MAX_TOKENS * self.price_out) / 1e6
        return self.spent + worst <= self.cap

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"cap_usd": self.cap, "spent_usd": round(self.spent, 6), "requests": self.requests}, f, indent=1)
        os.replace(tmp, self.path)


def run_tool(session: Session, name: str, args) -> tuple[str, bool]:
    """Execute one tool call from the model. Returns (text for the model, is_error)."""
    if name == "advance_days":
        days = args.get("days") if isinstance(args, dict) else None
        if type(days) is not int or not 1 <= days <= 10:
            return "days must be a whole number from 1 to 10", True
        out = {"ok": False, "error": {"code": "episode_over", "message": "the episode is over"}}
        for _ in range(days):
            out = session.call("advance_day", {})
            if not out["ok"] or out["result"]["done"]:
                break
    elif name in API_METHODS:
        out = session.call(name, args)
    else:
        return "unknown tool", True
    if out["ok"]:
        return json.dumps(out["result"]), False
    return json.dumps(out["error"]), True


def play_episode(client, model: str, session: Session, spend: Spend, *, effort: str = "medium",
                 fallbacks: bool = True, max_requests: int = 80) -> dict:
    """Drive one episode. ``client`` is an ``anthropic.Anthropic`` or anything shaped like it."""
    messages = [{"role": "user", "content": "A new 30-day episode has started. Begin."}]
    guess, requests, status = 3000, 0, "finished"
    while not session.done:
        if requests >= max_requests:
            status = "stopped: request limit"
            break
        if not spend.can_afford(guess):
            status = "stopped: cost cap"
            break
        kwargs = dict(model=model, max_tokens=MAX_TOKENS, system=SYSTEM, tools=TOOLS, messages=messages,
                      cache_control={"type": "ephemeral"}, output_config={"effort": effort})
        if fallbacks:      # a declined request is re-run on a fallback model inside the same call
            response = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                   fallbacks="default", **kwargs)
        else:
            response = client.messages.create(**kwargs)
        requests += 1
        spend.charge(response.usage)
        u = response.usage
        guess = sum(getattr(u, k, 0) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                                    "cache_read_input_tokens", "output_tokens")) + 2000
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    text, is_error = run_tool(session, block.name, block.input)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": text,
                                    **({"is_error": True} if is_error else {})})
            messages.append({"role": "user", "content": results})
        elif response.stop_reason == "end_turn":
            messages.append({"role": "user", "content": "The episode is not over. Carry on, and call "
                                                        "advance_days when you are done for the day."})
        elif response.stop_reason == "pause_turn":
            continue
        else:                         # max_tokens, refusal and anything else: run no tools, stop here
            status = f"stopped: {response.stop_reason}"
            break
    return {"status": status, "requests": requests, "day_reached": session.day}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", action="store_true", help="really call the API and spend money")
    ap.add_argument("--model", default="claude-opus-5-6")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--scenarios", nargs="*", default=None)
    ap.add_argument("--cap-usd", type=float, default=5.0)
    ap.add_argument("--price-in", type=float, default=None)
    ap.add_argument("--price-out", type=float, default=None)
    ap.add_argument("--no-fallbacks", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "model_eval.json"))
    a = ap.parse_args(argv)
    console_utf8()

    def write(obj):
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, indent=1)

    if not a.run or not os.environ.get("ANTHROPIC_API_KEY"):
        reason = "--run was not given" if not a.run else "ANTHROPIC_API_KEY is not set"
        write({"status": "not run", "reason": reason, "model": a.model, "episodes": []})
        print(f"model evaluation not run: {reason}")
        return 0
    if a.model not in PRICES and (a.price_in is None or a.price_out is None):
        print(f"no price on file for {a.model}; pass --price-in and --price-out (dollars per million tokens)")
        return 2
    price_in = a.price_in if a.price_in is not None else PRICES[a.model][0]
    price_out = a.price_out if a.price_out is not None else PRICES[a.model][1]

    import anthropic
    client = anthropic.Anthropic()
    spend = Spend(os.path.join(ROOT, "results", "spend.json"), a.cap_usd, price_in, price_out)
    episodes, status = [], "run"
    for key in (a.scenarios or list(SCENARIOS)):
        for index in range(a.seeds):
            session = Session(key, episode_seed(PUBLIC_SALT, key, index))
            try:
                info = play_episode(client, a.model, session, spend, effort=a.effort,
                                    fallbacks=not a.no_fallbacks)
            except anthropic.APIError as e:
                info = {"status": f"stopped: API error ({e.__class__.__name__})", "day_reached": session.day}
            truth = Referee(session).finish()       # unfinished days run with the last settings
            episodes.append({"scenario": key, "seed_index": index, **info,
                             **{k: truth[k] for k in ("spend", "claimed_revenue", "platform_roas",
                                                      "true_incremental_revenue", "true_iroas",
                                                      "true_incremental_profit")}})
            write({"status": status, "model": a.model, "effort": a.effort, "spent_usd": round(spend.spent, 4),
                   "cap_usd": a.cap_usd, "episodes": episodes})
            print(f"{key} seed {index}: {info['status']}, profit {truth['true_incremental_profit']:.0f}, "
                  f"spent ${spend.spent:.2f}", flush=True)
            if info["status"] != "finished":
                status = "stopped early"
                write({"status": status, "model": a.model, "effort": a.effort,
                       "spent_usd": round(spend.spent, 4), "cap_usd": a.cap_usd, "episodes": episodes})
                return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
