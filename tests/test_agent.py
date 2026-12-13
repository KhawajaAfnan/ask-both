import json

import pytest
from fastapi.testclient import TestClient

import app as server
from agent import compare as compare_module
from agent import site as site_module
from agent.clashes import find_clashes
from agent.compare import _check, _usable, compare
from agent.limits import LimitError, Limits
from agent.marketing import ads
from agent.site import SiteError, _check_public, _choose, _clean, host_of, locate, offers, passages


class Anyone:
    def can_fetch(self, *_):
        return True


class FakeClient:
    """Replays answers in order and serves one page that was not read at first."""

    name = "fake"  # named clients run one call at a time, so replies stay in order
    batch = 20

    def __init__(self, replies):
        self.replies = list(replies)
        self.tasks = []

    def answer(self, task, shape):
        self.tasks.append(task)
        return self.replies.pop(0)

    def scrape(self, url):
        return {"result": {"markdown_content": "Desks arrive in 10 - 12 working days."}}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(site_module, "CACHE", tmp_path)
    monkeypatch.setattr(compare_module, "CACHE", tmp_path)
    monkeypatch.setattr(site_module, "_robots", lambda host: Anyone())


def shop(host, **pages):
    return {"host": host, "pages": [{"url": f"https://{host}/{k}", "text": v} for k, v in pages.items()]}


def grade(verdict, quote="", **more):
    return {"number": "1", "verdict": verdict, "answer": "A." if quote else "", "quote": quote, **more}


def test_invented_quote_is_not_shown():
    site = shop("a.com", faq="Furniture has a 6-month warranty.")
    assert _check(grade("answered", "a 10 year warranty"), site)["verdict"] == "unconfirmed"
    assert _check(grade("answered", "6 month warranty"), site)["url"] == "https://a.com/faq"


def test_quote_must_match_whole_words():
    assert locate(shop("a.com", faq="Delivery in 115 days flat"), "15 days flat") is None


def test_each_question_finds_its_passage():
    site = shop("a.com", faq="Cancel within 24 hours.\n" + "Order tracking text. " * 60 + "\nFurniture has a 6-month warranty.")
    assert any("6-month" in p["text"] for p in passages(site, "What warranty covers defects?", 3))


def test_answer_from_an_unread_page_is_checked_and_saved():
    mine = shop("a.com", faq="Furniture arrives in 15-25 working days.")
    rival = shop("b.com", faq="We deliver in 5 days.")
    client = FakeClient(
        [
            (grade("answered", "deliver in 5 days"), []),
            (grade("answered", "arrive in 10 - 12 working days"), ["https://a.com/desk", "https://elsewhere.com/x"]),
        ]
    )
    row = compare(client, mine, rival, ["When will it arrive?"])[0]
    assert row["yours"]["url"] == "https://a.com/desk"
    assert len(mine["pages"]) == 2
    assert compare(client, mine, rival, ["When will it arrive?"])[0] == row  # saved, so no second call


class SameAnswer(FakeClient):
    def __init__(self, reply):
        super().__init__([])
        self.reply = reply

    def answer(self, task, shape):
        return self.reply


def clash_client(one, two):
    return SameAnswer(({"contradictions": [{"quote_one": one, "quote_two": two, "explanation": "x"}]}, []))


@pytest.mark.parametrize(
    "two,found",
    [
        ("Delivery charges apply outside Lahore", 1),  # reported once although every topic returns it
        ("Delivery costs 900 rupees", 0),  # not on the site
        ("FREE Nationwide Delivery", 0),  # the same text
        ("", 0),
    ],
)
def test_clash_needs_two_real_quotes(two, found):
    site = shop("a.com", home="FREE Nationwide Delivery!", shipping="Delivery charges apply outside Lahore.")
    assert len(find_clashes(clash_client("FREE Nationwide Delivery!", two), site)) == found


def test_not_found_reply_is_an_error_not_a_result():
    with pytest.raises(ValueError):
        compare(FakeClient([({"result": "NOT_FOUND"}, [])] * 2), shop("a.com", x="hi"), shop("b.com", x="hi"), ["Why?"])


