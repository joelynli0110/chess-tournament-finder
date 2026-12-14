"""One-line explanations of a ranked tournament. Pure: a ranked row in, a sentence out.

The sentence only restates numbers the ranking already computed; it adds no new figures.
"""

from .scenario import DEFAULT_BOOST


def explanation(row: dict, boost: int = DEFAULT_BOOST) -> str:
    """Explain one row from ``web.recommend.recommend``.

    The expected change is the rating-gain scenario: the change if the player performs
    ``boost`` points above their rating (see scenario.py), not a forecast of their result.
    """
    seed, size = row["seed"], row["field_size"]
    parts = [f"Seed {seed} of {size}"]
    if row["average_opponent"] is None:
        parts.append("no FIDE-rated opponents expected, so no rating is at stake")
    else:
        parts.append(f"expected rated opponents average {row['average_opponent']}")
        change = row["expected_change"]
        parts.append(
            f"playing {boost} points above your rating would bring {change:+.1f} "
            f"over {row['rounds']} rounds at K {row['k']}")
    sentence = "; ".join(parts) + "."
    if row.get("national_limit"):
        sentence += " The section name states a national-rating limit; check that you may enter."
    return sentence
