# Chess Tournament Finder

<!-- mcp-name: io.github.joelynli0110/chess-tournament-finder -->

Find over-the-board chess tournaments that fit you. Enter your rating, K-factor, title and
federation (no FIDE ID, so nobody can look up another player) and it ranks upcoming
FIDE-rated Swiss tournaments by the rating you could gain, and shows which fields allow a
title norm. You run it on your own computer: it collects the data for you, and nothing about
you leaves your machine.

![Results for a player rated 1850 with K-factor 20: upcoming tournaments ranked by expected rating gain, with dates, rounds, seed, average opponent rating and the expected change](https://raw.githubusercontent.com/joelynli0110/chess-tournament-finder/main/docs/images/results.png)

*Results for a player rated 1850 (K-factor 20). Each tournament links to its source page.*

**No data is included.** The tool fetches public tournament pages from
[chess-results.com](https://chess-results.com) and the FIDE rating list when you run it, and
keeps them in `data/` on your machine. You are responsible for using these sources in line
with their terms and your local law. Keep the default rate limits.

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you).

    uv sync
    uv run python -m chess_tournament_finder.fide_update
    uv run python -m chess_tournament_finder.collect --federations GER
    uv run python -m chess_tournament_finder.precompute
    uv run uvicorn chess_tournament_finder.web.app:app

Then open <http://127.0.0.1:8000> and enter your rating, K-factor, title and federation.

- `fide_update` downloads the FIDE standard rating list (about 13 MB) once a month.
- `collect` reads entry lists of upcoming tournaments for the federations you name: any
  member of the European Chess Union, by FIDE code (`GER`, `AUT`, `ITA`, `ESP`, `HUN`, `ENG`,
  ...). Name only the countries you would travel to: each one adds several minutes, because
  requests are spaced at least 5 seconds apart. Some federations publish few tournaments on
  chess-results.com (Poland, Denmark and Luxembourg have almost none).
- `precompute` prepares the scores the web page shows. Run it after each `collect`.

Run `collect` and `precompute` again when you want fresh entry lists. A page is fetched at
most once a day; later runs that day read the local cache.

## How the ranking works

- **Expected gain:** the FIDE rating change if you perform 100 points above your rating,
  against opponents estimated from the current entry list with a simple Swiss simulation.
- **Norms:** whether the field could allow an IM, GM, WIM or WGM norm (FIDE Handbook B.01)
  and the score you would need. Tournament conditions (time control, arbiter, rounds per
  day) are not checked.

Every FIDE rule in the code cites its Handbook article and has tests.

## Use with AI agents

The same ranking is available to AI agents through an MCP server (`ctf-mcp`, three tools:
`check_profile`, `find_tournaments`, `rank_for_player`) and a skill that tells the agent how to
use them. Ask, for example: "Which German tournament should I play in the next 3 months to gain
rating? I'm rated 1850 with K 20." The agent asks for your rating and K-factor, never a FIDE
ID, and every number in its answer comes from the tools.

This release covers **Germany** and the **rating-gain** goal. The first ranking of a day reads
every German entry list politely (5 seconds between requests), so it can take 10 minutes or
more; later calls that day use the cache and take under a minute. Requires
[uv](https://docs.astral.sh/uv/).

### Claude Code plugin

In Claude Code:

    /plugin marketplace add joelynli0110/chess-tournament-finder
    /plugin install chess-tournament-finder@chess-tournament-finder

Or from a shell: `claude plugin marketplace add joelynli0110/chess-tournament-finder`, then
`claude plugin install chess-tournament-finder@chess-tournament-finder`. The plugin keeps its
cache in Claude Code's plugin data folder.

### Other MCP clients

Add a stdio server to your client's MCP configuration (Claude Desktop, Cursor and others use
this shape):

```json
{
  "mcpServers": {
    "chess-tournament-finder": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/joelynli0110/chess-tournament-finder", "ctf-mcp"]
    }
  }
}
```

Data is cached in `CTF_DATA_DIR` if you set it (add an `"env"` entry), otherwise in a per-user
cache folder (`%LOCALAPPDATA%\chess-tournament-finder` on Windows,
`~/Library/Caches/chess-tournament-finder` on macOS, `~/.cache/chess-tournament-finder` on
Linux). If your client stops long tool calls early, raise its tool timeout or simply ask again:
the collection continues in the background and the next call reads the cache.

### Other agents (skill only)

Copy [`plugin/skills/find-tournaments/`](https://github.com/joelynli0110/chess-tournament-finder/blob/main/plugin/skills/find-tournaments/) into your agent's
skills folder (its documentation says where) and add the MCP server as above. The skill follows
the Agent Skills format.

## Development

    uv run pytest

Rules for contributors ([CONTRIBUTING.md](https://github.com/joelynli0110/chess-tournament-finder/blob/main/CONTRIBUTING.md)): never commit anything from `data/`; test data uses invented players
and tournaments; user-facing strings go in `src/chess_tournament_finder/web/locales/`.

## Hosting it yourself (optional)

`Dockerfile`, `compose.yaml` and `deploy/` run the same app on a server with a daily
collection job. A public site has legal duties (in Germany an imprint and a privacy policy);
the imprint page appears only once `data/imprint.json` is filled in from
`deploy/imprint.example.json`. If people ask you to remove their data, list their FIDE IDs in
`data/excluded_fide_ids.txt` and run `uv run python -m chess_tournament_finder.retention`.

## License

Code: [Apache-2.0](https://github.com/joelynli0110/chess-tournament-finder/blob/main/LICENSE). Flag icons (MIT), Lucide icons (ISC) and the Barlow fonts (OFL)
keep their own licenses in `src/chess_tournament_finder/web/static/`.
