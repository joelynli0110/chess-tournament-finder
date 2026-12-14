"""FastAPI app with server-side rendered pages.

    uv run uvicorn chess_tournament_finder.web.app:app --no-access-log

The FIDE ID is sent by POST so it stays out of URLs, browser history and access logs.
"""

import json
from collections import Counter
import os
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, Request
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ..continents import EUROPE, federation_code
from ..profile import (
    FEDERATION_CHOICES,
    K_CHOICES,
    OTHER_FEDERATION,
    RATING_RANGE,
    TITLE_CHOICES,
)
from ..scenario import DEFAULT_BOOST, SIMULATIONS
from .collation import name_key
from .i18n import LANGUAGES, date_range, pick_language, points, signed, strings, translate
from .recommend import (
    MONTH_CHOICES,
    NORM_CHOICES,
    PAGE_SIZE,
    SORT_CHOICES,
    add_months,
    continents_in,
    recommend,
)

HERE = Path(__file__).parent
DATA_DIR = Path(os.environ.get("CTF_DATA_DIR", "data"))
# Public address, e.g. https://example.com; set in production for canonical links and the sitemap.
SITE_URL = os.environ.get("CTF_SITE_URL", "").rstrip("/")
INDEXED_PAGES = ("/", "/imprint", "/privacy")  # /imprint only once its details are complete

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
# Appended to the stylesheet URL so browsers fetch the new file after a deploy.
templates.env.globals["points"] = points
templates.env.globals["languages"] = LANGUAGES
templates.env.globals["language_name"] = lambda code: strings(code)["lang.name"]
templates.env.globals["simulations"] = SIMULATIONS
templates.env.globals["boost"] = DEFAULT_BOOST
templates.env.globals["signed"] = signed
templates.env.globals["css_version"] = int((HERE / "static" / "site.css").stat().st_mtime)

_site_cache: dict = {"mtime": None, "data": None}


def site_data() -> dict | None:
    """``site.json``, reloaded when the daily job replaces it."""
    path = DATA_DIR / "site.json"
    if not path.exists():
        return None
    mtime = path.stat().st_mtime
    if _site_cache["mtime"] != mtime:
        _site_cache.update(mtime=mtime, data=json.loads(path.read_text(encoding="utf-8")))
    return _site_cache["data"]


def base_url(request: Request) -> str:
    return SITE_URL or str(request.base_url).rstrip("/")


def language_of(request: Request, chosen: str | None = None) -> str:
    return pick_language(chosen or request.query_params.get("lang"),
                         request.headers.get("accept-language", ""))


def country_name(code: str, fallback: str, lang: str) -> str:
    return strings(lang).get(f"country.{code}", fallback)


def federations_by_name(lang: str) -> list[str]:
    """European federations in the alphabetical order of their names, then "outside Europe"."""
    europe = sorted(EUROPE, key=lambda code: name_key(code, country_name(code, code, lang), lang))
    return [*europe, OTHER_FEDERATION]


def render(request: Request, template: str, status: int = 200, lang: str | None = None,
           **context) -> HTMLResponse:
    site = site_data()
    lang = lang or language_of(request)
    context |= {
        # Every string and date in the page follows the visitor's language.
        "lang": lang,
        "t": lambda key, **values: translate(key, lang, **values),
        "date_range": lambda start, end: date_range(start, end, date.today().year, lang),
        "country": lambda code, fallback: country_name(code, fallback, lang),
        "base_url": base_url(request),
        "canonical": base_url(request) + request.url.path,
        # Results are personal and only reachable by POST; keep them and errors out of indexes.
        "noindex": request.method != "GET" or status != 200,
        "months_choices": MONTH_CHOICES,
        "k_choices": K_CHOICES,
        "title_choices": TITLE_CHOICES,
        "federation_choices": federations_by_name(lang),
        "rating_range": RATING_RANGE,
        "norm_choices": NORM_CHOICES,
        "sort_choices": SORT_CHOICES,
        "updated": site["generated"] if site else None,
        "show_imprint": operator_details() is not None,
    }
    return templates.TemplateResponse(request, template, context, status_code=status)


NAMED_COUNTRIES = 3  # the home page names up to this many countries in full


def countries_in(site: dict | None, lang: str = "en") -> str:
    """'Germany', 'Germany and Austria', 'Germany, Austria and France': most tournaments first."""
    names = Counter(
        country_name(federation_code(t["federation"]), t["federation"].split("(")[0].strip(), lang)
        for t in (site or {}).get("tournaments", []) if t.get("federation"))
    ordered = [name for name, _ in names.most_common()]
    if len(ordered) < 2:
        return "".join(ordered)
    if len(ordered) > NAMED_COUNTRIES:
        # A long list stops being read: name the countries with the most tournaments.
        named = translate("list.sep", lang).join(ordered[:2])
        return translate("list.others", lang, names=named, count=len(ordered) - 2,
                         total=len(ordered))
    return translate("list.sep", lang).join(ordered[:-1]) + translate("list.and", lang) + ordered[-1]


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    site = site_data()
    lang = language_of(request)
    return render(request, "index.html", lang=lang, countries=countries_in(site, lang), months=3, norm="", sort="outlook",
                  **profile_form("", 20, "", ""),
                  continent="", continent_choices=continents_in(site["tournaments"]) if site else [])