@pytest.mark.parametrize("address", ["", "localhost", "http://127.0.0.1", "not a site", "file:///etc/passwd"])
def test_bad_addresses_are_refused(address):
    with pytest.raises(SiteError):
        host_of(address)


def test_private_hosts_are_refused(monkeypatch):
    monkeypatch.setattr(site_module.socket, "getaddrinfo", lambda *a: [(0, 0, 0, "", ("192.168.1.4", 443))])
    with pytest.raises(SiteError):
        _check_public("intranet.example.com")


def test_page_choice_stays_on_the_site():
    urls = ["https://a.com/pages/faq", "https://evil.com/faq", "https://a.com/blogs/faq", "https://a.com/collections/x"]
    picked = _choose("https://a.com", urls, Anyone())
    assert "https://a.com/pages/faq" in picked and "https://a.com/policies/refund-policy" in picked
    assert not any("evil" in u or "/blogs/" in u for u in picked)


def test_clean_drops_links_and_tags():
    assert _clean("![x](y)\n[Shop](http://z) <b>now</b>") == "Shop  now"


def ad(number, text):
    return {"fact_number": number, "angle": "x", "a_headline": "Half price", "a_text": text, "b_headline": "Too dear?", "b_text": "Look"}


def test_offers_are_found_and_prices_are_not():
    site = shop("a.com", home="Flat 50% OFF on Rugs\nFREE Nationwide Delivery!\nFREE Nationwide Delivery!\nSofa Rs.62,550 10% off\nAbout us")
    assert [o["text"] for o in offers(site)] == ["Flat 50% OFF on Rugs", "FREE Nationwide Delivery!"]


def test_ads_with_invented_numbers_or_facts_are_dropped():
    mine = shop("a.com", home="Flat 50% OFF on Rugs")
    client = FakeClient([({"ads": [ad("1", "Now 70% off"), ad("9", "Great"), ad("1", "50% off rugs")]}, [])])
    kept = ads(client, mine, shop("b.com", home="hi"), [], [])
    assert [a["a_text"] for a in kept] == ["50% off rugs"]


def test_contradicted_offer_is_not_advertised():
    clashes = [{"quote": "FREE Nationwide Delivery!", "conflict": {"quote": "Delivery charges may apply."}}]
    assert ads(FakeClient([]), shop("a.com", home="FREE Nationwide Delivery!", sofa="Free delivery!"), shop("b.com", home="hi"), [], clashes) == []


def test_ads_with_stock_promises_are_dropped():
    mine = shop("a.com", home="Flat 50% OFF on Rugs")
    client = FakeClient([({"ads": [ad("1", "50% off rugs. No hidden costs.")]}, [])] * 2)
    assert ads(client, mine, shop("b.com", home="hi"), [], []) == []


def test_paste_text_must_leave_blanks():
    assert _usable("We deliver within [delivery days].")
    assert not _usable("The website does not specify [days].") and not _usable("We deliver in 3 days.")


def test_local_model_gets_one_question_at_a_time():
    client = FakeClient([(grade("missing"), [])] * 4)
    client.batch = 1
    rows = compare(client, shop("a.com", x="hi"), shop("b.com", x="hi"), ["One?", "Two?"])
    assert [r["question"] for r in rows] == ["One?", "Two?"] and len(client.tasks) == 4


def test_shipping_question_finds_delivery_passage():
    site = shop("a.com", faq="About our shop. " * 60 + "\nRegular items: delivery in 3-6 working days.")
    assert any("3-6" in p["text"] for p in passages(site, "How long does shipping take?", 2))


def test_two_products_may_have_different_delivery_times():
    quotes = "Delivered in 5 days.", "Delivered in 20 to 30 days."
    site = shop("a.com", **{"products/sofa": quotes[0], "products/desk": quotes[1]})
    assert find_clashes(clash_client(*quotes), site) == []
    both = shop("b.com", **{"products/sofa": " ".join(quotes)})
    assert len(find_clashes(clash_client(*quotes), both)) == 1


