"""registers.news.gold.production on a fixture: no database, no reader store, no model."""
from registers.news.gold import production as P
from registers.news.gold import questions as Q

FILL = " ".join(["The council met on Tuesday to consider the long-term plan for the district."] * 20)
BODY = ("Acme Widgets chief executive Jane Roe said the factory would stay open. "
        "\"We are committed to this town and to every worker here,\" Roe said.\n\n"
        "Critics savaged Acme Widgets for its handling of the closure talks, calling the company reckless.\n\n" + FILL)
ENTS = {"e1": {"name": "Jane Roe", "kind": "person", "forms": ["Jane Roe", "Roe"]},
        "e2": {"name": "Acme Widgets", "kind": "organisation", "forms": ["Acme Widgets"]},
        "e3": {"name": "a violin", "kind": "thing", "forms": ["violin"]}}
ITEMS = {"roles": [{"who": "e1", "role": "chief executive", "of": "e2", "unit": None}],
         "quotes": [{"text": "We are committed to this town and to every worker here,", "speaker": "e1", "form": "direct",
                     "channel": "interview"},
                    {"text": "words that the article never prints at all anywhere", "speaker": "e1", "form": "direct"}],
         "sentiment": [{"toward": "e2", "from": "article", "value": "negative", "evidence": "calling the company reckless"},
                       {"toward": "e2", "from": "article", "value": "neutral", "evidence": "the factory would stay open"},
                       {"toward": "e3", "from": "article", "value": "positive", "evidence": "Critics savaged"}]}


def _art(key, title, body=BODY, host="example.co.nz"):
    return {"url_key": key, "url": f"https://{host}/business/{key}", "host": host, "title": title, "author": "A Writer",
            "published_at": "2026-12-05 10:00", "read_at": "2026-12-06 11:00", "reading_key": key, "text": body}


def _build(arts, quota=None):
    readings = {a["url_key"]: {"article": {"type": "news"}, "entities": ENTS} for a in arts}
    return P.build(arts, readings.get, {a["url_key"]: ITEMS for a in arts}, "registers.news.read 99", 8, 7,
                   quota or {"role": 5, "quote": 5, "sentiment": 5})


def test_asks_build2s_kinds_in_its_words_with_bad_question():
    out = _build([_art(f"k{i}", f"Fixture factory story number {i} zq") for i in range(3)], quota={"role": 1, "quote": 1, "sentiment": 1})
    kinds = [q["kind"] for q in out["questions"]]
    assert sorted(set(kinds)) == ["quote", "role", "sentiment"]
    assert kinds == sorted(kinds, key=Q.ORDER2.index)                      # costliest first
    assert len({q["article"] for q in out["questions"]}) == len(out["questions"])   # one question an article
    for q in out["questions"]:
        assert q["choices"][-1] == Q.BAD
        assert q["sides"]["model"]
    role = next(q for q in out["questions"] if q["kind"] == "role")
    assert "".join(p["text"] for p in role["ask"]) == "Does this text say Jane Roe holds the title “chief executive” at Acme Widgets?"
    assert {p.get("mark") for p in role["context"]} >= {"who", "role", "org"}
    assert "registers.news.read 99" in out["about"] and "2026-12-06" in out["about"]
    assert out["title"] == "News golden sample, tranche 8 (the live reader)"


def test_skip_rules_hold():
    out = _build([_art("k1", "Fixture skip story zq")], quota={"role": 1, "quote": 1, "sentiment": 1})
    sk = out["skipped"]
    assert sk.get("sentiment (the model found no tone)") == 1
    assert sk.get("sentiment (the target is a thing, not a person or organisation)") == 1
    assert sk.get("quote") == 1                      # the words are not in the text: never asked


def test_short_paywalled_and_repeated_articles_are_not_sampled():
    arts = [_art("short", "Fixture short story zq", body="A brief."),
            _art("pay", "Fixture paywall story zq", body=FILL + " Subscribe to continue reading."),
            _art("a", "Fixture twin story zq"), _art("b", "Fixture twin story zq!")]
    out = _build(arts)
    sk = out["skipped"]
    assert sk["article (short text)"] == 1 and sk["article (a paywall stub)"] == 1
    assert sk["article (an earlier tranche's or a twin's title)"] == 1
    assert set(out["articles"]) <= {"a"}


def test_addresses_are_masked_before_the_file():
    out = _build([_art("m", "Fixture masked story zq", body="Police went to 12 Example Street on Monday. " + BODY)])
    assert "m" in out["articles"] and "Example Street" not in out["articles"]["m"]["body"]


def test_spread_key_takes_sites_in_turn_big_ones_a_little_more():
    assert P.spread_key(1, 100_000) < P.spread_key(1, 30) < P.spread_key(2, 30)
    assert P.spread_key(4, 100_000) > P.spread_key(1, 30)
