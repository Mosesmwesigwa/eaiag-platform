"""Sectors, countries and the local keyword classifier.

Classification runs locally and costs nothing, so every collected item is
tagged before any paid AI call is considered.
"""

from __future__ import annotations

import re

# key -> (label, keywords). Keywords are matched as whole words, case-insensitive.
SECTORS: dict[str, tuple[str, list[str]]] = {
    "business": ("Business and finance", ["bank", "banking", "finance", "earnings", "profit", "revenue", "stock exchange", "listing", "merger", "acquisition", "sme", "trade finance", "central bank", "inflation", "currency"]),
    "invest": ("Investment", ["investment", "investor", "fund", "equity", "private equity", "venture capital", "bond", "ipo", "pipeline", "capital raise", "investment promotion"]),
    "transport": ("Transport and logistics", ["port", "railway", "rail", "airport", "airline", "logistics", "shipping", "corridor", "road", "highway", "freight", "cold chain", "trucking"]),
    "realestate": ("Real estate", ["real estate", "property", "housing", "mixed-use", "office space", "developer", "construction", "residential", "commercial property"]),
    "farming": ("Farming and agribusiness", ["agriculture", "agribusiness", "farm", "farmers", "crop", "harvest", "cocoa", "coffee", "tea", "horticulture", "livestock", "fertiliser", "fertilizer", "irrigation"]),
    "land": ("Land", ["land", "land lease", "land title", "land rights", "titling", "tenure", "acreage"]),
    "carbon": ("Carbon trade", ["carbon", "carbon credit", "carbon credits", "offset", "offsets", "emissions trading", "registry", "redd"]),
    "tech": ("Technology and AI", ["technology", "tech", "artificial intelligence", "ai", "fintech", "startup", "start-up", "data centre", "data center", "software", "digital", "telecom", "broadband"]),
    "minerals": ("Minerals and mining", ["mining", "mine", "minerals", "copper", "cobalt", "lithium", "gold", "graphite", "nickel", "refinery", "critical minerals"]),
    "oil": ("Oil and gas", ["oil", "gas", "lng", "petroleum", "pipeline project", "upstream", "refining", "crude"]),
    "energy": ("Energy and power", ["energy", "power", "electricity", "solar", "wind", "hydro", "geothermal", "mini-grid", "grid", "renewable", "battery", "hydrogen"]),
    "tourism": ("Tourism and virtual tourism", ["tourism", "tourist", "travel", "hotel", "safari", "hospitality", "virtual tour", "virtual tourism"]),
    "arts": ("Arts and virtual arts", ["art", "arts", "artist", "artists", "gallery", "exhibition", "digital art", "music", "film", "virtual art"]),
    "environment": ("Environment and climate", ["environment", "climate", "conservation", "biodiversity", "restoration", "adaptation", "watershed", "pollution", "forest"]),
    "manufacturing": ("Manufacturing", ["manufacturing", "factory", "industrial park", "textile", "assembly plant", "processing plant", "special economic zone"]),
    "health": ("Health", ["health", "hospital", "pharmaceutical", "pharma", "medical", "vaccine", "clinic", "healthcare"]),
    "education": ("Education and skills", ["education", "university", "scholarship", "skills", "training", "school", "research"]),
    "sports": ("Sports business", ["sport", "sports", "stadium", "football", "athletics", "basketball", "league", "academy"]),
    "culture": ("Culture and heritage", ["culture", "cultural", "heritage", "festival", "museum", "tradition", "craft"]),
}

# Sectors whose stories always need specialist sign-off before approval.
SPECIALIST_SECTORS = {"land", "carbon"}
# Words that put a brief in front of a specialist before approval. Matching is whole-word and
# case-insensitive, so inflections are listed explicitly. Cast wide: a false alarm costs an
# editor a minute, a missed allegation can cost a defamation claim.
SPECIALIST_KEYWORDS = [
    # Allegations, investigations and legal action
    "allegation", "allegations", "alleged", "allegedly", "accused", "accuses", "accusation", "accusations",
    "fraud", "fraudulent", "corruption", "corrupt", "bribe", "bribes", "bribery", "embezzlement", "embezzled",
    "money laundering", "laundering", "kickback", "kickbacks", "misappropriation", "misappropriated",
    "sanction", "sanctions", "sanctioned", "blacklisted", "asset freeze", "assets frozen",
    "trafficking", "trafficked", "smuggling", "smuggled", "illicit", "illegal mining", "conflict minerals",
    "probe", "probes", "probed", "investigation", "investigations", "under investigation", "raid", "raids", "raided",
    "anti-corruption", "anti-fraud", "anti-money laundering",
    "indicted", "indictment", "arrested", "arrest", "prosecuted", "prosecution", "convicted", "conviction",
    "charged with", "lawsuit", "lawsuits", "sued", "suing", "litigation", "dispute", "disputes", "court case",
    "scandal", "whistleblower", "whistle-blower",
    # Investment promotions
    "investment promotion", "guaranteed return", "guaranteed returns", "risk-free", "double your money",
    # Land rights
    "evicted", "eviction", "evictions", "land grab", "land grabbing", "displaced", "displacement",
]

