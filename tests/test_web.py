import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from chess_tournament_finder.web import app as web
from chess_tournament_finder.web.i18n import strings
from chess_tournament_finder.web.recommend import PAGE_SIZE, add_months, interpolate, recommend

TODAY = date.today()


def test_add_months_clamps_the_day():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2026, 12, 5), 3) == date(2027, 3, 5)


def test_interpolation_and_clamping():
    table = [[1400, 1.0, 1500], [1420, 2.0, 1600]]
    assert interpolate(table, 1410) == (1.5, 1550)
    assert interpolate(table, 1000) == (1.0, 1500)
    assert interpolate(table, 2900) == (2.0, 1600)


def tournament(tnr, start, gain_per_k, field_size=10):
    field = [
        {"fide_id": 100 + i, "rating": 2000 - 20 * i, "listed_rating": None,
         "titles": [], "federation": "GER"}
        for i in range(field_size)
    ]
    return {
        "tnr": tnr, "name": f"Open {tnr}", "start": start.isoformat(),
        "end": start.isoformat(), "rounds": 7, "location": "X", "federation": "GER",
        "source": "https://example.test", "field": field,
        "gain": [[1400, gain_per_k, 1900], [2800, gain_per_k, 1900]],
    }


def test_recommend_filters_by_period_and_sorts_by_gain():
    player = {"fide_id": 105, "rating": 1915, "k_factor": 20, "federation": "GER",
              "sex": "M", "titles": set()}
    site = [
        tournament(1, TODAY + timedelta(10), 0.5),
        tournament(2, TODAY + timedelta(20), 0.9),
        tournament(3, TODAY - timedelta(1), 2.0),  # already started
        tournament(4, add_months(TODAY, 1) + timedelta(1), 2.0),  # too late for 1 month
    ]
    rows, hidden = recommend(site, player, TODAY, 1)
    assert hidden == []
    assert [row["tnr"] for row in rows] == [2, 1]
    assert rows[0]["expected_change"] == 18.0  # 20 x 0.9
    # 2000, 1980, 1960, 1940 and 1920 are above 1915. The visitor is anonymous, so the whole
    # entry list counts as the field, plus the visitor.
    assert rows[0]["seed"] == 6 and rows[0]["field_size"] == 11


@pytest.fixture
def client(tmp_path, monkeypatch):
    site = {"generated": TODAY.isoformat(), "tournaments": [tournament(1, TODAY + timedelta(5), 0.6)]}
    (tmp_path / "site.json").write_text(json.dumps(site), encoding="utf-8")
    monkeypatch.setattr(web, "DATA_DIR", tmp_path)
    web._site_cache.update(mtime=None, data=None)
    return TestClient(web.app)


def test_home_page(client):
    page = client.get("/")
    assert page.status_code == 200
    assert strings()["form.submit"] in page.text
    assert "chess-results.com" in page.text


ANNA = {"rating": "1900", "k": "20", "federation": "AUT"}
CLEO = {"rating": "2400", "k": "10", "title": "IM", "federation": "NED"}


def test_results_page(client):
    page = client.post("/", data={**ANNA, "months": "3"})
    assert page.status_code == 200
    assert strings()["results.title"] in page.text
    # The expected change shows as whole points in the outlook column; the K-factor does not.
    assert ">+12<" in page.text and "K 20" not in page.text
    # Rating and title only; the federation is not shown.
    assert "<p class=\"meta\">Rating: 1900</p>" in page.text


def test_player_line_shows_titles(client):
    page = client.post("/", data=CLEO).text
    assert "Rating: 2400; Title: IM" in page
    # The profile travels with sorting and paging, never in a URL.
    assert 'name="rating" value="2400"' in page and 'name="title" value="IM"' in page
    assert 'name="k" value="10"' in page and 'name="federation" value="NED"' in page


def test_no_fide_id_is_asked_or_looked_up(client):
    home = client.get("/").text
    assert 'name="fide_id"' not in home and 'name="rating"' in home and 'name="k"' in home


@pytest.mark.parametrize(
    ("rating", "status"), [("abc", 400), ("", 400), ("999", 400), ("3000", 400), ("1500", 200)]
)
def test_rating_is_checked(client, rating, status):
    assert client.post("/", data={"rating": rating}).status_code == status


def test_unknown_profile_values_fall_back_to_defaults(client):
    page = client.post("/", data={"rating": "1800", "k": "33", "title": "XX", "federation": "MARS"}).text
    assert 'name="k" value="20"' in page and 'name="title" value=""' in page
    assert 'name="federation" value="GER"' in page


