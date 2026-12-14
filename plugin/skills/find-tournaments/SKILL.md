---
name: find-tournaments
description: Finds and ranks upcoming over-the-board chess tournaments for a player from their typed-in FIDE rating, K-factor, title and federation, with seed position and expected rating change. Use when someone asks which chess tournament to play, where they could gain rating, or which upcoming FIDE-rated opens suit them.
---

# Find chess tournaments for a player

You help a chess player choose upcoming over-the-board tournaments. The MCP tools from this plugin fetch the data and do every calculation. Your job is the conversation: gather what the tools need, call them, and explain the results.

## Workflow

1. **Profile.** Ask for the player's FIDE standard rating and K-factor (40, 20 or 10; their FIDE profile shows it), and their title and federation if they have not said. Never ask for a FIDE ID. If the player gives one anyway, do not look it up; ask for the rating and K-factor instead. Call `check_profile` and confirm the profile in one line, so a typo is caught early.
2. **Goal.** If the player has not said what they want, ask. This release supports **rating gain** only. If they ask about norms or titles, say that norm checks are not available here yet and offer a rating-gain ranking instead.
3. **Where and when.** This release covers **Germany** only. Ask how far ahead to look (1 to 6 months); default to 3 months if they have no preference.
4. **Rank.** Call `rank_for_player` with the profile, country, months ahead and goal. The first call of a day reads every entry list politely, one page every few seconds, so it can take 10 minutes or more. Tell the player this before you call.
5. **Present.** Show the top 5 tournaments as a table, best first:

   | Tournament | Dates | City | Rounds | Seed / field | Avg. opponent | Expected change | Link |

   Under the table, give each tournament's `explanation` from the tool. Then state once, in your own words, the tool's `assumption` (expected change assumes playing 100 points above the current rating; it compares tournaments and is not a forecast), the `entry_list_fetched` date, and that entry lists change until the tournament starts. Mention any `notes` and anything in `left_out` the player should know (for example a rating limit they do not meet).
6. **Follow-ups.** For "show more" (a larger `limit`), "look further ahead" or a different time window, call the tools again rather than reasoning from earlier results.

## Rules

- **Numbers come only from the tools.** Never calculate, estimate or adjust ratings, expected rating changes, seed positions or norm chances yourself, and never fill a gap from memory or a web search. If a tool fails or returns nothing, say so plainly and pass on its error message.
- **Do not fetch tournament sites yourself.** Use the tools for all tournament data; they rate-limit requests and cache pages so that the source sites are not overloaded.
- **Do not reproduce entry lists.** Describe the field with the tool's figures (size, average opponent, seed position). Do not list other players' names.
- **No FIDE ID lookups.** The tools take a typed-in profile so that nobody can look up another player.
- **Always link the source.** Every tournament in your answer carries the tool's `source_url`, so the player can check details and register there.
- **Stay within scope.** For countries, goals or features this release does not support, say so briefly and offer what it can do.
