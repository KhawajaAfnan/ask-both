"""Development stand-in for Olostep: reads pages directly and uses a model on this machine.

Switched on with ASKBOTH_LOCAL_LLM=http://127.0.0.1:8080. It costs no credits, but it cannot read
pages that need a browser, so the real app runs on Olostep.
"""

import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from .olostep_client import OlostepError

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AskBoth/0.1)"}
BLOCKS = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "summary", "option", "details"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.hidden += 1
        elif tag in BLOCKS:
            self.out.append("\n- " if tag == "li" else "\n")
        elif tag in ("td", "th"):
            self.out.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.out.append(re.sub(r"\s+", " ", data))


def _schema(shape):
    """A JSON schema from an example object, so the model can only reply in that form."""
    if isinstance(shape, dict):
        return {
            "type": "object",
            "properties": {k: _schema(v) for k, v in shape.items()},
            "required": list(shape),
            "additionalProperties": False,
        }
    if isinstance(shape, list):
        return {"type": "array", "items": _schema(shape[0])}
    return {"type": "string", "maxLength": 450}  # stops a small model from rambling until it is cut off


class LocalClient:
    name = "local"
    batch = 1  # a small model grades better one question at a time, and it costs nothing

    def __init__(self, url: str):
        self._url = url.rstrip("/")
        self._http = httpx.Client(timeout=180)

    def _get(self, url: str) -> str:
        from .site import _check_public

        start = (urlsplit(url).hostname or "").removeprefix("www.")
        for _ in range(5):
            host = urlsplit(url).hostname or ""
            if host.removeprefix("www.") != start:
                break
            _check_public(host)
            response = self._http.get(url, headers=HEADERS, timeout=30)
            if response.is_redirect:
                url = urljoin(url, response.headers["location"])
                continue
            if response.is_success:
                return response.text
            break
        raise OlostepError(404, "unreadable", url)

    def scrape(self, url: str, **_) -> dict:
        parser = _Text()
        parser.feed(self._get(url))
        return {"result": {"markdown_content": "".join(parser.out)}}

    def map(self, url: str, **_) -> dict:
        found = []
        queue = [url.rstrip("/") + "/sitemap.xml"]
        for sitemap in queue:
            if len(queue) > 12:
                break
            try:
                links = [x.strip().replace("&amp;", "&") for x in re.findall(r"<loc>(.*?)</loc>", self._get(sitemap), re.S)]
            except (OlostepError, httpx.HTTPError):
                continue
            nested = [x for x in links if urlsplit(x).path.endswith(".xml")]
            queue += nested[: 12 - len(queue)]
            found += [x for x in links if x not in nested]
        page = self._get(url)
        found += [urljoin(url, x) for x in re.findall(r'href="([^"#]+)"', page)]
        return {"urls": found}

    def answer(self, task: str, json_format: dict) -> tuple[dict, list[str]]:
        response = self._http.post(
            f"{self._url}/v1/chat/completions",
            json={
                "messages": [{"role": "user", "content": task}],
                "temperature": 0,
                "max_tokens": 1500,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "json_schema": {"name": "reply", "schema": _schema(json_format)}},
            },
        )
        response.raise_for_status()
        return json.loads(response.json()["choices"][0]["message"]["content"]), []