REGIONS = ["East Africa", "West Africa", "Central Africa", "Southern Africa", "North Africa", "Worldwide to Africa"]

COUNTRIES: dict[str, str] = {
    # East Africa
    "Kenya": "East Africa", "Uganda": "East Africa", "Rwanda": "East Africa", "Tanzania": "East Africa", "Burundi": "East Africa",
    "South Sudan": "East Africa", "Ethiopia": "East Africa", "Somalia": "East Africa", "Djibouti": "East Africa", "Eritrea": "East Africa",
    # West Africa
    "Nigeria": "West Africa", "Ghana": "West Africa", "Senegal": "West Africa", "Côte d'Ivoire": "West Africa", "Ivory Coast": "West Africa",
    "Benin": "West Africa", "Togo": "West Africa", "Mali": "West Africa", "Burkina Faso": "West Africa", "Niger": "West Africa",
    "Guinea": "West Africa", "Sierra Leone": "West Africa", "Liberia": "West Africa", "Gambia": "West Africa", "Cabo Verde": "West Africa",
    "Mauritania": "West Africa", "Guinea-Bissau": "West Africa",
    # Central Africa
    "DR Congo": "Central Africa", "Democratic Republic of the Congo": "Central Africa", "Cameroon": "Central Africa", "Gabon": "Central Africa",
    "Chad": "Central Africa", "Central African Republic": "Central Africa", "Equatorial Guinea": "Central Africa", "Republic of the Congo": "Central Africa",
    # Southern Africa
    "South Africa": "Southern Africa", "Zambia": "Southern Africa", "Zimbabwe": "Southern Africa", "Mozambique": "Southern Africa",
    "Malawi": "Southern Africa", "Botswana": "Southern Africa", "Namibia": "Southern Africa", "Angola": "Southern Africa",
    "Lesotho": "Southern Africa", "Eswatini": "Southern Africa", "Madagascar": "Southern Africa", "Mauritius": "Southern Africa",
    # North Africa
    "Egypt": "North Africa", "Morocco": "North Africa", "Algeria": "North Africa", "Tunisia": "North Africa", "Libya": "North Africa", "Sudan": "North Africa",
}

ALIASES = {"Ivory Coast": "Côte d'Ivoire", "Democratic Republic of the Congo": "DR Congo", "DRC": "DR Congo"}

COUNTRIES.update({"Comoros": "East Africa", "Seychelles": "East Africa",
                  "São Tomé and Príncipe": "Central Africa"})
ALIASES.update({"Cape Verde": "Cabo Verde", "Sao Tome and Principe": "São Tomé and Príncipe",
                "Côte d’Ivoire": "Côte d'Ivoire", "RD Congo": "DR Congo"})
# Cities and demonyms are hints for editors, never evidence of eligibility.
for country, names in {
    "Kenya": "Kenyan|Kenyans|Nairobi|Mombasa|Kisumu",
    "Uganda": "Ugandan|Ugandans|Kampala|Entebbe|Jinja|Ouganda",
    "Rwanda": "Rwandan|Rwandans|Kigali", "Tanzania": "Tanzanian|Dar es Salaam|Zanzibar|Tanzanie",
    "Nigeria": "Nigerian|Nigerians|Lagos|Abuja|Nigéria", "Ghana": "Ghanaian|Accra|Kumasi",
    "South Africa": "South African|Johannesburg|Cape Town|Durban|Afrique du Sud|África do Sul",
    "Ethiopia": "Ethiopian|Addis Ababa", "Senegal": "Senegalese|Dakar|Sénégal",
    "Egypt": "Egyptian|Cairo|Égypte", "Morocco": "Moroccan|Casablanca|Maroc",
    "DR Congo": "Kinshasa|Lubumbashi", "Zambia": "Zambian|Lusaka",
    "Angola": "Angolan|Luanda", "Mozambique": "Mozambican|Maputo|Moçambique",
    "Côte d'Ivoire": "Abidjan|Ivorian", "Cameroon": "Cameroonian|Douala|Cameroun",
    "Zimbabwe": "Zimbabwean|Harare", "Tunisia": "Tunisian|Tunis",
}.items():
    ALIASES.update(dict.fromkeys(names.split("|"), country))