def test_legal_pages(client):
    assert client.get("/privacy").status_code == 200


def test_every_template_key_exists():
    import re
    from pathlib import Path

    folder = Path(web.__file__).parent / "templates"
    used = set()
    for template in folder.glob("*.html"):
        used |= set(re.findall(r't\(\s*"([^"]+)"', template.read_text(encoding="utf-8")))
        used |= set(re.findall(r"t\(\s*'([^']+)'", template.read_text(encoding="utf-8")))
    assert used <= strings().keys()


def test_imprint_is_hidden_until_details_are_complete(client, tmp_path):
    assert client.get("/imprint").status_code == 404
    assert 'href="/imprint' not in client.get("/").text
    assert "/imprint" not in client.get("/sitemap.xml").text
    details = {"name": "Anna Example", "street": "Musterstr. 1", "postcode_city": "12345 Musterstadt",
               "country": "Germany", "email": "", "phone": ""}
    (tmp_path / "imprint.json").write_text(json.dumps(details), encoding="utf-8")
    assert client.get("/imprint").status_code == 404  # email missing
    details["email"] = "info@example.test"
    (tmp_path / "imprint.json").write_text(json.dumps(details), encoding="utf-8")
    page = client.get("/imprint").text
    assert "Anna Example" in page and "§ 5 DDG" in page
    assert 'href="/imprint' in client.get("/").text
    assert "/imprint" in client.get("/sitemap.xml").text
    assert strings()["page.placeholder"] not in page
    assert strings()["imprint.phone"] not in page  # phone is optional
    details["phone"] = "+49 000 000"
    (tmp_path / "imprint.json").write_text(json.dumps(details), encoding="utf-8")
    assert "+49 000 000" in client.get("/imprint").text


def test_sections_outside_a_stated_limit_are_hidden():
    player = {"fide_id": 1, "rating": 2050, "k_factor": 20, "federation": "GER",
              "sex": "M", "titles": set()}
    day = TODAY + timedelta(5)
    open_ = tournament(1, day, 0.5)
    capped = {**tournament(3, day, 0.9), "name": "Open C (Elo bis 1800)"}
    rows, hidden = recommend([open_, capped], player, TODAY, 1)
    assert [row["tnr"] for row in hidden] == [3] and hidden[0]["maximum"] == 1800
    assert [row["tnr"] for row in rows] == [1]


def test_rows_carry_the_country():
    player = {"fide_id": 1, "rating": 1900, "k_factor": 20, "federation": "GER",
              "sex": "M", "titles": set()}
    swiss = {**tournament(1, TODAY + timedelta(5), 0.5), "federation": "Switzerland ( SUI )"}
    row = recommend([swiss], player, TODAY, 1)[0][0]
    assert (row["country"], row["country_name"]) == ("SUI", "Switzerland")
    assert row["flag"] == "ch"
    from pathlib import Path
    from chess_tournament_finder.continents import EUROPE, FLAGS
    folder = Path(web.__file__).parent / "static" / "flags"
    assert set(FLAGS) == EUROPE and all((folder / f"{name}.svg").exists() for name in FLAGS.values())


def test_norm_goal_keeps_only_fields_that_allow_the_norm():
    titled = [{"fide_id": 500 + i, "rating": 2350, "listed_rating": None,
               "titles": ["IM"] if i < 3 else ["FM"], "federation": fed}
              for i, fed in enumerate(["AUT", "NED", "SUI", "AUT", "NED", "SUI", "FRA", "ITA", "ESP"])]
    norm_event = {**tournament(1, TODAY + timedelta(5), 0.5), "rounds": 9, "field": titled}
    # Same strong field but only 7 rounds: below the 9 games of B.01 1.4.1, so never a norm.
    short = {**norm_event, "tnr": 3, "rounds": 7}
    other = tournament(2, TODAY + timedelta(6), 0.9)
    player = {"fide_id": 1, "rating": 1700, "k_factor": 20, "federation": "GER",
              "sex": "M", "titles": set()}
    rows, _ = recommend([norm_event, short, other], player, TODAY, 1)
    assert [row["tnr"] for row in rows] == [2, 1, 3] and rows[0]["norm_score"] is None
    rows, _ = recommend([norm_event, short, other], player, TODAY, 1, "IM")
    assert [row["tnr"] for row in rows] == [1]
    # B.01 1.4.8: against nine 2350s an IM norm (2450) needs 67% (dp +125), so 6 of 9.
    assert rows[0]["norm_score"] == 6.0


