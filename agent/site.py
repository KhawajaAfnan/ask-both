"""Reads a business website through Olostep and turns it into searchable passages."""

import html
import ipaddress
import json
import math
import os
import re
import socket
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .olostep_client import OlostepClient, OlostepError

# Vercel only allows writing to the temporary folder.
CACHE = Path(tempfile.gettempdir()) / "askboth" if os.environ.get("VERCEL") else Path(__file__).resolve().parent.parent / ".cache"
MAX_PAGES = 12
READ_SECONDS = 75
USEFUL = re.compile(
    r"faq|help|deliver|shipping|return|refund|exchange|warrant|contact|about|store|showroom|branch|location|"
    r"install|payment|polic|custom|terms|pric|fee|service|booking|appointment|admission|membership|menu",
    re.I,
)
SKIP = re.compile(r"/blogs?/|/news/|/careers?|/cart|/account|/login|privacy|\.(?:jpg|png|pdf|xml|webp)$", re.I)

OFFER = re.compile(
    r"\d+\s?%\s?off|flat \d+\s?%|up ?to \d+\s?%|\bfree (?:\w+ ){0,3}(?:delivery|shipping|installation|assembly|trial|consultation|collection|returns?)\b|"
    r"buy \d+ get|\bsave (?:rs|pkr|\$|£|€)",
    re.I,
)

# Customers and websites use different words for the same thing.
SAME = [
    "delivery shipping dispatch arrive ship",
    "assembly installation assemble install",
    "return refund exchange",
    "warranty guarantee",
    "price cost charges fee rate total",
    "showroom store location branch address visit person",
    "installment installments instalment financing",
    "payment pay cash card cod",
    "genuine original authentic quality",
    "report result results",
    "appointment booking book schedule",
    "home sample collection",
]


class SiteError(ValueError):
    """A problem the person using the app can act on."""


def normalise(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text or "").lower().strip()


def host_of(address: str) -> str:
    address = address.strip()
    host = (urlsplit(address if "://" in address else f"https://{address}").hostname or "").lower()
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", host):
        raise SiteError(f"“{address[:80]}” is not a website address. Try something like example.com.")
    return host


def _check_public(host: str) -> None:
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, 443)}
    except OSError:
        raise SiteError(f"We couldn’t find {host}. Check the spelling.") from None
    if not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        raise SiteError(f"{host} is not a public website.")


def _robots(host: str) -> RobotFileParser:
    url = f"https://{host}/robots.txt"
    parser = RobotFileParser()
    try:
        for _ in range(4):
            _check_public(urlsplit(url).hostname or "")
            response = httpx.get(url, timeout=20)
            if not response.is_redirect:
                break
            url = urljoin(url, response.headers["location"])
    except httpx.HTTPError:
        raise SiteError(f"{host} didn’t respond. Try again in a minute.") from None
    if response.status_code in (401, 403) or response.status_code >= 500 or response.is_redirect:
        raise SiteError(f"{host} doesn’t let automated readers in, so we left it alone.")
    parser.parse(response.text.splitlines() if response.status_code == 200 else [])
    return parser


