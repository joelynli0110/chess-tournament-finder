"""The player profile a user types in instead of a FIDE ID, so nobody can look up another
player. Shared by the web form and the agent tools. Pure: plain data in, plain data out."""

from .continents import EUROPE

RATING_RANGE = (1000, 2900)
K_CHOICES = (40, 20, 10)  # FIDE Handbook B.02, article 8.3.3
TITLE_CHOICES = ("GM", "IM", "FM", "CM", "WGM", "WIM", "WFM", "WCM")
OTHER_FEDERATION = "OTH"  # outside Europe: every European opponent counts as foreign
FEDERATION_CHOICES = (*sorted(EUROPE), OTHER_FEDERATION)


class ProfileError(ValueError):
    """A profile value is out of range; the message says what is allowed."""


def validate_profile(rating: int, k_factor: int, title: str = "", federation: str = "GER") -> dict:
    """Return the profile as the ranking code expects it, or raise ProfileError."""
    low, high = RATING_RANGE
    if not low <= rating <= high:
        raise ProfileError(
            f"Rating {rating} is outside {low}-{high}. Give the player's current FIDE standard "
            "rating as a whole number.")
    if k_factor not in K_CHOICES:
        raise ProfileError(
            f"K-factor {k_factor} is not a FIDE K-factor. Use 40, 20 or 10 (FIDE Handbook B.02, "
            "article 8.3.3); the player's FIDE profile shows theirs.")
    title = (title or "").strip().upper()
    if title and title not in TITLE_CHOICES:
        raise ProfileError(
            f"Title {title!r} is not supported. Use one of {', '.join(TITLE_CHOICES)}, "
            "or leave it empty.")
    federation = (federation or "").strip().upper()
    if federation not in FEDERATION_CHOICES:
        raise ProfileError(
            f"Federation {federation!r} is not supported. Use a three-letter FIDE code of a "
            f"European Chess Union member (for example GER, AUT, FRA) or {OTHER_FEDERATION} "
            "for any federation outside Europe.")
    return {"rating": rating, "k_factor": k_factor, "federation": federation,
            "titles": {title} - {""}}
