"""The one reading of names, with the old estate's cases carried: macrons
kept and decomposed, never deleted; honorifics off; the inversion turned
round; a bare 2–3 word name order-free; nicknames and initials never fold;
person against organisation by shape and the director register's given
names; a joint filed name flagged or left unexamined."""
import pytest

from keys import names as n


def test_diacritics_are_decomposed_not_deleted():
    assert n.fold_diacritics("Te Pāti Māori") == "Te Pati Maori"
    assert n.fold_diacritics("Chlöe Swarbrick") == "Chloe Swarbrick"
    assert n.fold_diacritics("Ricardo Menéndez March") == "Ricardo Menendez March"
    assert n.fold_diacritics("Rāwiri") == "Rawiri"
    assert n.person_key("Rāwiri Waititi") == n.person_key("Rawiri Waititi") == "rawiri waititi"
    assert n.person_name("Rāwiri Waititi").given == "Rāwiri"      # display keeps the macron


def test_honorifics_and_post_nominals_come_off():
    assert n.strip_honorifics("Rt Hon Dr Winston Peters") == "Winston Peters"
    assert n.strip_honorifics("Hon Judith Collins, KC") == "Judith Collins"
    assert n.strip_honorifics("Dr. Shane Reti MP") == "Shane Reti"
    assert n.person_name("Hon. Simon Bridges, MP").full == "Simon Bridges"


def test_the_inversion_and_the_trailing_comma():
    p = n.person_name("Cartmell, Brian")
    assert (p.given, p.family, p.inverted) == ("Brian", "Cartmell", True)
    assert n.person_name("Oliver Bruce,").full == "Oliver Bruce"
    assert n.person_key("Cartmell, Brian") == n.person_key("Brian Cartmell") == "brian cartmell"
    assert n.person_key("MILLS PHILLIP") == n.person_key("Phillip Mills")
    assert n.person_name("Phillip John Mills").middle == "John"
    assert n.person_name("Madonna").family == "Madonna"


def test_nicknames_initials_and_spellings_never_fold():
    assert n.person_key("Bill English") != n.person_key("William English")
    assert n.person_key("J. A. Smith") != n.person_key("John Adam Smith")
    assert n.person_key("Jon Smith") != n.person_key("John Smith")
    assert n.person_key("Talley's") == n.person_key("Talleys")   # an apostrophe is not a spelling


def test_organisation_key_folds_the_corporate_shell_and_not_the_party_word():
    k = n.organisation_key
    assert k("Talley's Group Limited") == k("Talleys Group Ltd") == "talleys group"
    assert k("The NZ National Party") == "new zealand national party"
    assert k("Northland") != k("Northland Party")
    assert k("Shorts Transport Ltd.") == "shorts transport"
    assert k("Hauraki Chambers (Inc)") == "hauraki chambers"


def test_person_against_organisation_by_shape_and_given_name():
    assert n.is_organisation("Toorak Chambers") is True
    assert n.is_organisation("Richard Chambers") is False
    assert n.is_organisation("Chambers Limited") is True
    assert n.is_organisation("Canterbury Nationalist Trust") is True
    assert n.is_organisation("NZLP Dunedin South Branch") is True
    assert n.is_organisation("John Key") is False
    assert n.is_organisation("Bell Gully Trust Account") is True
    g = n.given_names()
    assert len(g) > 5000
    for name in ("richard", "diane", "hine", "whetu", "aroha", "wiremu"):
        assert name in g, name
    for name in ("toorak", "tees", "canterbury", "trust", "limited"):
        assert name not in g, name


def test_name_kind_estate_party_then_the_rest():
    party_keys = {n.organisation_key("The New Zealand National Party")}
    assert n.name_kind("Estate of Richard Chambers") == "estate"
    assert n.name_kind("The New Zealand National Party", party_keys) == "party"
    assert n.name_kind("MA Capital Ltd via Ross George") == "organisation"
    assert n.name_kind("Richard Chambers") == "person"
    assert n.split_via("MA Capital Ltd via Ross George") == ("MA Capital Ltd", "Ross George")


