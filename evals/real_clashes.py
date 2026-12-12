"""Lists the contradictions the app finds on real websites, for a person to judge.

Run from the project folder with: python -m evals.real_clashes
Uses up to 400 Olostep credits. It prints the findings and saves nothing.
"""

import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import clashes, compare, site
from agent.olostep_client import OlostepClient

from .real_cases import REAL


def main() -> None:
    sys.stdout.reconfigure(encoding="utf8")
    client = OlostepClient()
    sites = [list(site.read_site(client, host))[-1]["site"] for host in REAL]
    with tempfile.TemporaryDirectory() as folder:
        compare.CACHE = Path(folder)  # never judge a saved answer
        with ThreadPoolExecutor(2) as pool:
            found = list(pool.map(lambda s: clashes.find_clashes(client, s), sites))
    for shop, items in zip(sites, found):
        print(f"\n{shop['host']}: {len(items)} found")
        for item in items:
            other = item["conflict"]
            print(f"- {item['quote']}\n  {item['url']}\n  against: {other['quote']}\n  {other['url']}")


if __name__ == "__main__":
    main()
