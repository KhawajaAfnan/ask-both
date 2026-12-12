"""Scores the app's answers on real websites against answers written down by hand.

Run from the project folder with: python -m evals.real
Uses roughly 200 to 400 Olostep credits, plus reading any site not already in .cache. Writes evals/real_results.md.
Sites change, so check the expected answers in real_cases.py before trusting a later run.
"""

import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import compare, site
from agent.olostep_client import OlostepClient

from .real_cases import REAL

ROUNDS = 2


def outcome(wanted: tuple, got: dict) -> str:
    if got["verdict"] == "unconfirmed":
        return "held back"
    if got["verdict"] == "missing":
        return "missed" if wanted else "right"
    said = f"{got['quote']} {got['answer']}".lower()
    return "right" if any(w.lower() in said for w in wanted) else "wrong"


def grade(client, host: str, pages: dict) -> list[dict]:
    questions = [q for q, _ in REAL[host]]
    found = compare._grade_all(client, pages, questions, compare.OWNER, compare.MY_GRADE)
    return [compare._check(raw, pages) for raw in found]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf8")
    client = OlostepClient()
    sites = {host: list(site.read_site(client, host))[-1]["site"] for host in REAL}
    rows = []
    for number in range(1, ROUNDS + 1):
        with tempfile.TemporaryDirectory() as folder:
            compare.CACHE = Path(folder)  # never score a saved answer
            with ThreadPoolExecutor(3) as pool:
                graded = list(pool.map(lambda host: grade(client, host, sites[host]), REAL))
        for host, answers in zip(REAL, graded):
            rows += [(number, host, q, wanted, got, outcome(wanted, got)) for (q, wanted), got in zip(REAL[host], answers)]
    lines = ["| Round | Questions | Right | Held back | Missed | Wrong answer shown |", "|---|---|---|---|---|---|"]
    for number in range(1, ROUNDS + 1):
        count = Counter(r[5] for r in rows if r[0] == number)
        lines.append(f"| {number} | {sum(count.values())} | {count['right']} | {count['held back']} | {count['missed']} | {count['wrong']} |")
    lines += ["", "## Everything that wasn't right", ""]
    lines += [f"- Round {n}, {h}: “{q}” {o}. Got: {g['answer'] or 'nothing'} “{g['quote']}”" for n, h, q, _, g, o in rows if o != "right"] or ["None."]
    text = "\n".join(lines) + "\n"
    (Path(__file__).parent / "real_results.md").write_text(text, "utf8")
    print(text)


if __name__ == "__main__":
    main()
