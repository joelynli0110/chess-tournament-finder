# Contributing

Thanks for helping. Bug reports, FIDE rule corrections and new data sources are the most
useful contributions; there is an issue template for each.

## Set up

Requires [uv](https://docs.astral.sh/uv/).

    uv sync
    uv run pytest

The tests need no network access and no downloaded data.

## Ground rules

These rules keep the tool correct and keep the sites it reads willing to be read. A pull
request that breaks one of them will not be merged.

1. **FIDE rules are never guessed.** Rating-change formulas, K-factors, title thresholds and
   norm requirements come from the [FIDE Handbook](https://handbook.fide.com/). Cite the
   article (for example `# FIDE B.02 8.3.3`) in a comment next to the code, and cover the
   rule with tests. If the Handbook is unclear, open an issue instead of picking a reading.
2. **Polite scraping.** Every copy of this tool reads the same sites, so volume adds up. Do not
   lower `MIN_DELAY_SECONDS` in `fetch.py`, do not bypass the daily page cache, do not add
   countries to the defaults, and keep the project URL in the User-Agent. Read only public
   pages that need no login.
3. **Compute, don't republish.** Output shows computed metrics (seed, expected rating change,
   norm eligibility) and links to the source page. Never show or export full entry lists or
   other players' names.
4. **No data in the repository.** Cached pages, rating lists and other downloads live in
   `data/`, which is git-ignored. Test fixtures use invented players and tournaments only.
5. **No user data stored.** Results are computed per request from the typed-in profile. Do not
   ask for or look up a FIDE ID.
6. **Pure calculation code.** Scoring and rating functions take plain data and return plain
   data, with no network or file access.
7. **Translations, not inline strings.** User-facing text goes into
   `src/chess_tournament_finder/web/locales/*.json`. Add new keys to every language file; an
   English placeholder in the other files is fine if you do not speak the language.
8. **English** for code, comments, commit messages and docs.

## Adding a data source

Open a "New data source or country" issue first, so we can check the site's terms together.
A connector fetches through `PoliteClient` in `fetch.py`, parses pages into the same plain
records as `parse.py` and comes with tests built from small, invented HTML fixtures.

## Pull requests

- Keep each pull request to one change, with tests.
- Run `uv run pytest` before you push; CI runs it on Linux and Windows.
- Describe what changed for the player, not only in the code.

By contributing you agree that your contribution is licensed under the Apache License 2.0.
