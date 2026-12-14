"""MCP server (stdio) that lets AI agents rank chess tournaments for a player.

    uv run ctf-mcp            # or: uvx --from <this package> ctf-mcp

The player types their rating, K-factor, title and federation; no FIDE ID is asked for, so
nobody can look up another player. Stdout carries the protocol: log to stderr only.
"""

import logging
from collections.abc import Callable
from typing import Any

import anyio
import anyio.from_thread
import anyio.to_thread
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from ..profile import ProfileError
from . import tools
from .data import SourceUnavailable, Store, default_data_dir

log = logging.getLogger("chess_tournament_finder.mcp")

INSTRUCTIONS = """\
Ranks upcoming over-the-board chess tournaments for one player by expected FIDE rating gain.
Ask the player for their FIDE standard rating, K-factor (40, 20 or 10), title (if any) and
federation; never ask for a FIDE ID. Call check_profile first, then rank_for_player.
All numbers come from these tools: do not compute or adjust ratings yourself, do not list
other players' names, and always give each tournament's source_url. This release covers
Germany and the rating-gain goal only. The first call of a day can take 10 minutes or more
while entry lists are read politely from chess-results.com."""


def build_server(store: Store) -> MCPServer:
    server = MCPServer("chess-tournament-finder", instructions=INSTRUCTIONS)

    async def in_thread(ctx: Context, work: Callable[[Callable[[str], None]], Any]) -> Any:
        """Run blocking work in a worker thread; relay its status lines as progress."""
        step = 0

        def progress(message: str) -> None:
            nonlocal step
            step += 1
            log.info(message)
            anyio.from_thread.run(lambda: ctx.report_progress(step, message=message))

        try:
            return await anyio.to_thread.run_sync(lambda: work(progress))
        except (tools.ToolInputError, ProfileError, SourceUnavailable) as error:
            raise ToolError(str(error)) from error

    @server.tool(structured_output=True)
    def check_profile(rating: int, k_factor: int, title: str = "",
                      federation: str = "GER") -> dict[str, Any]:
        """Check the player's profile before ranking: FIDE standard rating (1000-2900),
        K-factor (40, 20 or 10, FIDE Handbook B.02 8.3.3), title (GM, IM, FM, CM, WGM, WIM,
        WFM, WCM or empty) and three-letter FIDE federation code (OTH outside Europe).
        Returns the profile as the ranking will use it. No FIDE ID is needed or accepted."""
        try:
            return tools.profile_summary(rating, k_factor, title, federation)
        except ProfileError as error:
            raise ToolError(str(error)) from error

    @server.tool(structured_output=True)
    async def find_tournaments(ctx: Context, country: str = "Germany",
                               months_ahead: int = 3) -> dict[str, Any]:
        """List upcoming FIDE-rated classical Swiss tournaments that publish an entry list:
        name, dates, city, rounds, field size, source URL and the date the entry list was
        fetched. No player data is returned. country: 'Germany' in this release.
        months_ahead: 1 to 6."""
        def work(progress):
            code = tools.country_code(country)
            months = tools.months_ahead(months_ahead)
            found, snapshot_date, notes = store.tournaments(code, progress)
            today = store.today()
            return {"country": tools.COUNTRIES[code],
                    **tools.tournament_list(found, snapshot_date, today, months),
                    "notes": notes}
        return await in_thread(ctx, work)

    @server.tool(structured_output=True)
    async def rank_for_player(ctx: Context, rating: int, k_factor: int, title: str = "",
                              federation: str = "GER", country: str = "Germany",
                              months_ahead: int = 3, goal: str = "rating_gain",
                              limit: int = 10) -> dict[str, Any]:
        """Rank upcoming tournaments for the player, best first. Per tournament: seed
        position, field size, average expected rated opponent, expected rating change, a
        one-line explanation, source URL and entry-list fetch date. Profile arguments as in
        check_profile. country: 'Germany'. months_ahead: 1 to 6. goal: 'rating_gain' (norm
        checks are not available yet). limit: how many to return, 1 to 50."""
        def work(progress):
            profile = tools.validate_profile(rating, k_factor, title, federation)
            code = tools.country_code(country)
            months = tools.months_ahead(months_ahead)
            tools.goal_name(goal)
            found, snapshot_date, notes = store.tournaments(code, progress)
            notes += store.ensure_rating_list(progress)
            progress(f"Simulating {len(found)} tournaments for rating {rating}...")
            records = store.records(found, rating, snapshot_date)
            result = tools.ranking(records, snapshot_date, profile, store.today(), months, limit)
            return {"country": tools.COUNTRIES[code], **result, "notes": notes}
        return await in_thread(ctx, work)

    return server


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    data_dir = default_data_dir()
    log.info("data directory: %s", data_dir)
    build_server(Store(data_dir)).run()


if __name__ == "__main__":
    main()
