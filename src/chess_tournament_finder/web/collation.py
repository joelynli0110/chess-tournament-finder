"""Alphabetical order for country names in each language, without extra libraries."""

import unicodedata

# Chinese names sort by their pinyin, which Unicode code points do not follow.
ZH_PINYIN = {
    "ALB": "a er ba ni ya", "AND": "an dao er", "ARM": "ya mei ni ya", "AUT": "ao di li",
    "AZE": "a sai bai jiang", "BEL": "bi li shi", "BIH": "bo hei", "BLR": "bai e luo si",
    "BUL": "bao jia li ya", "CRO": "ke luo di ya", "CYP": "sai pu lu si", "CZE": "jie ke",
    "DEN": "dan mai", "ENG": "ying ge lan", "ESP": "xi ban ya", "EST": "ai sha ni ya",
    "FAI": "fa luo qun dao", "FIN": "fen lan", "FRA": "fa guo", "GCI": "gen xi dao",
    "GEO": "ge lu ji ya", "GER": "de guo", "GRE": "xi la", "HUN": "xiong ya li",
    "IRL": "ai er lan", "ISL": "bing dao", "ISR": "yi se lie", "ITA": "yi da li",
    "JCI": "ze xi dao", "KOS": "ke suo wo", "LAT": "la tuo wei ya", "LIE": "lie zhi dun shi deng",
    "LTU": "li tao wan", "LUX": "lu sen bao", "MDA": "mo er duo wa", "MKD": "bei ma qi dun",
    "MLT": "ma er ta", "MNC": "mo na ge", "MNE": "hei shan", "NED": "he lan",
    "NOR": "nuo wei", "POL": "bo lan", "POR": "pu tao ya", "ROU": "luo ma ni ya",
    "RUS": "e luo si", "SCO": "su ge lan", "SLO": "si luo wen ni ya", "SMR": "sheng ma li nuo",
    "SRB": "sai er wei ya", "SUI": "rui shi", "SVK": "si luo fa ke", "SWE": "rui dian",
    "TUR": "tu er qi", "UKR": "wu ke lan", "WLS": "wei er shi",
}


def name_key(code: str, name: str, lang: str) -> str:
    """A sort key for a country name: pinyin in Chinese, otherwise the name without accents."""
    if lang == "zh":
        return ZH_PINYIN.get(code, name)
    letters = unicodedata.normalize("NFKD", name)
    return "".join(c for c in letters if not unicodedata.combining(c)).casefold()
