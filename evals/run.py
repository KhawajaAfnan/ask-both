"""Measures how often the AI steps are right, on made-up shops with known answers.

Run from the project folder with: python -m evals.run
Uses roughly 400 Olostep credits. Writes evals/results.md.
"""

import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import clashes, compare, site
from agent.local import LocalClient
from agent.olostep_client import OlostepClient
from agent.site import normalise

from .cases import CASES


def same_clash(found: dict, pair: tuple[str, str]) -> bool:
    said = [normalise(found["quote"]), normalise(found["conflict"]["quote"])]
    one, two = map(normalise, pair)
    return (one in said[0] and two in said[1]) or (one in said[1] and two in said[0])


def run_case(client, case: dict) -> dict:
    shop = {"host": case["host"], "reader": "eval", "pages": [{"url": f"https://{case['host']}{p}", "text": t} for p, t in case["pages"].items()]}
    found = clashes.find_clashes(client, shop)
    hits = [pair for pair in case["clashes"] if any(same_clash(f, pair) for f in found)]
    extra = [f for f in found if not any(same_clash(f, pair) for pair in case["clashes"])]
    questions = [q for q, _, _ in case["questions"]]
    graded = [compare._check(raw, shop) for raw in compare._grade_all(client, shop, questions, compare.OWNER, compare.MY_GRADE)]
    answers = []
    for (question, verdicts, text), got in zip(case["questions"], graded):
        ok = got["verdict"] in verdicts and normalise(text) in normalise(got["quote"])
        answers.append({"question": question, "ok": ok, "missing": verdicts == ["missing"], "want": verdicts, "got": got})
    return {"host": case["host"], "planted": case["clashes"], "hits": hits, "extra": extra, "answers": answers}


def main() -> None:
    local = os.environ.get("ASKBOTH_LOCAL_LLM")
    client = LocalClient(local) if local else OlostepClient()
    with tempfile.TemporaryDirectory() as folder:
        site.CACHE = compare.CACHE = Path(folder)  # never score a saved answer
        with ThreadPoolExecutor(1 if local else 2) as pool:
            results = list(pool.map(lambda case: run_case(client, case), CASES))
    answers = [a for r in results for a in r["answers"]]
    present, absent = [a for a in answers if not a["missing"]], [a for a in answers if a["missing"]]
    score = lambda group: f"{sum(a['ok'] for a in group)} of {len(group)}"
    lines = [
        "# Eval results",
        "",
        f"Ran on {'a local model' if local else 'Olostep'}, on {len(CASES)} made-up shops. This is a small test, so read it as a check, not a guarantee.",
        "",
        "| What we measured | Result |",
        "|---|---|",
        f"| Planted contradictions found | {sum(len(r['hits']) for r in results)} of {sum(len(r['planted']) for r in results)} |",
        f"| False alarms | {sum(len(r['extra']) for r in results)} |",
        f"| Questions the site answers, graded correctly with the right quote | {score(present)} |",
        f"| Questions the site doesn't answer, correctly marked as missing | {score(absent)} |",
        "",
        "## Mistakes",
        "",
    ]
    mistakes = [f"- {r['host']}: missed “{a}” against “{b}”" for r in results for a, b in r["planted"] if (a, b) not in r["hits"]]
    mistakes += [f"- {r['host']}: false alarm, “{f['quote']}” against “{f['conflict']['quote']}”" for r in results for f in r["extra"]]
    mistakes += [
        f"- {r['host']}: “{a['question']}” should be {' or '.join(a['want'])}, got {a['got']['verdict']} “{a['got']['quote']}”"
        for r in results
        for a in r["answers"]
        if not a["ok"]
    ]
    text = "\n".join(lines + (mistakes or ["None."])) + "\n"
    (Path(__file__).parent / "results.md").write_text(text, "utf8")
    sys.stdout.reconfigure(encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
