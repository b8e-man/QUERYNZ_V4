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
    return act, [(n, kind, s) for n, f, kind, s, via, person, ref in ps]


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


# the register rule (parties 3): every organisation here is invented
REGISTRY = P.registry_of([
    ("companies", "companies/9429000000001", "9429000000001", "KARORO BREWERIES LIMITED"),
    ("companies", "companies/9429000000002", "9429000000002", "PUKETAPU DAIRY LIMITED"),
    ("companies", "companies/9429000000003", "9429000000003", "TWIN NAME LIMITED"),
    ("companies", "companies/9429000000004", "9429000000004", "TWIN NAME LTD"),            # two bodies: no party
    ("companies", "other_incorporated/9429000000005", "9429000000005", "Harakeke Growers Incorporated"),
    ("charities", "charities/CC99001", "9429000000005", "Harakeke Growers Incorporated"),   # the same body
    ("charities", "charities/CC99002", None, "Kowhai Reading Trust"),
    ("companies", "companies/9429000000006", "9429000000006", "WELLINGTON LIMITED"),         # a place: never
    ("companies", "companies/9429000000007", "9429000000007", "OFFICIALS LIMITED"),          # a group: never
    ("companies", "companies/9429000000008", "9429000000008", "MINISTRY OF WIDGETS LIMITED"),  # the Crown's: never
])


def reg(meeting, attendees=""):
    act, subject, ps = P.read(meeting, rows(attendees) if attendees else [], HOUSE, REGISTRY)
    return [(n, kind, s, ref) for n, f, kind, s, via, person, ref in ps]


def test_a_title_naming_exactly_one_register_organisation_is_a_party_with_its_record():
    assert reg("VISIT: Karoro Breweries Site") == [
        ("Karoro Breweries", "organisation", "business", "companies:companies/9429000000001")]
    assert reg("MEET: Puketapu Dairy")[0][3] == "companies:companies/9429000000002"
    assert reg("CALL: Puketapu Dairy HQ")[0][0] == "Puketapu Dairy"
    assert reg("SPEAK: Kowhai Reading Trust") == [
        ("Kowhai Reading Trust", "organisation", "community", "charities:charities/CC99002")]
    # one body in both registers is one organisation, its companies record the ref
    assert reg("MEET: Harakeke Growers")[0][3] == "companies:other_incorporated/9429000000005"
    # without the registers, as before: no party
    assert names("VISIT: Karoro Breweries Site")[1] == []


def test_a_register_name_two_bodies_share_a_place_a_group_or_the_crowns_is_no_party():
    assert reg("MEET: Twin Name") == []
    assert reg("VISIT: Wellington") == []
    assert reg("MEET: Officials") == []
    assert reg("MEET: Ministry of Widgets") == []
    assert "ministryofwidgets" not in REGISTRY


def test_a_common_word_a_place_initials_a_crown_name_or_a_piece_an_and_borders_is_no_register_party():
    rows = [("companies", "companies/1", "1", "HARBOUR LIMITED"), ("companies", "companies/2", "2", "PAPAROA LIMITED"),
            ("companies", "companies/3", "3", "Z Q X LIMITED"), ("companies", "companies/4", "4", "TOTARA ROPE LIMITED"),
            ("companies", "companies/5", "5", "KAHIKA WOOL LIMITED"), ("companies", "companies/6", "6", "TAKAHE BOARD LIMITED"),
            ("public_sector", "public_sector/7", "7", "Takahe Board – the Crown's Takahe Body")]
    common = P.common_words(["Visit the harbour site", "Tour of the harbour"])
    reg2 = P.registry_of(rows, common, frozenset({"paparoa"}))
    assert set(reg2) == {"totararope", "kahikawool"}
    got = lambda m: [r[6] for r in P.read(m, [], HOUSE, reg2)[2] if r[6]]  # noqa: E731 — initials stay a party, unlinked
    assert got("VISIT: Harbour") == [] and got("VISIT: Paparoa") == [] and got("MEET: ZQX") == []
    assert got("MEET: Takahe Board") == []
    assert got("MEET: Totara Rope") == ["companies:companies/4"]
    assert got("VISIT: Totara Rope and Kahika Wool Growers") == []     # "and" may sit inside a name
    assert got("VISIT: Totara Rope, Kahika Wool") == ["companies:companies/4", "companies:companies/5"]


def test_only_engagements_with_an_outside_party_look_up_the_registers():
    for meeting in ("CABINET: Karoro Breweries", "TRAVEL: Karoro Breweries Site", "OFFICIALS: Karoro Breweries"):
        assert reg(meeting) == [], meeting
    assert P.title_cores("VISIT: Karoro Breweries Site") == {"karorobreweries"}
    assert P.title_cores("TRAVEL: Karoro Breweries") == set()


def test_the_party_row_carries_the_register_ref():
    entry = {"key": "e2", "meeting": "VISIT: Karoro Breweries Site", "meeting_names_address": False,
             "attendees_names_address": False, "document": "b" * 64, "page": 1, "read_from": "text",
             "profile": "mcp-diary-entry", "profile_version": 4, "loaded_at": "2026-12-05T00:00:00+13:00"}
    meeting, parties = P.rows(entry, [], HOUSE, REGISTRY)
    row = dict(zip(P.PARTY_COLUMNS, parties[0]))
    assert meeting[3] == 1 and row["name"] == "Karoro Breweries" and row["folded"] == "karorobreweries"
    assert row["register_ref"] == "companies:companies/9429000000001"
    assert row["place"] == "record: meeting and the register"
    assert P.rows(entry, [], HOUSE)[1] == []