# What a visitor tells us instead of a FIDE ID, so nobody can look up another player.
# RATING_RANGE, K_CHOICES, TITLE_CHOICES and FEDERATION_CHOICES live in ..profile.


def profile_form(rating: str, k: int, title: str, federation: str) -> dict:
    """The visitor's profile, with anything unknown replaced by a safe default."""
    return {
        "rating": rating.strip(),
        "k": k if k in K_CHOICES else 20,
        "title": title if title in TITLE_CHOICES else "",
        "federation": federation if federation in FEDERATION_CHOICES else "GER",
    }


@app.post("/", response_class=HTMLResponse)
def results(
    request: Request,
    rating: Annotated[str, Form()] = "",
    k: Annotated[int, Form()] = 20,
    title: Annotated[str, Form()] = "",
    federation: Annotated[str, Form()] = "GER",
    months: Annotated[int, Form()] = 3,
    norm: Annotated[str, Form()] = "",
    page: Annotated[int, Form()] = 1,
    sort: Annotated[str, Form()] = "outlook",
    continent: Annotated[str, Form()] = "",
    lang: Annotated[str, Form()] = "",
):
    lang = language_of(request, lang)
    months = months if months in MONTH_CHOICES else 3
    norm = norm if norm in NORM_CHOICES else ""
    sort = sort if sort in SORT_CHOICES else "outlook"
    site = site_data()
    choices = continents_in(site["tournaments"]) if site else []
    continent = continent if continent in choices else ""
    form = {**profile_form(rating, k, title, federation), "months": months, "norm": norm,
            "sort": sort, "continent": continent, "continent_choices": choices}
    low, high = RATING_RANGE
    if not form["rating"].isdigit() or not low <= int(form["rating"]) <= high:
        error = translate("error.invalid_rating", lang, low=low, high=high)
        return render(request, "index.html", 400, lang=lang, error=error, **form)
    if site is None:
        return render(request, "index.html", 503, lang=lang, error=translate("error.no_data", lang),
                      **form)

    today = date.today()
    profile = {
        "rating": int(form["rating"]),
        "k_factor": form["k"],
        "federation": form["federation"],
        "titles": {form["title"]} - {""},
    }
    rows, hidden = recommend(site["tournaments"], profile, today, months, norm or None,
                             sort, continent or None)
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    page = min(max(page, 1), pages)
    first = (page - 1) * PAGE_SIZE
    return render(
        request,
        "results.html",
        lang=lang,
        player=profile,
        rows=rows[first:first + PAGE_SIZE],
        total=len(rows),
        first=first,
        page=page,
        pages=pages,
        hidden=hidden,
        until=add_months(today, months).isoformat(),
        **form,
    )


IMPRINT_FIELDS = ("name", "street", "postcode_city", "country", "email")
# Optional: an email address is the required fast contact; a phone number is not (CJEU C-298/07).
IMPRINT_OPTIONAL = ("phone",)


def operator_details() -> dict | None:
    """The operator's contact details for the imprint (§ 5 DDG), from ``imprint.json``.

    Kept out of the repository; the page shows a placeholder until the file is complete."""
    path = DATA_DIR / "imprint.json"
    if not path.exists():
        return None
    details = json.loads(path.read_text(encoding="utf-8"))
    if not all(str(details.get(field, "")).strip() for field in IMPRINT_FIELDS):
        return None
    return {field: str(details.get(field, "")).strip() for field in IMPRINT_FIELDS + IMPRINT_OPTIONAL}


@app.get("/imprint", response_class=HTMLResponse)
def imprint(request: Request):
    # Hidden until data/imprint.json is complete, so no placeholder page is ever public.
    operator = operator_details()
    if operator is None:
        raise StarletteHTTPException(404)
    return render(request, "imprint.html", operator=operator)


@app.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request):
    lang = language_of(request)
    return render(request, "page.html", lang=lang, title=translate("page.privacy", lang),
                  body=translate("privacy.summary", lang))


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots(request: Request):
    return "\n".join(["User-agent: *", "Allow: /", "",
                      f"Sitemap: {base_url(request)}/sitemap.xml", ""])


@app.get("/sitemap.xml")
def sitemap(request: Request):
    site = site_data()
    updated = site["generated"] if site else None
    entries = []
    for path in INDEXED_PAGES:
        if path == "/imprint" and operator_details() is None:
            continue
        lastmod = f"<lastmod>{updated}</lastmod>" if path == "/" and updated else ""
        entries.append(f"  <url><loc>{base_url(request)}{path}</loc>{lastmod}</url>")
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
             *entries, "</urlset>", ""]
    body = "\n".join(lines)
    return Response(body, media_type="application/xml")


@app.exception_handler(StarletteHTTPException)
def not_found(request: Request, error: StarletteHTTPException):
    if error.status_code != 404:
        return PlainTextResponse(str(error.detail), status_code=error.status_code)
    lang = language_of(request)
    return render(request, "page.html", 404, lang=lang, title=translate("page.not_found", lang),
                  body=translate("page.not_found_text", lang), placeholder=False)
