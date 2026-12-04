"""Who a minister met from outside, and what kind of engagement it was (parties.py). Every name here is a public body or
made up."""
from registers.ministers_diaries import attendees as A
from registers.ministers_diaries import parties as P

HOUSE = P.house_of(["Nicola WILLIS", "Chris BISHOP"], ["Hon Chris Bishop"])


def rows(text):
    got, why = A.split(text)
    assert not why
    return got


def names(meeting, attendees=""):
    act, subject, ps = P.read(meeting, rows(attendees) if attendees else [], HOUSE)
    return act, [(n, kind, s) for n, f, kind, s, via, person in ps]


def test_the_activity_is_the_titles_label_or_its_words():
    assert P.activity("MEET: Fonterra") == ("meeting", "Fonterra")
    assert P.activity("MEDIA: Newstalk ZB")[0] == "media"
    assert P.activity("ATTEND & SPEAK: Faraday Annual Conference")[0] == "speech"
    assert P.activity("ZOOM MEET: Officials")[0] == "call"
    assert P.activity("Meeting with Stryker") == ("meeting", "Stryker")
    assert P.activity("Cabinet")[0] == "cabinet"
    assert P.activity("Digital Health Fest Day 2")[0] == "other"


def test_a_body_in_the_title_or_the_attendees_is_a_party_with_its_sector():
    assert names("MEET: Federated Farmers", "Federated Farmers representatives")[1] == [
        ("Federated Farmers", "organisation", "industry body")]
    act, got = names("MEET: Wenita Forest Products", "Wenita Forest representatives")
    assert ("Wenita Forest Products", "organisation", "business") in got
    assert names("MEET: Clubs NZ", "Lucy Waterreus, Clubs NZ Chief Executive")[1][0][:2] == ("Clubs NZ", "organisation")


def test_the_crowns_and_the_houses_own_and_bare_groups_are_never_parties():
    assert names("MEET: MBIE Officials", "MBIE Officials")[1] == []
    assert names("MEET: Multi Minister Meeting", "Ministers")[1] == []
    assert names("MEET: Cabinet Committee", "Hon Willis, Bishop")[1] == []
    assert names("MEET: Nicola Willis", "Nicola Willis")[1] == []
    assert names("ATTEND: Revolut Launch", "Invited guests")[1] == [("Revolut Launch", "organisation", "business")] or \
        names("ATTEND: Revolut Launch", "Invited guests")[1] == []


def test_every_party_of_a_media_engagement_is_media_and_a_stand_up_is_no_party():
    act, got = names("MEDIA: Newstalk ZB", "Mike Hosking")
    assert act == "media" and all(s == "media" for _, _, s in got) and ("Newstalk ZB", "organisation", "media") in got
    assert names("MEDIA: Stand-up")[1] == []


def test_an_entry_naming_an_address_gives_its_activity_only():
    entry = {"key": "e1", "meeting": "MEET: Fonterra", "meeting_names_address": True, "attendees_names_address": False,
             "document": "a" * 64, "page": 1, "read_from": "text", "profile": "mcp-diary-entry", "profile_version": 4,
             "loaded_at": "2026-12-05T00:00:00+13:00"}
    meeting, parties = P.rows(entry, rows("Fonterra staff"), HOUSE)
    assert meeting[:4] == ("e1", "meeting", "", 0) and parties == []
    entry["meeting_names_address"] = False
    meeting, parties = P.rows(entry, rows("Fonterra staff"), HOUSE)
    assert meeting[3] == 1 and parties[0][:7] == ("e1/party/1", "e1", 1, "Fonterra", "fonterra", "organisation", "business")
    assert len(meeting) == len(P.MEETING_COLUMNS) and len(parties[0]) == len(P.PARTY_COLUMNS)


def test_the_sectors():
    for name, s in (("NZ Herald", "media"), ("Auckland Council", "local government"), ("Grocery Council", "industry body"),
                    ("Ngai Tahu", "iwi and Māori"), ("Australian High Commissioner", "international"),
                    ("University of Otago", "education"), ("Unite Union", "union"), ("ANZ", "business"),
                    ("Something Else", "other")):
        assert P.sector(name) == s, name


def test_a_role_word_a_number_and_a_leading_with_are_no_party():
    for meeting, att in (("MEET: Organiser", "Organiser"), ("MEET: Three", "Three"),
                         ("MEET: Social Investment Fund Ministerial Group", "")):
        assert names(meeting, att)[1] == [], meeting
    assert names("MEDIA: Three")[1] == [("Three", "organisation", "media")], "Three, the broadcaster"
    assert names("MEDIA: with Glenn McConnell")[1] == [("Glenn McConnell", "person", "media")] or \
        [n for n, _, _ in names("MEDIA: with Glenn McConnell")[1]] == ["Glenn McConnell"]
