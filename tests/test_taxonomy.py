from eaiag import taxonomy


def test_classify_sectors_and_countries():
    text = "Solar mini-grid developers in Nigeria and Ghana can bid; bids close in March"
    assert taxonomy.classify_sectors(text)[0] == "energy"
    assert taxonomy.find_countries(text) == ["Nigeria", "Ghana"]
    assert taxonomy.region_for(["Nigeria"]) == "West Africa"
    assert taxonomy.is_opportunity(text)


def test_aliases_and_worldwide():
    assert taxonomy.find_countries("Ivory Coast and the DRC") == ["Côte d'Ivoire", "DR Congo"]
    assert taxonomy.region_for([]) == "Worldwide to Africa"


def test_specialist_rules():
    assert taxonomy.needs_specialist(["land"], "a lease")
    assert taxonomy.needs_specialist(["business"], "an alleged fraud")
    assert not taxonomy.needs_specialist(["energy"], "new solar plant")


def test_specialist_catches_sanctions_and_investigations():
    flagged = [
        "EU sanctions head of Rwanda's mines board",
        "Gold smuggling ring uncovered at border post",
        "Regulator opens probe into port tender",
        "Former minister indicted over road contract",
        "Wildlife trafficking case reaches court",
        "Anti-corruption agency raids ministry offices",
        "Bank accused of money laundering",
        "Telecom firm sued by shareholders",
        "Fund promises guaranteed returns of 30%",
        "Farmers displaced by plantation expansion",
    ]
    for headline in flagged:
        assert taxonomy.needs_specialist(["business"], headline), headline
    for headline in ["Solar plant reaches financial close", "Charging stations planned along the corridor",
                     "Coffee exports rise in November"]:
        assert not taxonomy.needs_specialist(["energy"], headline), headline


def test_all_requested_sectors_present():
    for key in ["minerals", "oil", "energy", "tourism", "arts", "environment", "sports", "culture", "carbon", "land"]:
        assert key in taxonomy.SECTORS
