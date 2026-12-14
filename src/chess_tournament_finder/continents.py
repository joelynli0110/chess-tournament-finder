"""FIDE continents for the federations we cover. Pure lookup, no I/O.

FIDE groups its member federations into four continents (Europe, Americas, Asia, Africa),
each with a continental association. Only the European Chess Union's members are listed
here because the data covers Germany and neighbouring countries; a federation that is not
listed has no continent and only shows under "all continents".
"""

import re

CONTINENTS = ("europe", "americas", "asia", "africa")

# Members of the European Chess Union (FIDE Continent 1), by FIDE federation code.
EUROPE = frozenset({
    "ALB", "AND", "ARM", "AUT", "AZE", "BEL", "BIH", "BLR", "BUL", "CRO", "CYP", "CZE",
    "DEN", "ENG", "ESP", "EST", "FAI", "FIN", "FRA", "GCI", "GEO", "GER", "GRE", "HUN",
    "IRL", "ISL", "ISR", "ITA", "JCI", "KOS", "LAT", "LIE", "LTU", "LUX", "MDA", "MKD",
    "MLT", "MNC", "MNE", "NED", "NOR", "POL", "POR", "ROU", "RUS", "SCO", "SLO", "SMR",
    "SRB", "SUI", "SVK", "SWE", "TUR", "UKR", "WLS",
})  # fmt: skip

_CODE = re.compile(r"\(\s*([A-Z]{3})\s*\)\s*$")


def federation_code(federation: str) -> str:
    """'Switzerland ( SUI )' or 'SUI' -> 'SUI'."""
    match = _CODE.search(federation)
    return match.group(1) if match else federation.strip().upper()


def continent(federation: str) -> str | None:
    return "europe" if federation_code(federation) in EUROPE else None


# FIDE federation code -> flag file in web/static/flags (flag-icons, MIT; ISO 3166 names).
FLAGS = {
    "ALB": "al", "AND": "ad", "ARM": "am", "AUT": "at", "AZE": "az", "BEL": "be", "BIH": "ba",
    "BLR": "by", "BUL": "bg", "CRO": "hr", "CYP": "cy", "CZE": "cz", "DEN": "dk", "ENG": "gb-eng",
    "ESP": "es", "EST": "ee", "FAI": "fo", "FIN": "fi", "FRA": "fr", "GCI": "gg", "GEO": "ge",
    "GER": "de", "GRE": "gr", "HUN": "hu", "IRL": "ie", "ISL": "is", "ISR": "il", "ITA": "it",
    "JCI": "je", "KOS": "xk", "LAT": "lv", "LIE": "li", "LTU": "lt", "LUX": "lu", "MDA": "md",
    "MKD": "mk", "MLT": "mt", "MNC": "mc", "MNE": "me", "NED": "nl", "NOR": "no", "POL": "pl",
    "POR": "pt", "ROU": "ro", "RUS": "ru", "SCO": "gb-sct", "SLO": "si", "SMR": "sm", "SRB": "rs",
    "SUI": "ch", "SVK": "sk", "SWE": "se", "TUR": "tr", "UKR": "ua", "WLS": "gb-wls",
}  # fmt: skip


def flag(federation: str) -> str | None:
    return FLAGS.get(federation_code(federation))