@pytest.mark.parametrize("name", ["1", "F1", "Fact 1", "Flat 50% OFF on Rugs"])
def test_ad_may_name_its_fact_loosely(name):
    mine = shop("a.com", home="Flat 50% OFF on Rugs")
    client = FakeClient([({"ads": [ad(name, "50% off rugs")]}, [])])
    assert len(ads(client, mine, shop("b.com", home="hi"), [], [])) == 1


def test_slow_pages_do_not_hold_up_the_rest(monkeypatch):
    import time

    class Slow(FakeClient):
        def map(self, url):
            return {"urls": ["https://a.com/faq", "https://a.com/returns"]}

        def scrape(self, url):
            if "returns" in url:
                time.sleep(1.5)
            return {"result": {"markdown_content": f"{url} " + "Delivery takes five days. " * 9}}

    monkeypatch.setattr(site_module, "_check_public", lambda host: None)
    monkeypatch.setattr(site_module, "READ_SECONDS", 0.4)
    site = list(site_module.read_site(Slow([]), "a.com"))[-1]["site"]
    assert [p["url"] for p in site["pages"]] == ["https://a.com", "https://a.com/faq"]


def test_a_home_page_with_only_a_country_picker_is_refused(monkeypatch, tmp_path):
    class Picker(FakeClient):
        def map(self, url):
            return {"urls": []}

        def scrape(self, url):
            return {"result": {"markdown_content": "Select your country. " + "Pakistan, United Kingdom, United States, Global. " * 2}}

    monkeypatch.setattr(site_module, "_check_public", lambda host: None)
    monkeypatch.setattr(site_module, "CACHE", tmp_path)
    with pytest.raises(site_module.SiteError, match="few words"):
        list(site_module.read_site(Picker([]), "a.com"))


def test_a_repeated_paragraph_takes_one_passage_slot():
    copy = "Delivery charges apply to every delivery order."
    shop = {"pages": [{"url": f"https://a.com/{i}", "text": copy} for i in range(3)] + [{"url": "https://a.com/x", "text": "Delivery takes two days. " + "Sofas and tables. " * 20}]}
    texts = [p["text"] for p in passages(shop, "delivery charges", 2)]
    assert len(texts) == 2 and any("two days" in t for t in texts)


def test_public_limits(monkeypatch):
    now = [0.0]
    limits = Limits(credits=lambda: 5000, clock=lambda: now[0])
    for _ in range(3):
        limits.start("compare", "a")
        limits.finish("compare")
    with pytest.raises(LimitError, match="today’s 3"):
        limits.start("compare", "a")
    limits.start("compare", "b")
    limits.start("compare", "c")
    with pytest.raises(LimitError, match="right now"):
        limits.start("compare", "d")
    limits.finish("compare")
    limits.finish("compare")
    now[0] = 90000
    limits.start("compare", "a")


@pytest.mark.parametrize("credits", [lambda: 400, lambda: 1 / 0])
def test_low_or_unknown_balance_stops_paid_runs(credits):
    limits = Limits(credits=credits)
    for _ in range(3):  # a refused run must not stay counted as running
        with pytest.raises(LimitError, match="can’t run"):
            limits.start("compare", "a")


def test_examples_are_free_and_new_pairs_are_limited(monkeypatch):
    monkeypatch.setenv("ASKBOTH_PUBLIC", "1")
    monkeypatch.setattr(server, "limits", Limits(credits=lambda: 0))
    web = TestClient(server.app)
    example = web.post("/api/compare", json={"mine": "https://www.zellbury.com/", "rival": "outfitters.com.pk"})
    assert json.loads(example.text.splitlines()[-1])["result"]["clashes"]
    fresh = web.post("/api/compare", json={"mine": "a-shop.com", "rival": "b-shop.com"})
    assert "can’t run" in json.loads(fresh.text.splitlines()[-1])["error"]
    assert web.post("/api/ask", json={"mine": "a-shop.com", "rival": "b-shop.com", "question": "Do you deliver?"}).status_code == 429


def test_offers_drop_bold_marks():
    assert offers(shop("a.com", home="Free Shipping on all orders **Shop Now**"))[0]["text"] == "Free Shipping on all orders Shop Now"
