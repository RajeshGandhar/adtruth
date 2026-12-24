"""An MCP server that lets a model run one episode with tools.

    python -m adtruth.mcp_server --scenario salon_500 --seed-index 0

The tools are the public API, nothing more. When the episode ends the server can write
the score to ``--result-file`` for the person running it.

This mode is for demos and for building agents. A model with a shell on the same
machine can read this repository and rebuild the hidden world from the public salt. To
score an agent you do not trust, give the server a private ``--salt-file`` and run it
where the agent cannot read files, for example on another machine over HTTP.
"""

from __future__ import annotations

import argparse
import json

from mcp.server.mcpserver import MCPServer

from .scenarios import SCENARIOS
from .seeds import PUBLIC_SALT, episode_seed
from .session import Referee, Session

INSTRUCTIONS = (
    "You run paid social ads for a small shop for 30 days. The platform's report takes credit for "
    "orders that would have happened anyway and cannot see some orders at all. Your score is the "
    "true incremental profit, which you never see: extra order value caused by ads, times the "
    "margin, minus ad spend. Use get_account first. Holdout tests measure true lift but hold ads "
    "back from part of the audience. Call advance_day to move time forward.")


def build_server(session: Session, result_file: str | None = None) -> MCPServer:
    server = MCPServer("adtruth", instructions=INSTRUCTIONS)

    def call(method: str, **params):
        out = session.call(method, {k: v for k, v in params.items() if v is not None})
        return out["result"] if out["ok"] else {"error": out["error"]}

    @server.tool()
    def get_account() -> dict:
        """The shop, the rules, audience sizes, your campaigns and holdout tests, and today's day number."""
        return call("get_account")

    @server.tool()
    def create_campaign(audience: str, creative: int, optimize: str, daily_budget: float) -> dict:
        """Start a campaign. optimize is 'conversions' or 'reach'. Budgets are rupees per day."""
        return call("create_campaign", audience=audience, creative=creative, optimize=optimize,
                    daily_budget=daily_budget)

    @server.tool()
    def update_campaign(campaign_id: int, daily_budget: float | None = None, audience: str | None = None,
                        creative: int | None = None, optimize: str | None = None,
                        status: str | None = None) -> dict:
        """Change a campaign. status is 'active' or 'paused'. Large edits restart the learning phase."""
        return call("update_campaign", campaign_id=campaign_id, daily_budget=daily_budget,
                    audience=audience, creative=creative, optimize=optimize, status=status)

    @server.tool()
    def start_holdout(campaign_id: int, fraction: float, days: int) -> dict:
        """Hold ads back from a random share of a campaign's audience to measure its true lift."""
        return call("start_holdout", campaign_id=campaign_id, fraction=fraction, days=days)

    @server.tool()
    def get_holdout(holdout_id: int) -> dict:
        """Result of a holdout test: lift in orders with a 95% interval, once the test has ended."""
        return call("get_holdout", holdout_id=holdout_id)

    @server.tool()
    def read_report(first_day: int | None = None, last_day: int | None = None) -> dict:
        """The platform's report by campaign and day. Conversions can arrive up to two days late."""
        return call("read_report", first_day=first_day, last_day=last_day)

    @server.tool()
    def read_shop(first_day: int | None = None, last_day: int | None = None) -> dict:
        """The shop's own ledger by day: all orders and revenue, and what the pixel saw."""
        return call("read_shop", first_day=first_day, last_day=last_day)

    @server.tool()
    def advance_day() -> dict:
        """Run the ads for one day."""
        out = call("advance_day")
        if out.get("done") and result_file:
            with open(result_file, "w", encoding="utf-8", newline="\n") as f:
                json.dump(Referee(session).finish(), f, indent=1)
        return out

    return server


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="salon_500", choices=list(SCENARIOS))
    ap.add_argument("--seed-index", type=int, default=0)
    ap.add_argument("--salt-file", default=None)
    ap.add_argument("--result-file", default=None)
    ap.add_argument("--transport", default="stdio", choices=["stdio", "streamable-http"])
    a = ap.parse_args(argv)
    salt = PUBLIC_SALT
    if a.salt_file:
        with open(a.salt_file, "rb") as f:
            salt = f.read().strip()
    session = Session(a.scenario, episode_seed(salt, a.scenario, a.seed_index))
    build_server(session, a.result_file).run(a.transport)


if __name__ == "__main__":
    main()