def test_sort_by_date_and_continent_filter():
    from chess_tournament_finder.continents import continent, federation_code
    from chess_tournament_finder.web.recommend import continents_in

    assert federation_code("Switzerland ( SUI )") == "SUI" and continent("Austria ( AUT )") == "europe"
    assert continent("United States of America ( USA )") is None
    player = {"fide_id": 1, "rating": 1915, "k_factor": 20, "federation": "GER",
              "sex": "M", "titles": set()}
    late_best = tournament(1, TODAY + timedelta(20), 0.9)
    early = tournament(2, TODAY + timedelta(10), 0.5)
    abroad = {**tournament(3, TODAY + timedelta(5), 0.7), "federation": "Canada ( CAN )"}
    site = [late_best, early, abroad]
    assert continents_in(site) == ["europe"]
    assert [r["tnr"] for r in recommend(site, player, TODAY, 1)[0]] == [1, 3, 2]
    assert [r["tnr"] for r in recommend(site, player, TODAY, 1, sort="date")[0]] == [3, 2, 1]
    assert [r["tnr"] for r in recommend(site, player, TODAY, 1, continent="europe")[0]] == [1, 2]


def test_points_and_signed_change():
    from chess_tournament_finder.web.i18n import points, signed
    assert [points(s) for s in (0.5, 6.5, 7.0, 0.0)] == ["½", "6½", "7", "0"]
    assert [signed(c) for c in (12.4, -3.0, 0.2)] == ["+12", "−3", "±0"]


def test_results_are_paginated_by_post(client, tmp_path):
    many = [tournament(i, TODAY + timedelta(5), 0.1 * i) for i in range(1, PAGE_SIZE + 6)]
    (tmp_path / "site.json").write_text(json.dumps({"generated": TODAY.isoformat(), "tournaments": many}),
                                        encoding="utf-8")
    first = client.post("/", data=ANNA).text
    assert f"1–{PAGE_SIZE} of {PAGE_SIZE + 5}" in first and "Entry lists updated" in first
    assert "Entry lists updated" not in client.get("/").text and 'name="page" value="2"' in first
    second = client.post("/", data={**ANNA, "page": "2"}).text
    assert f"{PAGE_SIZE + 1}–{PAGE_SIZE + 5} of {PAGE_SIZE + 5}" in second
    # Sort and continent survive paging; unknown values fall back to the defaults.
    dated = client.post("/", data={**ANNA, "sort": "date", "continent": "europe"}).text
    assert 'name="sort" value="date"' in dated and 'name="continent" value="europe"' in dated
    # Sorting is a button pair above the results, not a select in the form.
    assert '<select name="sort">' not in dated
    assert 'name="sort" value="date" aria-pressed="true"' in dated
    odd = client.post("/", data={**ANNA, "sort": "x", "continent": "mars"}).text
    assert 'name="sort" value="outlook"' in odd and 'name="continent" value=""' in odd


def test_robots_and_sitemap(client, monkeypatch):
    monkeypatch.setattr(web, "SITE_URL", "https://example.test")
    robots = client.get("/robots.txt").text
    assert "Sitemap: https://example.test/sitemap.xml" in robots
    sitemap = client.get("/sitemap.xml")
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert "<loc>https://example.test/</loc>" in sitemap.text
    assert f"<lastmod>{TODAY.isoformat()}</lastmod>" in sitemap.text


def test_meta_tags_and_indexing(client, monkeypatch):
    monkeypatch.setattr(web, "SITE_URL", "https://example.test")
    home = client.get("/").text
    assert '<link rel="canonical" href="https://example.test/">' in home
    assert 'name="robots"' not in home and "application/ld+json" in home
    assert strings()["meta.description"] in home
    results = client.post("/", data=ANNA).text
    assert '<meta name="robots" content="noindex">' in results


def test_unknown_pages_get_an_html_404(client):
    page = client.get("/no-such-page")
    assert page.status_code == 404
    assert strings()["page.not_found"] in page.text and "noindex" in page.text


def test_date_range_is_compact():
    from chess_tournament_finder.web.i18n import date_range
    assert date_range("2026-12-19", "2026-12-24", 2026) == "19–24 Dec"
    assert date_range("2026-12-30", "2027-01-03", 2026) == "30 Dec 2026 – 3 Jan 2027"
    assert date_range("2027-02-14", "2027-02-20", 2026) == "14–20 Feb 2027"
    assert date_range("2026-11-28", "2026-12-02", 2026) == "28 Nov – 2 Dec"
    assert date_range("2026-12-05", "2026-12-05", 2026) == "5 Dec"


