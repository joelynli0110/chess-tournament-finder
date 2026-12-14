# Changelog

All notable changes to this project are listed here. Versions follow
[Semantic Versioning](https://semver.org/).

## [0.1.0] - unreleased

First public release, as a tool each player runs on their own machine.

### Added

- Local web page: type your FIDE rating, K-factor, title and federation (no FIDE ID) and get
  upcoming FIDE-rated classical tournaments ranked by expected rating gain.
- Expected gain: the FIDE rating change if you perform 100 points above your rating, against
  opponents estimated from the current entry list with a simple Swiss simulation.
- Norm check: whether the field could allow an IM, GM, WIM or WGM norm (FIDE Handbook B.01)
  and the score you would need. Tournament conditions are not checked.
- Data collection from chess-results.com for any European Chess Union member you name
  (Germany by default), with at least 5 seconds between requests and a daily page cache.
- FIDE standard rating list download, at most once a month.
- Filters by continent and start date (next 1, 3 or 6 months), sorting and paging.
- English, German, French and Chinese versions of the web page.
- First-run guide on the web page when no data has been collected yet.
- MCP server (`ctf-mcp`) with `check_profile`, `find_tournaments` and `rank_for_player`, and a
  Claude Code plugin with the `find-tournaments` skill (Germany, rating gain).
- Optional self-hosting files: Docker Compose, Caddy, a daily job, imprint and privacy pages.
