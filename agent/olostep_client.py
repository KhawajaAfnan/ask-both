"""Server-side Olostep client. The API key is read from the environment or .env."""

import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

BASE_URL = "https://api.olostep.com/v1"
RETRYABLE_STATUS = {429, 500, 504}

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class OlostepError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"Olostep {status} {code}: {message}")
        self.status = status
        self.code = code


class OlostepClient:
    name = ""
    batch = 20  # questions per answer, since each answer costs credits

    def __init__(self, api_key: str | None = None, max_attempts: int = 3):
        key = api_key or os.environ.get("OLOSTEP_API_KEY")
        if not key:
            raise OlostepError(0, "missing_key", "Set OLOSTEP_API_KEY in the environment or .env")
        self._max_attempts = max_attempts
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            timeout=130,
        )

    def credits(self) -> int:
        """Credits left on the account."""
        response = self._http.get("https://api.olostep.com/user/credits/info", timeout=20)
        if not response.is_success:
            raise self._error(response)
        return int(response.json()["credits"])

    def _post(self, path: str, body: dict, timeout: float = 130) -> dict:
        for attempt in range(1, self._max_attempts + 1):
            response = self._http.post(f"{BASE_URL}/{path}", json=body, timeout=timeout)
            if response.is_success:
                return response.json()
            if response.status_code not in RETRYABLE_STATUS or attempt == self._max_attempts:
                raise self._error(response)
            time.sleep(2**attempt)
        raise AssertionError("unreachable")

    @staticmethod
    def _error(response: httpx.Response) -> OlostepError:
        try:
            body = response.json()
        except ValueError:
            body = {}
        # Errors arrive either nested under `error` or flat as {"object": "error", "code", "title"}.
        error = body.get("error") or body
        if not isinstance(error, dict):
            error = {"message": str(error)}
        return OlostepError(
            response.status_code,
            error.get("code") or "http_error",
            error.get("message") or error.get("title") or response.text[:300],
        )

    def scrape(self, url: str, formats: tuple[str, ...] = ("markdown",), **options) -> dict:
        """Synchronous scrape. Returns the full response; page content is under `result`."""
        return self._post("scrapes", {"url_to_scrape": url, "formats": list(formats), **options}, timeout=45)

    def map(self, url: str, **options) -> dict:
        """Synchronous site map. Returns `urls`, `urls_count` and an optional `cursor`."""
        return self._post("maps", {"url": url, **options}, timeout=60)

    def answer(self, task: str, json_format: dict) -> tuple[dict, list[str]]:
        """Synchronous answer. Returns the parsed object and the URLs Olostep says it used."""
        result = self._post("answers", {"task": task, "json_format": json_format})["result"]
        content = result["json_content"]
        sources = [s if isinstance(s, str) else s.get("url", "") for s in result.get("sources") or []]
        return (json.loads(content) if isinstance(content, str) else content), sources