for sector, terms in {
    "transport": "transport|transportation|logistique|transporte|reli|warehousing|logística|trade corridor|container|containers|aviation|maritime|bus rapid transit|SGR",
    "invest": "investissement|investissements|investimento|uwekezaji|financing",
    "business": "trade|commerce|biashara|comércio|banks|central banks|interest rate|interest rates|monetary policy|economy|"
                "economic growth|GDP|tariff|tariffs|export|exports|import|imports|stock market|stock markets|e-commerce|"
                "merger|mergers|acquisitions|antitrust|exchange rate|exchange rates|currencies|payments|stablecoin|stablecoins",
    "minerals": "mines|mineração|madini", "oil": "pétrole|petróleo|offshore gas",
    "realestate": "immobilier|habitação|nyumba", "sports": "sponsorship|broadcast rights",
    "farming": "agricultura|kilimo", "energy": "énergie|energia|nishati",
}.items():
    SECTORS[sector][1].extend(terms.split("|"))

STAGES = ["announced", "financing", "tender_open", "closed"]
STAGE_LABELS = {"announced": "Announced", "financing": "Financing confirmed", "tender_open": "Tender open", "closed": "Closed or awarded", "": "News"}

LABELS = {
    "reported": ("Reported", "Summarised from a published source, attributed and linked. EAIAG has checked the summary against the source but has not confirmed the facts with the author."),
    "contributor": ("Registered contributor", "Written by a contributor whose identity EAIAG has verified and who has accepted terms that make them responsible for the accuracy of their submissions."),
    "company": ("Company or sponsored", "Supplied by a company or advertiser about its own business, and shown as such."),
}

OPPORTUNITY_WORDS = ["tender", "request for proposals", "rfp", "expression of interest", "call for", "prequalification", "deadline", "applications close", "bids close", "procurement", "invitation to bid", "grant", "scholarship", "open call"]


def _pattern(words: list[str]) -> re.Pattern[str]:
    escaped = sorted((re.escape(w) for w in words), key=len, reverse=True)
    return re.compile(r"(?<![\w-])(" + "|".join(escaped) + r")(?![\w-])", re.IGNORECASE)


_SECTOR_PATTERNS = {key: _pattern(words) for key, (_, words) in SECTORS.items()}
_COUNTRY_PATTERN = _pattern(list(COUNTRIES) + list(ALIASES))
_SPECIALIST_PATTERN = _pattern(SPECIALIST_KEYWORDS)
_OPPORTUNITY_PATTERN = _pattern(OPPORTUNITY_WORDS)


def sector_label(key: str) -> str:
    return SECTORS[key][0] if key in SECTORS else key


def classify_sectors(text: str, limit: int = 3) -> list[str]:
    """Return up to `limit` sector keys, strongest match first."""
    scores = {key: len(p.findall(text)) for key, p in _SECTOR_PATTERNS.items()}
    ranked = sorted((k for k, v in scores.items() if v), key=lambda k: -scores[k])
    return ranked[:limit]


def find_countries(text: str) -> list[str]:
    found: list[str] = []
    text = re.sub(r"Papua New Guinea|New Guinea|Guinea pig[s]?", "", text, flags=re.I)
    for match in _COUNTRY_PATTERN.finditer(text):
        name = match.group(0)
        canonical = next((c for c in list(COUNTRIES) + list(ALIASES) if c.lower() == name.lower()), name)
        canonical = ALIASES.get(canonical, canonical)
        if canonical not in found:
            found.append(canonical)
    return found


_AREAS = {
    "East Africa": ["EAC", "IGAD", "Horn of Africa", "East Africa", "East African", "Afrique de l’Est"],
    "West Africa": ["ECOWAS", "CEDEAO", "West Africa", "West African", "Afrique de l’Ouest"],
    "Southern Africa": ["SADC", "Southern Africa"],
    "Central Africa": ["ECCAS", "CEEAC", "Central Africa"],
    "North Africa": ["North Africa", "North African", "Maghreb"],
    "Africa": ["COMESA", "AfCFTA", "ZLECAf", "Afreximbank", "AfDB", "African Union", "Union africaine",
               "African Development Bank", "Pan-African", "Africa-wide", "Africa50", "Afrexim",
               "Smart Africa", "Africa Finance Corporation", "Africa CDC"],
}
_AREA_PATTERNS = {area: _pattern(names) for area, names in _AREAS.items()}
REGIONS.append("Africa")
GLOBAL = "Global Markets"
REGIONS.append(GLOBAL)

# "Africa" or "African" on its own is weak: it counts only as the subject of a business story
# ("in Africa", "Africa's", "African banks"), never in names such as African swine fever.
_NOT_PLACES = re.compile(
    r"African (?:swine fever|horse sickness|American|Americans|violet|violets|grey parrot|"
    r"clawed frog|elephant|lion|wild dog|penguin|catfish|mahogany|daisy|tulip)s?|Afro-?American",
    re.IGNORECASE)
