import contextlib
import json

from support import reader as rd
from registers.news import gates as G, read as R

ENTS = {"e1": {"name": "Richard Allen", "kind": "person", "forms": ["Richard Allen", "Allen"]},
        "e2": {"name": "Fonterra", "kind": "organisation", "forms": ["Fonterra"]},
        "e3": {"name": "Police", "kind": "organisation", "forms": ["Police"]}}
TEXT = ("Fonterra chief executive Richard Allen said they did not comment on market speculation. "
        "One person has died following a crash last night in Westmere. "
        "The report says the river is in poor health and getting worse every year.")


def test_a_quote_is_kept_with_a_speaker_and_its_words_in_the_text_and_a_document_is_a_citation():
    near = {"text": "they did not comment on market speculation", "speaker": "e1", "channel": "interview"}
    assert G.quote(near, ENTS, TEXT)["kept"]
    far = dict(near, speaker="e3")
    assert G.quote(far, ENTS, TEXT)["kept"], "gates 2: the 250-character rule is withdrawn"
    doc = {"text": "the river is in poor health", "speaker": "e2", "channel": "document"}
    v = G.quote(doc, ENTS, TEXT)
    assert not v["kept"] and v["citation"]
    assert not G.quote(dict(near, speaker=None), ENTS, TEXT)["kept"]
    assert not G.quote(dict(near, text="words the article never prints"), ENTS, TEXT)["kept"]


def test_the_words_of_a_quote_are_found_whichever_way_its_quote_marks_are_printed():
    text = "She said: “It’s the council’s job”, and he said \"we can't wait for it\"."
    said = lambda t: G.quote({"text": t, "speaker": "e1"}, ENTS, text)["kept"]
    assert said("It's the council's job") and said("\"It's the council’s job\"")
    assert said("we can’t wait for it")
    assert not said("Its the council’s job"), "only the marks are alike: a missing mark is not a match"
    assert not said("it’s the council’s job"), "nor another letter"
    assert not said("It′s the council"), "a prime is no quote mark"
    assert not said("'It's the council's job'"), "nor a single mark for a double"


def test_the_words_of_a_quote_are_found_however_their_spaces_are_printed():
    text = "He said \"we are over it.  There are narrow roads\nall\t around\". It had, he\n\n(Advertisement)\n\nsaid, been slow."
    said = lambda t: G.quote({"text": t, "speaker": "e1"}, ENTS, text)["kept"]
    assert said("we are over it. There are narrow roads all around")
    assert said("we are  over it.\nThere are narrow")
    assert not said("we are over it. There were narrow roads"), "a word differs"
    assert not said("It had, he said, been slow"), "other text stands between the words"
    assert not said("we areover it") and not said("wearing over it"), "a space is never taken out, only made one"
    assert not said(" \n "), "no words at all"


def test_a_role_passes_whole_since_gates_2():
    ok = lambda role: G.role({"role": role}, ENTS, TEXT)["kept"]
    assert all(ok(r) for r in ("chief executive", "chairs", "Labour's", "member of", "former chief executive"))


def test_a_claim_needs_its_claimant_and_a_verb_of_saying_in_its_own_sentence_and_the_writers_pass():
    said = {"says": "e1", "span": "they did not comment on market speculation"}
    assert G.claim(said, ENTS, TEXT)["kept"]
    fact = {"says": "e3", "span": "One person has died following a crash last night"}
    assert G.claim(fact, ENTS, TEXT)["rule"] == "the claimant is not named in the span's sentence"
    assert G.claim(dict(fact, says="writer"), ENTS, TEXT)["kept"]


def test_a_tone_passes_whole_since_gates_2():
    assert G.tone({"evidence": "acclaimed director"}, ENTS, TEXT)["kept"]
    assert G.tone({"evidence": "a dangerous bluff that will divide"}, ENTS, TEXT)["kept"]


def test_apply_marks_every_item_and_removes_none():
    got = {"entities": ENTS, "roles": [{"role": "chief executive"}, {"role": "chairs"}],
           "quotes": [{"text": "words the article never prints", "speaker": "e1"}], "claims": None,
           "sentiment": [{"evidence": "blockbuster"}]}
    counts = G.apply(got, TEXT)
    assert counts["roles"] == {"kept": 2, "dropped": 0, "citations": 0}
    assert counts["quotes"]["dropped"] == 1 and len(got["quotes"]) == 1 and "gate" in got["quotes"][0]


class FakeConn:
    def __init__(self, article):
        self.article, self.sql = article, []

    def execute(self, sql, params=()):
        self.sql.append((sql, params))
        row = self.article if "FROM news_private.articles" in sql else None
        return type("Cur", (), {"fetchone": lambda _s: row, "fetchall": lambda _s: []})()

    @contextlib.contextmanager
    def transaction(self):
        yield

    @contextlib.contextmanager
    def cursor(self):
        conn = self

        class Cur:
            def executemany(self, sql, rows):
                conn.sql.append((sql, list(rows)))
        yield Cur()


