"""Web server. Run with: uvicorn app:app"""

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from queue import Queue

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from agent.clashes import find_clashes
from agent.compare import compare, questions_for
from agent.limits import LimitError, Limits, is_public
from agent.local import LocalClient
from agent.marketing import ads
from agent.olostep_client import OlostepClient, OlostepError
from agent.site import CACHE, SiteError, host_of, offers, read_site

app = FastAPI(title="Ask Both")
log = logging.getLogger("askboth")
EXAMPLES = Path(__file__).parent / "examples"
limits = Limits(credits=lambda: client().credits())


@lru_cache
def client() -> OlostepClient | LocalClient:
    local = os.environ.get("ASKBOTH_LOCAL_LLM")
    return LocalClient(local) if local else OlostepClient()


class Pair(BaseModel):
    mine: str = Field(min_length=3, max_length=300)
    rival: str = Field(min_length=3, max_length=300)


class Question(Pair):
    question: str = Field(min_length=3, max_length=200)


def explain(error: Exception) -> str:
    if isinstance(error, SiteError):
        return str(error)
    log.error("request failed: %r", error)
    if isinstance(error, OlostepError) and error.status == 402:
        return "The Olostep account is out of credits."
    if isinstance(error, OlostepError) and error.status in (0, 401):
        return "The Olostep API key is missing or not accepted."
    return "Olostep couldn’t finish that. Please try again."


def saved_result(mine: str, rival: str) -> Path | None:
    """A finished comparison: an example that ships with the app, or one already run here."""
    name = f"{host_of(mine).removeprefix('www.')}--{host_of(rival).removeprefix('www.')}.json"
    return next((folder / name for folder in (CACHE / "results", EXAMPLES) if (folder / name).exists()), None)


def visitor(request: Request) -> str:
    """The host's proxy sets this header. A faked one only dodges the per-visitor limit, not the daily one."""
    header = "x-real-ip" if os.environ.get("VERCEL") else "cf-connecting-ip"
    return request.headers.get(header) or (request.client.host if request.client else "")


def load(address: str) -> dict:
    return [step for step in read_site(client(), address)][-1]["site"]


@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "web" / "index.html")


@app.post("/api/compare")
def compare_sites(pair: Pair, request: Request):
    who = visitor(request)

    def run():
        booked = False
        try:
            if host_of(pair.mine).removeprefix("www.") == host_of(pair.rival).removeprefix("www."):
                raise SiteError("Those are the same website. Enter a rival’s.")
            if done := saved_result(pair.mine, pair.rival):
                yield json.dumps({"result": json.loads(done.read_text("utf8"))}) + "\n"
                return
            if is_public():
                limits.start("compare", who)
                booked = True
            yield json.dumps({"hosts": [host_of(pair.mine), host_of(pair.rival)], "text": "Finding the pages customers rely on"}) + "\n"
            updates: Queue = Queue()

            def read(address):
                try:
                    for step in read_site(client(), address):
                        if "site" in step:
                            return step["site"]
                        updates.put(step)
                finally:
                    updates.put(None)

            with ThreadPoolExecutor(2) as pool:
                jobs = [pool.submit(read, address) for address in (pair.mine, pair.rival)]
                running = 2
                while running:
                    step = updates.get()
                    if step is None:
                        running -= 1
                    else:
                        yield json.dumps(step) + "\n"
                mine, rival = (job.result() for job in jobs)
            yield json.dumps({"text": "Working out what your customers ask"}) + "\n"
            plan = questions_for(client(), mine)
            yield json.dumps({"text": "Asking each website the same questions", "questions": plan["questions"]}) + "\n"
            rows = compare(client(), mine, rival, plan["questions"])
            yield json.dumps({"text": f"Looking for contradictions on {mine['host']}"}) + "\n"
            clashes = find_clashes(client(), mine)
            yield json.dumps({"text": "Writing ads from what we confirmed"}) + "\n"
            try:
                adverts = ads(client(), mine, rival, rows, clashes)
            except (OlostepError, httpx.HTTPError, ValueError, KeyError) as error:
                log.error("ads failed: %r", error)
                adverts = None  # the comparison is still worth showing
            result = {
                "ads": adverts,
                "clashes": clashes,
                "business_type": plan["business_type"],
                "rows": rows,
                "yours": {"host": mine["host"], "pages": [p["url"] for p in mine["pages"]], "offers": offers(mine)},
                "rival": {"host": rival["host"], "pages": [p["url"] for p in rival["pages"]], "offers": offers(rival)},
            }
            if adverts is not None:
                path = CACHE / "results" / f"{mine['host'].removeprefix('www.')}--{rival['host'].removeprefix('www.')}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(result, ensure_ascii=False), "utf8")
            yield json.dumps({"result": result}) + "\n"
        except LimitError as error:
            yield json.dumps({"error": str(error)}) + "\n"
        except (SiteError, OlostepError, httpx.HTTPError, ValueError, KeyError) as error:
            yield json.dumps({"error": explain(error)}) + "\n"
        finally:
            if booked:
                limits.finish("compare")

    return StreamingResponse(run(), media_type="application/x-ndjson")


@app.post("/api/ask")
def ask(body: Question, request: Request):
    booked = False
    try:
        host_of(body.mine), host_of(body.rival)
        if is_public():
            limits.start("ask", visitor(request))
            booked = True
        return compare(client(), load(body.mine), load(body.rival), [" ".join(body.question.split())])[0]
    except (SiteError, OlostepError, httpx.HTTPError, ValueError, KeyError) as error:
        return JSONResponse({"error": explain(error)}, 502)
    except LimitError as error:
        return JSONResponse({"error": str(error)}, 429)
    finally:
        if booked:
            limits.finish("ask")


@app.get("/health")
def health():
    return {"ok": True}