_AFRICA_SUBJECT = re.compile(
    r"(?<![\w-])(?:(?:in|across|into|for|to|from|throughout|within|on)\s+Africa|Africa['’]s|Afrique|África|Afrika"
    r"|Africa\s+(?:summit|forum|fund|week|trade|investment|market|markets|growth|strategy|deal|deals|expansion)"
    r"|(?:Pan-|Sub-Saharan\s+)Africa"
    r"|Africans?\s+(?:bank|banks|banking|market|markets|economy|economies|countries|nations|firms|companies|startups?"
    r"|investors?|governments?|leaders|ministers|businesses|exporters|importers|manufacturers|farmers|airlines?"
    r"|ports?|trade|stock|stocks|bonds?|currencies|currency|fintechs?|lenders?|insurers?|miners?|producers?"
    r"|central banks?|sovereign|debt|cities|consumers|entrepreneurs|creatives|tourism|football|clubs?|leagues?|continent))"
    r"(?![\w-])", re.IGNORECASE)

# World stories with no Africa link go to Global Markets only when they move markets
# that African businesses trade in. Anything else is skipped.
GLOBAL_SIGNALS = [
    "central bank", "interest rate", "interest rates", "rate cut", "rate hike", "inflation", "Federal Reserve", "Fed",
    "ECB", "Bank of England", "People's Bank of China", "IMF", "World Bank", "WTO", "G20", "G7", "BRICS", "OPEC",
    "oil price", "oil prices", "Brent", "crude", "gold price", "copper", "cobalt", "lithium", "cocoa", "coffee prices",
    "commodity", "commodities", "tariff", "tariffs", "trade war", "sanctions", "shipping rates", "freight rates",
    "Suez", "Red Sea", "supply chain", "emerging markets", "frontier markets", "sovereign debt", "bond yields",
    "eurobond", "dollar", "currency", "exchange rate", "recession", "GDP", "stock market", "stock markets",
    "carbon price", "carbon market", "carbon markets", "COP", "climate finance", "remittances", "foreign direct investment",
    "FDI", "venture capital", "private equity", "sovereign wealth fund", "development finance", "critical minerals",
    "semiconductor", "AI chips", "data centre", "data center",
    # World business news leads (owner, Dec 2026): trade, money, commodities, technology and company news
    "global economy", "world economy", "economic growth", "monetary policy", "financial stability", "digital euro",
    "stablecoin", "stablecoins", "digital currency", "cross-border payments", "trade deal", "trade agreement", "trade policy",
    "world trade", "global trade", "exports", "imports", "import duties", "export controls", "supply chains", "shipping",
    "wheat", "fertiliser", "fertilizer", "food prices", "natural gas", "LNG", "critical raw materials", "e-commerce",
    "artificial intelligence", "electric vehicles", "merger", "acquisition", "antitrust",
]


def africa_region(text: str) -> str | None:
    """The African region a story is about, or None. Bare "Africa" counts only as a business subject."""
    countries = find_countries(text)
    if countries:
        return COUNTRIES[countries[0]]
    for area, pattern in _AREA_PATTERNS.items():
        if pattern.search(text):
            return area
    if _AFRICA_SUBJECT.search(_NOT_PLACES.sub("", text)):
        return "Africa"
    if re.search(r"\bCAF\b", text) and re.search(r"football|champions league|AFCON", text, re.I):
        return "Africa"
    return None


def is_global_market(text: str) -> bool:
    """True when a story with no Africa link still moves markets African businesses trade in."""
    return bool(_GLOBAL_PATTERN.search(text) or _GLOBAL_ACRONYMS.search(text))


def market_signals(text: str) -> int:
    """How many different world-market topics a story touches, used to rank world stories."""
    return len({m.lower() for m in _GLOBAL_PATTERN.findall(text)} | set(_GLOBAL_ACRONYMS.findall(text)))


def region_for(countries: list[str], text: str = "") -> str:
    regions = [COUNTRIES[c] for c in countries if c in COUNTRIES]
    return regions[0] if regions else (africa_region(text) or GLOBAL)


def needs_specialist(sectors: list[str], text: str) -> bool:
    return bool(SPECIALIST_SECTORS.intersection(sectors)) or bool(_SPECIALIST_PATTERN.search(text))


_CASE_SENSITIVE = {"Fed", "COP", "GDP", "FDI", "IMF", "ECB", "WTO", "OPEC", "BRICS", "Brent"}
_GLOBAL_PATTERN = _pattern([w for w in GLOBAL_SIGNALS if w not in _CASE_SENSITIVE])
_GLOBAL_ACRONYMS = re.compile(r"(?<![\w-])(" + "|".join(sorted(_CASE_SENSITIVE, key=len, reverse=True)) + r")(?:\d+)?(?![\w-])")


def is_opportunity(text: str) -> bool:
    return bool(_OPPORTUNITY_PATTERN.search(text))