def test_a_piece_reads_once_stores_ungated_and_replays_the_store_the_second_time(tmp_path):
    store = rd.Store(str(tmp_path))
    calls = []

    def fake_read(text, url, model):
        calls.append(text)
        assert "HEADLINE: Rumour" in text
        return ({"entities": ENTS, "roles": [{"who": "e1", "role": "chief executive", "of": "e2"}],
                 "quotes": [{"text": "they did not comment on market speculation", "speaker": "e1", "channel": "interview"}],
                 "claims": [], "sentiment": []}, "qwen4exp", 1.0)

    conn = FakeConn(("Rumour", "A Writer", TEXT))
    line = R.piece("k1", conn=conn, url="u", model="qwen4exp", store=store, read=fake_read)
    assert "read" in line and "2 of 2 items kept" in line and len(calls) == 1
    key = R.key_for(R.text_sha(R.text_of("Rumour", "A Writer", TEXT)), "qwen4exp")
    stored = json.loads(store.get(key).text)
    assert "gate" not in stored["roles"][0]            # the store holds the reading ungated
    inserted = next(rows for sql, rows in conn.sql if "INSERT INTO news_private.read_items" in sql)
    assert {(k, kept) for _, k, _, _, kept, _, _ in inserted} == {("roles", True), ("quotes", True)}
    line = R.piece("k1", conn=FakeConn(("Rumour", "A Writer", TEXT)), url="u", model="qwen4exp", store=store, read=fake_read)
    assert "replayed" in line and len(calls) == 1


def test_a_piece_refuses_without_the_workers_card(monkeypatch, capsys):
    monkeypatch.delenv("QV4_MODEL_URL", raising=False)
    monkeypatch.delenv("QV4_MODEL", raising=False)
    assert R.main(["--piece", "k1"]) == 2 and "refused" in capsys.readouterr().out


def test_te_reo_and_a_paywall_stub_are_skipped_and_recorded_without_a_model_call(tmp_path):
    reo = "Ko ngā tāngata i tahae ngā uri Tangaroa. Kua tae te wā ki te whakahau i ā tātou hunga taiohi, kia kaha rātou."
    assert R.skip_reason(reo).startswith("te reo Māori")
    assert R.skip_reason(TEXT) is None
    assert R.skip_reason("Golfer Ko edges Korda in a sensational finish, Ko said the AI caddie helped. " * 5) is None
    assert R.skip_reason(TEXT + " Already a subscriber? Sign in to continue reading") == "ends on a paywall prompt"
    conn = FakeConn(("Rongo", "", reo))
    line = R.piece("k2", conn=conn, url="u", model="qwen4exp", store=rd.Store(str(tmp_path)),
                   read=lambda *a: (_ for _ in ()).throw(AssertionError("no model call")))
    assert "skipped, te reo" in line
    done = next(p for sql, p in conn.sql if "INSERT INTO news_private.read_done" in sql)
    assert done[6] == "skipped" and "te reo" in done[8]


def test_the_news_read_runs_on_the_model_profile_its_document_profile_names():
    from registers.news import read as R
    from support import profiles
    from support.scheduler import registry as reg
    p = profiles.profile("news-article")
    assert p is not None and R.PROFILE_VERSION == profiles.reading_version("news-article")
    assert reg.load()["qv4-news-read"].profile == p["config"]["model_profile"] == "news-reader"
    assert p["config"]["passes"] == R.SETTINGS["passes"] and p["config"]["gates"] == R.G.GATES


def test_a_piece_given_connect_holds_no_connection_across_the_model_call(tmp_path):
    """26 November 2026: 32 pieces each holding the owner login through the read filled its 40 connections."""
    open_now, opened = [0], []
    conn = FakeConn(("Rumour", "A Writer", TEXT))

    @contextlib.contextmanager
    def connect():
        open_now[0] += 1
        opened.append(1)
        try:
            yield conn
        finally:
            open_now[0] -= 1

    def fake_read(text, url, model):
        assert open_now[0] == 0, "a connection is open while the model reads"
        return ({"entities": ENTS, "roles": [], "quotes": [], "claims": [], "sentiment": []}, "qwen38-27b", 1.0)

    line = R.piece("k1", connect=connect, url="u", model="qwen38-27b", store=rd.Store(str(tmp_path)), read=fake_read)
    assert "read" in line and len(opened) == 2 and open_now[0] == 0
    assert any("INSERT INTO news_private.read_items" in sql or "news_private" in sql for sql, _ in conn.sql)