def test_home_page_names_the_collected_countries():
    from chess_tournament_finder.web.app import countries_in

    def site(*feds):
        return {"tournaments": [{"federation": f} for f in feds]}

    assert countries_in(None) == ""
    assert countries_in(site("Germany ( GER )")) == "Germany"
    assert countries_in(site("Austria ( AUT )", "Germany ( GER )", "Germany ( GER )",
                             "France ( FRA )")) == "Germany, Austria and France"
    many = site("Germany ( GER )", "Germany ( GER )", "Poland ( POL )", "Poland ( POL )",
                "France ( FRA )", "Austria ( AUT )", "Italy ( ITA )")
    assert countries_in(many) == "Germany, Poland and 3 other countries"
    assert countries_in(many, "zh") == "德国、波兰等 5 个国家"


def test_chinese_version(client):
    from chess_tournament_finder.web.i18n import pick_language

    zh = strings("zh")
    assert zh.keys() == strings().keys()  # every English string has a Chinese one
    assert pick_language("zh") == "zh" and pick_language("xx", "zh-CN,zh;q=0.9") == "zh"
    assert pick_language(None, "es-ES,en;q=0.8") == "en" and pick_language(None) == "en"

    home = client.get("/?lang=zh").text
    assert '<html lang="zh-Hans">' in home and zh["form.submit"] in home
    assert 'name="lang" value="zh"' in home and 'href="/?lang=en"' in home and 'href="/?lang=de"' in home
    assert zh["form.submit"] in client.get("/", headers={"Accept-Language": "zh-CN"}).text

    page = client.post("/", data={**CLEO, "lang": "zh"}).text
    assert "等级分：2400；称号：IM" in page and zh["form.sort_outlook"] in page
    assert page.count('name="lang" value="zh"') >= 2  # search and sort forms keep the language
    error = client.post("/", data={"rating": "abc", "lang": "zh"}).text
    assert zh["error.invalid_rating"].format(low=1000, high=2900) in error


def test_german_version(client):
    de = strings("de")
    assert de.keys() == strings().keys()
    home = client.get("/", headers={"Accept-Language": "de-DE,de;q=0.9"}).text
    assert '<html lang="de">' in home and de["form.submit"] in home
    page = client.post("/", data={**CLEO, "lang": "de"}).text
    assert "Elo: 2400; Titel: IM" in page and de["form.sort_outlook"] in page


def test_french_version_and_language_menu(client):
    fr = strings("fr")
    assert fr.keys() == strings().keys()
    home = client.get("/?lang=fr").text
    assert '<html lang="fr">' in home and fr["form.submit"] in home
    assert '<details class="langs">' in home
    for code in ("en", "de", "zh"):
        assert f'href="/?lang={code}"' in home
    page = client.post("/", data={**CLEO, "lang": "fr"}).text
    assert fr["form.sort_outlook"] in page and "IM" in page


def test_federations_follow_the_alphabet_of_each_language():
    from chess_tournament_finder.continents import EUROPE
    from chess_tournament_finder.web.app import country_name, federations_by_name
    from chess_tournament_finder.web.collation import ZH_PINYIN

    assert ZH_PINYIN.keys() == set(EUROPE)  # every federation has a Chinese sort key
    for lang in ("en", "de", "fr", "zh"):
        codes = federations_by_name(lang)
        assert codes[-1] == "OTH" and sorted(codes[:-1]) == sorted(EUROPE)
    english = [country_name(c, c, "en") for c in federations_by_name("en")[:-1]]
    assert english == sorted(english)
    zh = federations_by_name("zh")
    assert zh.index("ALB") < zh.index("GER") < zh.index("ENG")  # A, D, Y in pinyin
    fr = federations_by_name("fr")
    assert fr.index("SCO") < fr.index("ESP")  # Écosse sorts as Ecosse, before Espagne


def test_k_factor_rules_sit_in_a_tooltip(client):
    html = client.get("/").text
    assert 'role="tooltip"' in html and 'aria-describedby="k-help"' in html


def test_first_run_page_shows_the_setup_commands(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "DATA_DIR", tmp_path)  # no site.json yet
    web._site_cache.update(mtime=None, data=None)
    html = TestClient(web.app).get("/").text
    assert strings()["intro.step_collect"] in html
    assert "chess_tournament_finder.collect --federations GER" in html
    assert html.index("fide_update") < html.index(".collect") < html.index("precompute")