@pytest.mark.parametrize("name", [
    "Laurence & Katrina Day", "Brendan & Jocelyn Lindsay", "Jim and Noelene Glass",
    "Keith & Joanne Thompson", "Edward & Catherine Goldsmith", "Willard & Lindy Cheung",
    "Dirk and Janet De Lu", "Sophie and Frieder Guy", "Mr & Mrs McCabe", "Dr & Mrs GMO Becroft",
    "Wares, Robert John & Irina", "Meehan, Christopher & Michaela", "Mills, Phillip & Jackie",
    "Smale, Greg & Felicity", "McBride, Murray & Necia",
    # the published donor tables' forms the first recogniser missed (ruling 73)
    "Stephen B & Virginia Fisher", "Gregory J & Paula R Dickson", "Douglas, Jeffrey Graeme & Christine Elizabeth",
    "Stewart Menzies and Megan Jean Harrison", "Brendan Lindsay and Jocelyn Lindsay", "Thompson, Peter & Grooton, Eddie",
    "Sir Brendan and Lady Jo Lindsay",
])
def test_joint_people_are_flagged(name):
    assert n.is_joint_name(name) is True, name


@pytest.mark.parametrize("name", [
    "Christopher & Banks Limited", "Christopher & Banks Ltd", "Christopher & Banks Ltd via Peter Huljich",
    "MH&K Ltd, Waitemata Trust", "RAIL & MARITIME TRANSPORT UNION", "Rail & Maritime Transport Union",
    "Service & Food Workers Union", "John Key", "Rank Group Limited", "Talley's Group Ltd",
])
def test_one_donor_is_not_flagged(name):
    assert n.is_joint_name(name) is False, name


@pytest.mark.parametrize("name", [
    "Christopher & Banks", "M & J Ruka", "G & J Barfoot", "Mr L & Mrs D Coombes",
    "Mr Y S & Mrs C C C Lay", "Drury & Alo, Rod & Rebecca", "M and J Patterson", "Christopher and Banks",
    # no word of it is a given name the director register knows: not a couple
    "Bread and Roses Auction", "Te Pati Maori Ikaroa Rawhiti Fundraising and Donations during",
])
def test_an_unjudgeable_shape_abstains(name):
    assert n.is_joint_name(name) is None, name
    assert n.joint_parts(name) == (), name


# ruling 73: the row stays one; these are the people the links join it to (real filed strings, the published donor tables)
@pytest.mark.parametrize("name, parts", [
    ("Craig & Shayne Greenlees", ("Craig Greenlees", "Shayne Greenlees")),
    ("Greenlees, Craig & Shayne", ("Craig Greenlees", "Shayne Greenlees")),
    ("Laurence and Katrina Day", ("Laurence Day", "Katrina Day")),
    ("Dirk and Janet de Lu", ("Dirk de Lu", "Janet de Lu")),
    ("Stephen B & Virginia J Fisher", ("Stephen B Fisher", "Virginia J Fisher")),
    ("Douglas, Jeffrey Graeme & Christine Elizabeth", ("Jeffrey Graeme Douglas", "Christine Elizabeth Douglas")),
    ("Stewart Menzies and Megan Jean Harrison", ("Stewart Menzies", "Megan Jean Harrison")),
    ("Suzy Amis Cameron and James Cameron", ("Suzy Amis Cameron", "James Cameron")),
    ("Kiri Tamihere-Waititi and Rawiri Waititi", ("Kiri Tamihere-Waititi", "Rawiri Waititi")),
    ("Thompson, Peter & Grooton, Eddie", ("Peter Thompson", "Eddie Grooton")),
    ("Sir Brendan and Lady Jo Lindsay", ("Brendan Lindsay", "Jo Lindsay")),
])
def test_a_joint_name_names_each_person(name, parts):
    assert n.joint_parts(name) == parts, name


