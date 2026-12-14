"""What the agent tools return, built from collected data. Pure: plain data in, plain data out.

No rating logic lives here: numbers come from ``web.recommend.recommend`` (the same ranking as
the web UI) and sentences from ``explain``. Output follows "compute, don't republish": no
player names, FIDE IDs or entry lists, only counts and computed metrics, plus the source URL.
"""

from datetime import date

from ..explain import explanation
from ..profile import validate_profile  # noqa: F401  (re-exported for server.py)
from ..scenario import DEFAULT_BOOST
from ..web.recommend import add_months, recommend

# Countries the agent tools cover in this release, by FIDE federation code.
COUNTRIES = {"GER": "Germany"}
COUNTRY_NAMES = {"germany": "GER", "deutschland": "GER", "ger": "GER", "de": "GER", "deu": "GER"}
GOALS = ("rating_gain",)
NOT_YET_GOALS = ("norm", "norms", "title", "title_norm", "im_norm", "gm_norm")
MONTHS_RANGE = (1, 6)  # collection looks 183 days ahead
MAX_RESULTS = 50

ASSUMPTION = (
    f"Expected change is the rating-gain scenario: the FIDE rating change if the player "
    f"performs {DEFAULT_BOOST} points above their current rating, averaged over simulated "
    "Swiss pairings against the entry list as fetched. It compares tournaments; it does not "
    "forecast a result. Entry lists change until a tournament starts.")


class ToolInputError(ValueError):
    """An argument the agent can fix; the message says how."""


def country_code(country: str) -> str:
    code = COUNTRY_NAMES.get((country or "").strip().lower())
    if code is None:
        supported = ", ".join(COUNTRIES.values())
        raise ToolInputError(
            f"Country {country!r} is not supported yet. This release covers: {supported}. "
            "Ask the player whether a German tournament would suit them.")
    return code


def goal_name(goal: str) -> str:
    key = (goal or "").strip().lower().replace(" ", "_").replace("-", "_")
    if key in GOALS:
        return key
    if key in NOT_YET_GOALS:
        raise ToolInputError(
            "Norm checks are not available through the agent tools yet. Offer a ranking by "
            "rating gain instead (goal='rating_gain').")
    raise ToolInputError(f"Goal {goal!r} is not supported. Use goal='rating_gain'.")


def months_ahead(months: int) -> int:
    low, high = MONTHS_RANGE
    if not low <= months <= high:
        raise ToolInputError(f"months_ahead must be between {low} and {high}; got {months}.")
    return months


def _upcoming(start: str | None, today: date, until: date) -> bool:
    return bool(start) and today <= date.fromisoformat(str(start)) <= until


def tournament_list(tournaments: list[dict], snapshot_date: str, today: date, months: int) -> dict:
    """Upcoming tournaments with an entry list, in start order, without any player data."""
    until = add_months(today, months)
    rows = [
        {
            "name": t["name"],
            "start": str(t["start"]),
            "end": str(t["end"]) if t.get("end") else None,
            "city": t.get("details", {}).get("Location", ""),
            "rounds": t["rounds"],
            "field_size": len(t["entries"]),
            "source_url": t["source"],
            "entry_list_fetched": t.get("fetched") or snapshot_date,
        }
        for t in tournaments
        if _upcoming(t.get("start"), today, until)
    ]
    rows.sort(key=lambda row: (row["start"], row["name"]))
    return {"from": today.isoformat(), "until": until.isoformat(), "count": len(rows),
            "tournaments": rows}


def ranking(
    records: list[dict], snapshot_date: str, profile: dict, today: date, months: int, limit: int
) -> dict:
    """Rank site records (see ``precompute.site_record``) for one profile, best first."""
    if not 1 <= limit <= MAX_RESULTS:
        raise ToolInputError(f"limit must be between 1 and {MAX_RESULTS}; got {limit}.")
    rows, hidden = recommend(records, profile, today, months)
    upcoming = [r for r in records if _upcoming(r["start"], today, add_months(today, months))]
    fetched = {r["tnr"]: r.get("fetched") or snapshot_date for r in records}
    ranked = [
        {
            "rank": number,
            "name": row["name"],
            "start": row["start"],
            "end": row["end"],
            "city": row["location"],
            "rounds": row["rounds"],
            "seed": row["seed"],
            "field_size": row["field_size"],
            "average_opponent": row["average_opponent"],
            "expected_change": row["expected_change"],
            "k_factor_used": row["k"],
            "national_rating_limit": bool(row["national_limit"]),
            "explanation": explanation(row),
            "source_url": row["source"],
            "entry_list_fetched": fetched[row["tnr"]],
        }
        for number, row in enumerate(rows[:limit], 1)
    ]
    return {
        "from": today.isoformat(),
        "until": add_months(today, months).isoformat(),
        "goal": "rating_gain",
        "assumption": ASSUMPTION,
        "ranked_total": len(rows),
        "shown": len(ranked),
        "tournaments": ranked,
        "left_out": {
            "rating_limit_not_met": [
                {"name": h["name"], "start": h["start"], "minimum": h["minimum"],
                 "maximum": h["maximum"]} for h in hidden],
            "too_few_entrants_or_rounds_unknown":
                sum(1 for r in upcoming if not r["gain"]),
        },
    }


def profile_summary(rating: int, k_factor: int, title: str, federation: str) -> dict:
    profile = validate_profile(rating, k_factor, title, federation)
    return {**profile, "titles": sorted(profile["titles"])}
