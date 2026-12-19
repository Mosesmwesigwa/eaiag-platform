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


def test_all_requested_sectors_present():
    for key in ["minerals", "oil", "energy", "tourism", "arts", "environment", "sports", "culture", "carbon", "land"]:
        assert key in taxonomy.SECTORS