@pytest.mark.parametrize("name", [
    "Mr & Mrs McCabe", "Dr & Mrs GMO Becroft",          # joint, and nobody named by a given name
    "Christopher & Banks Limited", "Rail & Maritime Transport Union", "Terry Budgen and Forest Loaders Ltd",
    "West Reeve Family Trust via Eldon Reeve & Hilary West", "Phillip Mills Family Trust, Phillip and Jackie Mills",
    "Smith & Sons Limited", "John Key",
])
def test_no_person_is_cut_out_of_an_organisation_or_a_title(name):
    assert n.joint_parts(name) == (), name


def test_crown_bodies_courts_and_iwi_are_organisations_and_an_office_is_an_office():
    from keys import names as kn
    for n in ("WAITANGI TRIBUNAL", "Ngāi Tahu", "Te Rūnanga o Ngāti Awa", "Oranga Tamariki", "MINISTRY OF JUSTICE", "High Court"):
        assert kn.name_kind(n) == "organisation", n
    for n in ("Margaret Court", "Tau Henare", "Ngaire Smith", "NIGEL PETER MCGLONE (Police Officer of Tauranga)"):
        assert kn.name_kind(n) == "person", n
    for n in ("Minister of Health", "THE ATTORNEY-GENERAL", "Commissioner of Inland Revenue", "Principal Family Court Judge"):
        assert kn.is_office(n), n
    assert not kn.is_office("Ministry of Health") and not kn.is_office("Ian Minister")


def test_an_office_before_a_name_is_a_title_and_a_person_before_a_body_is_the_person():
    from keys import names as kn
    for n in ("Prime Minister Charlot Salwai", "Governor-General Dame Cindy Kiro"):
        assert not kn.is_office(n), n
    for n in ("Prime Minister", "Prime Minister of Niue", "Governor-General", "Solicitor-General", "Minister for Women"):
        assert kn.is_office(n), n
    assert kn.name_kind("Gaye Searancke, Public Service Commission") == "person"


def test_the_crown_bodies_the_rebuild_still_filed_as_people_are_organisations():
    for x in ("Te Puni Kōkiri", "Serious Fraud Office", "New Zealand Defence Force", "Parliamentary Service", "Civil Defence"):
        assert n.name_kind(x) == "organisation", x
    assert n.name_kind("William Young") == "person"


def test_a_person_sign_is_a_known_given_name_first_and_never_te():
    assert n.person_sign("Hon David Parker") and n.person_sign("Christopher Stevenson – Partner")
    assert not n.person_sign("Family Violence") and not n.person_sign("Te Puna Ora o Mataatua") and not n.person_sign("RNZ")


def test_the_honourable_and_a_judges_title_come_off_and_a_bare_justice_stays():
    assert n.person_name("The Honourable Justice Geoffrey John Venning").full == "Geoffrey John Venning"
    assert n.strip_honorifics("The Rt Hon Dame Helen Winkelmann") == "Helen Winkelmann"
    assert n.strip_honorifics("Hon Justice Venning") == "Justice Venning"      # one word left: a surname alone is no name
    assert n.strip_honorifics("Justice Venning") == "Justice Venning"
    assert n.strip_honorifics("Justice Hone Smith") == "Justice Hone Smith"    # Justice is a given name too
    assert n.strip_honorifics("Theo Hon Smith") == "Theo Hon Smith"


def test_a_bare_post_nominal_comes_off_in_capitals_and_kc_stays():
    assert n.person_key("Robert Smellie QC") == n.person_key("Robert Smellie")
    assert n.strip_honorifics("Jane Smith QSM JP") == "Jane Smith"
    assert n.strip_honorifics("Ram KC") == "Ram KC"                            # a Nepali surname
    assert n.strip_honorifics("Anna Jp") == "Anna Jp"
    assert n.strip_honorifics("Smith QC") == "Smith QC"


def test_the_crown_is_an_office():
    for x in ("The Crown", "Crown", "Her Majesty the Queen", "The King"):
        assert n.is_office(x), x
    for x in ("Crown Worldwide", "King", "Queen Smith", "Martin Crown"):
        assert not n.is_office(x), x
