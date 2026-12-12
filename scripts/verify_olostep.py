"""Verify the Olostep key with one scrape of https://example.com."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.olostep_client import OlostepClient, OlostepError


def main() -> int:
    try:
        response = OlostepClient().scrape("https://example.com")
    except OlostepError as error:
        print(f"FAILED: {error}")
        return 1
    markdown = response["result"].get("markdown_content") or ""
    print("scrape id:", response["id"])
    print("credits used:", response.get("credits_consumed"))
    print(markdown[:200])
    return 0 if "documentation examples" in markdown else 1


if __name__ == "__main__":
    sys.exit(main())