def _clean(markdown: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]{1,400}>", " ", text)
    text = html.unescape(text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _choose(home: str, urls: list[str], robots: RobotFileParser) -> list[str]:
    root = host_of(home).removeprefix("www.")
    clean = dict.fromkeys(u.split("?")[0].split("#")[0].rstrip("/") for u in urls)
    own = [u for u in clean if (urlsplit(u).hostname or "").removeprefix("www.") == root and not SKIP.search(u)]
    if any("/collections/" in u for u in own):  # Shopify keeps its policies here but leaves them out of the sitemap
        own += [f"{home}/policies/refund-policy", f"{home}/policies/shipping-policy"]
    info = sorted((u for u in own if USEFUL.search(urlsplit(u).path) and "/product" not in u), key=len)
    products = [u for u in own if re.search(r"/products?/", u)][:2]
    picked = dict.fromkeys([home, *info[: MAX_PAGES - 1 - len(products)], *products])
    return [u for u in picked if robots.can_fetch("*", u)]


def _saved(reader: str, host: str) -> Path:
    return CACHE / f"site-{reader + '-' if reader else ''}{host}.json"


def read_site(client: OlostepClient, address: str):
    """Yields progress dicts; the last one is {"site": {...}}. Reads are cached on disk by host."""
    host = host_of(address)
    cached = _saved(client.name, host)
    for path in (_saved("", host), cached):
        if path.exists():
            site = json.loads(path.read_text("utf8"))
            for page in site["pages"]:
                yield {"page": urlsplit(page["url"]).path or "/", "host": host}
            yield {"site": site}
            return
    _check_public(host)
    robots = _robots(host)
    home = f"https://{host}"
    if not robots.can_fetch("*", home + "/"):
        raise SiteError(f"{host} asks automated readers to stay out, so we left it alone.")
    yield {"text": "Finding the useful pages", "host": host}
    try:
        found = client.map(home)
        urls = [u if isinstance(u, str) else u.get("url", "") for u in found.get("urls") or []]
    except OlostepError as error:
        if error.status in (401, 402, 403, 429):
            raise
        urls = []
    except httpx.HTTPError:
        urls = []  # a slow site map still leaves the homepage
    chosen = _choose(home, urls, robots)
    pages = {}
    pool = ThreadPoolExecutor(6)
    jobs = {pool.submit(client.scrape, url): url for url in chosen}
    try:
        for job in as_completed(jobs, timeout=READ_SECONDS):
            url = jobs[job]
            try:
                text = _clean(job.result()["result"].get("markdown_content") or "")
            except (OlostepError, httpx.HTTPError):
                continue
            if len(text) > 80 and text not in pages.values():
                pages[url] = text
                yield {"page": urlsplit(url).path or "/", "host": host}
    except TimeoutError:
        pass  # go on with the pages that did arrive
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if not pages:
        raise SiteError(f"We couldn’t read any pages on {host}.")
    if sum(map(len, pages.values())) < 300:  # e.g. a home page that is only a country picker
        raise SiteError(f"We could only read a few words on {host}, so there’s nothing to compare. Its home page may just be a country picker.")
    # Menus and footers repeat on every page and would crowd out the real answers.
    counts = Counter(line for text in pages.values() for line in set(text.splitlines()))
    limit = max(3, len(pages) * 0.6)
    site = {"host": host, "reader": client.name, "pages": []}
    for url in chosen:
        if url in pages:
            keep_all = url == home
            lines = [x for x in pages[url].splitlines() if keep_all or counts[x] < limit]
            site["pages"].append({"url": url, "text": "\n".join(lines)})
    CACHE.mkdir(exist_ok=True)
    cached.write_text(json.dumps(site, ensure_ascii=False), "utf8")
    yield {"site": site}


def read_more(client: OlostepClient, site: dict, urls: list[str], limit: int = 3) -> None:
    """Adds pages an answer relied on that we had not read yet, so its quotes can be checked."""
    root = site["host"].removeprefix("www.")
    known = {p["url"].rstrip("/") for p in site["pages"]}
    fresh = [
        u
        for u in dict.fromkeys(u.split("#")[0].split("?")[0].rstrip("/") for u in urls)
        if u not in known and (urlsplit(u).hostname or "").removeprefix("www.") == root
    ][:limit]
    if not fresh:
        return
    robots = _robots(site["host"])
    for url in fresh:
        if not robots.can_fetch("*", url):
            continue
        try:
            text = _clean(client.scrape(url)["result"].get("markdown_content") or "")
        except (OlostepError, httpx.HTTPError):
            continue
        if text:
            site["pages"].append({"url": url, "text": text})
    _saved(site.get("reader", ""), site["host"]).write_text(json.dumps(site, ensure_ascii=False), "utf8")


def passages(site: dict, query: str, limit: int) -> list[dict]:
    """The passages that best match `query`, scored with BM25."""
    chunks = []
    for page in site["pages"]:
        block = ""
        for line in page["text"].splitlines():
            if block and len(block) + len(line) > 900:
                chunks.append({"url": page["url"], "text": block})
                block = ""
            block += line[:1800] + "\n"
        if block:
            chunks.append({"url": page["url"], "text": block})
    stem = lambda text: [w[:6] for w in normalise(text).split() if len(w) > 2]
    bags = [Counter(stem(c["url"].split("/", 3)[-1] + " " + c["text"])) for c in chunks]
    average = sum(sum(b.values()) for b in bags) / max(1, len(bags))
    score = [0.0] * len(chunks)
    asked = set(stem(query))
    related = {w for group in SAME if asked & set(stem(group)) for w in stem(group)} - asked
    for term in asked | related:
        seen = sum(term in bag for bag in bags)
        weight = math.log(1 + (len(bags) - seen + 0.5) / (seen + 0.5)) * (1 if term in asked else 0.6)
        for i, bag in enumerate(bags):
            if bag[term]:
                score[i] += weight * bag[term] * 2.5 / (bag[term] + 1.5 * (0.25 + 0.75 * sum(bag.values()) / average))
    best = {}  # sites repeat whole paragraphs across pages, and a copy must not use up a slot
    for i in sorted(range(len(chunks)), key=lambda i: -score[i]):
        if score[i] > 0:
            best.setdefault(normalise(chunks[i]["text"]), i)
    return [chunks[i] for i in sorted(list(best.values())[:limit])]


def offers(site: dict, limit: int = 5) -> list[dict]:
    """Promotions written on the pages we read, homepage first. No model involved."""
    found = {}
    for page in site["pages"]:
        for line in page["text"].splitlines():
            text = re.sub(r"^[\W_]+", "", re.sub(r"\s+", " ", line.replace("**", ""))).strip()
            if 8 <= len(text) <= 110 and "|" not in text and "testimonial" not in text.lower() and OFFER.search(text) and not re.search(r"rs\.? ?[\d,]{4,}", text, re.I):
                found.setdefault(normalise(text), {"text": text, "url": page["url"]})
    kept = []
    for key, offer in found.items():
        if not any(key in normalise(o["text"]) or normalise(o["text"]) in key for o in kept):
            kept.append(offer)
    return kept[:limit]


def locate(site: dict, quote: str) -> str | None:
    """The page a quote really appears on, or None if it appears on none of them."""
    wanted = normalise(quote)
    if len(wanted) < 4:
        return None
    return next((p["url"] for p in site["pages"] if f" {wanted} " in f" {normalise(p['text'])} "), None)
