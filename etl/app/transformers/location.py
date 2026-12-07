"""Location, region, and ISO-3166-1 alpha-2 country normalization."""

from __future__ import annotations

import re

from app.transformers.text import clean_text

_COUNTRY_ALIASES: dict[str, tuple[str, str]] = {
    "us": ("US", "United States"),
    "usa": ("US", "United States"),
    "u.s.": ("US", "United States"),
    "u.s.a.": ("US", "United States"),
    "united states": ("US", "United States"),
    "united states of america": ("US", "United States"),
    "in": ("IN", "India"),
    "india": ("IN", "India"),
    "gb": ("GB", "United Kingdom"),
    "uk": ("GB", "United Kingdom"),
    "u.k.": ("GB", "United Kingdom"),
    "united kingdom": ("GB", "United Kingdom"),
    "great britain": ("GB", "United Kingdom"),
    "england": ("GB", "United Kingdom"),
    "de": ("DE", "Germany"),
    "germany": ("DE", "Germany"),
    "deutschland": ("DE", "Germany"),
    "ca": ("CA", "Canada"),
    "canada": ("CA", "Canada"),
    "au": ("AU", "Australia"),
    "australia": ("AU", "Australia"),
    "nl": ("NL", "Netherlands"),
    "netherlands": ("NL", "Netherlands"),
    "the netherlands": ("NL", "Netherlands"),
    "sg": ("SG", "Singapore"),
    "singapore": ("SG", "Singapore"),
    "fr": ("FR", "France"),
    "france": ("FR", "France"),
    "ie": ("IE", "Ireland"),
    "ireland": ("IE", "Ireland"),
    "es": ("ES", "Spain"),
    "spain": ("ES", "Spain"),
    "br": ("BR", "Brazil"),
    "brazil": ("BR", "Brazil"),
    "jp": ("JP", "Japan"),
    "japan": ("JP", "Japan"),
    "pl": ("PL", "Poland"),
    "poland": ("PL", "Poland"),
    "se": ("SE", "Sweden"),
    "sweden": ("SE", "Sweden"),
    "ch": ("CH", "Switzerland"),
    "switzerland": ("CH", "Switzerland"),
    "il": ("IL", "Israel"),
    "israel": ("IL", "Israel"),
    "pt": ("PT", "Portugal"),
    "portugal": ("PT", "Portugal"),
    "mx": ("MX", "Mexico"),
    "mexico": ("MX", "Mexico"),
    "nz": ("NZ", "New Zealand"),
    "new zealand": ("NZ", "New Zealand"),
    "cr": ("CR", "Costa Rica"),
    "costa rica": ("CR", "Costa Rica"),
    "kr": ("KR", "South Korea"),
    "south korea": ("KR", "South Korea"),
    "republic of korea": ("KR", "South Korea"),
    "schweiz": ("CH", "Switzerland"),
    "suisse": ("CH", "Switzerland"),
    "nederland": ("NL", "Netherlands"),
    "holland": ("NL", "Netherlands"),
    "belgium": ("BE", "Belgium"),
    "belgien": ("BE", "Belgium"),
    "belgië": ("BE", "Belgium"),
    "belgique": ("BE", "Belgium"),
    "austria": ("AT", "Austria"),
    "österreich": ("AT", "Austria"),
    "denmark": ("DK", "Denmark"),
    "danmark": ("DK", "Denmark"),
    "norway": ("NO", "Norway"),
    "finland": ("FI", "Finland"),
    "italy": ("IT", "Italy"),
    "italia": ("IT", "Italy"),
    "romania": ("RO", "Romania"),
    "serbia": ("RS", "Serbia"),
    "taiwan": ("TW", "Taiwan"),
    "china": ("CN", "China"),
    "qatar": ("QA", "Qatar"),
    "philippines": ("PH", "Philippines"),
    "kuwait": ("KW", "Kuwait"),
    "luxembourg": ("LU", "Luxembourg"),
    "czech republic": ("CZ", "Czech Republic"),
    "czechia": ("CZ", "Czech Republic"),
    "hungary": ("HU", "Hungary"),
    "greece": ("GR", "Greece"),
    "turkey": ("TR", "Turkey"),
    "türkiye": ("TR", "Turkey"),
    "uae": ("AE", "United Arab Emirates"),
    "united arab emirates": ("AE", "United Arab Emirates"),
    "argentina": ("AR", "Argentina"),
    "colombia": ("CO", "Colombia"),
    "chile": ("CL", "Chile"),
    "south africa": ("ZA", "South Africa"),
    "nigeria": ("NG", "Nigeria"),
    "egypt": ("EG", "Egypt"),
    "kenya": ("KE", "Kenya"),
    "hong kong": ("HK", "Hong Kong"),
    "vietnam": ("VN", "Vietnam"),
    "indonesia": ("ID", "Indonesia"),
    "malaysia": ("MY", "Malaysia"),
    "thailand": ("TH", "Thailand"),
}

# Unambiguous US states (excludes "CA" when ambiguous with Canada unless paired with US context)
_US_STATE_TOKENS: set[str] = {
    "ny",
    "tx",
    "wa",
    "ma",
    "il",
    "co",
    "ga",
    "nc",
    "va",
    "nj",
    "pa",
    "oh",
    "mi",
    "az",
    "ut",
    "or",
    "mn",
    "fl",
    "dc",
    "d.c.",
    "nv",
    "md",
    "tn",
    "wi",
    "california",
    "new york",
    "texas",
    "washington",
    "massachusetts",
    "illinois",
    "colorado",
    "georgia",
    "north carolina",
    "virginia",
    "new jersey",
    "pennsylvania",
    "florida",
    "oregon",
    "arizona",
    "utah",
    "district of columbia",
}

_INDIAN_STATE_TOKENS: set[str] = {
    "karnataka",
    "maharashtra",
    "telangana",
    "tamil nadu",
    "haryana",
    "uttar pradesh",
    "delhi ncr",
    "ncr",
}

_REGION_LABELS: dict[str, str] = {
    "europe": "Europe",
    "emea": "EMEA",
    "eu": "Europe",
    "amer": "Americas",
    "americas": "Americas",
    "latam": "LATAM",
    "north america": "North America",
    "south america": "South America",
    "asia": "Asia",
    "apac": "APAC",
    "africa": "Africa",
    "middle east": "Middle East",
    "worldwide": "Worldwide",
    "global": "Global",
}

_NON_CITY_TOKENS: set[str] = (
    set(_REGION_LABELS.keys())
    | _US_STATE_TOKENS
    | _INDIAN_STATE_TOKENS
    | {
        "anywhere",
        "remote",
        "hybrid",
        "on-site",
        "onsite",
        "in-office",
        "in office",
        "home based",
        "home-based",
        "homeoffice",
        "home office",
        "european timezones",
        "usa timezones",
        "us timezones",
        "uk timezones",
        "timezones",
        "ca",
        "n/a",
        "na",
        "none",
        "location",
        "undisclosed",
        "tbd",
        "flexible",
        "multiple locations",
        "all offices",
    }
)

# Unambiguous major tech hub cities -> (canonical_city, country_code, country_name)
_KNOWN_CITIES: dict[str, tuple[str, str, str]] = {
    "new york": ("New York", "US", "United States"),
    "new york city": ("New York", "US", "United States"),
    "nyc": ("New York", "US", "United States"),
    "brooklyn": ("Brooklyn", "US", "United States"),
    "san francisco": ("San Francisco", "US", "United States"),
    "san francisco bay area": ("San Francisco", "US", "United States"),
    "bay area": ("San Francisco", "US", "United States"),
    "seattle": ("Seattle", "US", "United States"),
    "bellevue": ("Bellevue", "US", "United States"),
    "redmond": ("Redmond", "US", "United States"),
    "austin": ("Austin", "US", "United States"),
    "boston": ("Boston", "US", "United States"),
    "chicago": ("Chicago", "US", "United States"),
    "los angeles": ("Los Angeles", "US", "United States"),
    "san diego": ("San Diego", "US", "United States"),
    "san jose": ("San Jose", "US", "United States"),
    "palo alto": ("Palo Alto", "US", "United States"),
    "menlo park": ("Menlo Park", "US", "United States"),
    "redwood city": ("Redwood City", "US", "United States"),
    "sunnyvale": ("Sunnyvale", "US", "United States"),
    "santa clara": ("Santa Clara", "US", "United States"),
    "cupertino": ("Cupertino", "US", "United States"),
    "mountain view": ("Mountain View", "US", "United States"),
    "denver": ("Denver", "US", "United States"),
    "atlanta": ("Atlanta", "US", "United States"),
    "miami": ("Miami", "US", "United States"),
    "dallas": ("Dallas", "US", "United States"),
    "houston": ("Houston", "US", "United States"),
    "phoenix": ("Phoenix", "US", "United States"),
    "philadelphia": ("Philadelphia", "US", "United States"),
    "salt lake city": ("Salt Lake City", "US", "United States"),
    "raleigh": ("Raleigh", "US", "United States"),
    "washington d.c.": ("Washington, D.C.", "US", "United States"),
    "washington, d.c.": ("Washington, D.C.", "US", "United States"),
    "washington dc": ("Washington, D.C.", "US", "United States"),
    "d.c.": ("Washington, D.C.", "US", "United States"),
    "berlin": ("Berlin", "DE", "Germany"),
    "munich": ("Munich", "DE", "Germany"),
    "münchen": ("Munich", "DE", "Germany"),
    "hamburg": ("Hamburg", "DE", "Germany"),
    "frankfurt": ("Frankfurt", "DE", "Germany"),
    "frankfurt am main": ("Frankfurt", "DE", "Germany"),
    "karlsruhe": ("Karlsruhe", "DE", "Germany"),
    "köln": ("Cologne", "DE", "Germany"),
    "cologne": ("Cologne", "DE", "Germany"),
    "düsseldorf": ("Düsseldorf", "DE", "Germany"),
    "dusseldorf": ("Düsseldorf", "DE", "Germany"),
    "stuttgart": ("Stuttgart", "DE", "Germany"),
    "würzburg": ("Würzburg", "DE", "Germany"),
    "hanover": ("Hanover", "DE", "Germany"),
    "hannover": ("Hannover", "DE", "Germany"),
    "dortmund": ("Dortmund", "DE", "Germany"),
    "essen": ("Essen", "DE", "Germany"),
    "duisburg": ("Duisburg", "DE", "Germany"),
    "mannheim": ("Mannheim", "DE", "Germany"),
    "nürnberg": ("Nuremberg", "DE", "Germany"),
    "nuremberg": ("Nuremberg", "DE", "Germany"),
    "leipzig": ("Leipzig", "DE", "Germany"),
    "dresden": ("Dresden", "DE", "Germany"),
    "bremen": ("Bremen", "DE", "Germany"),
    "erlangen": ("Erlangen", "DE", "Germany"),
    "fürth": ("Fürth", "DE", "Germany"),
    "mülheim an der ruhr": ("Mülheim an der Ruhr", "DE", "Germany"),
    "mülheim": ("Mülheim", "DE", "Germany"),
    "osnabrück": ("Osnabrück", "DE", "Germany"),
    "bonn": ("Bonn", "DE", "Germany"),
    "mainz": ("Mainz", "DE", "Germany"),
    "wiesbaden": ("Wiesbaden", "DE", "Germany"),
    "bielefeld": ("Bielefeld", "DE", "Germany"),
    "bochum": ("Bochum", "DE", "Germany"),
    "augsburg": ("Augsburg", "DE", "Germany"),
    "freiburg": ("Freiburg", "DE", "Germany"),
    "heilbronn": ("Heilbronn", "DE", "Germany"),
    "ulm": ("Ulm", "DE", "Germany"),
    "regensburg": ("Regensburg", "DE", "Germany"),
    "ingolstadt": ("Ingolstadt", "DE", "Germany"),
    "aachen": ("Aachen", "DE", "Germany"),
    "potsdam": ("Potsdam", "DE", "Germany"),
    "london": ("London", "GB", "United Kingdom"),
    "manchester": ("Manchester", "GB", "United Kingdom"),
    "edinburgh": ("Edinburgh", "GB", "United Kingdom"),
    "bristol": ("Bristol", "GB", "United Kingdom"),
    "oxford": ("Oxford", "GB", "United Kingdom"),
    "toronto": ("Toronto", "CA", "Canada"),
    "vancouver": ("Vancouver", "CA", "Canada"),
    "montreal": ("Montreal", "CA", "Canada"),
    "ottawa": ("Ottawa", "CA", "Canada"),
    "bengaluru": ("Bengaluru", "IN", "India"),
    "bangalore": ("Bangalore", "IN", "India"),
    "hyderabad": ("Hyderabad", "IN", "India"),
    "mumbai": ("Mumbai", "IN", "India"),
    "pune": ("Pune", "IN", "India"),
    "chennai": ("Chennai", "IN", "India"),
    "gurugram": ("Gurugram", "IN", "India"),
    "gurgaon": ("Gurgaon", "IN", "India"),
    "noida": ("Noida", "IN", "India"),
    "new delhi": ("New Delhi", "IN", "India"),
    "kolkata": ("Kolkata", "IN", "India"),
    "amsterdam": ("Amsterdam", "NL", "Netherlands"),
    "rotterdam": ("Rotterdam", "NL", "Netherlands"),
    "utrecht": ("Utrecht", "NL", "Netherlands"),
    "eindhoven": ("Eindhoven", "NL", "Netherlands"),
    "the hague": ("The Hague", "NL", "Netherlands"),
    "den haag": ("Den Haag", "NL", "Netherlands"),
    "schiphol": ("Schiphol", "NL", "Netherlands"),
    "'s-hertogenbosch": ("'s-Hertogenbosch", "NL", "Netherlands"),
    "paris": ("Paris", "FR", "France"),
    "lyon": ("Lyon", "FR", "France"),
    "nantes": ("Nantes", "FR", "France"),
    "marseille": ("Marseille", "FR", "France"),
    "bordeaux": ("Bordeaux", "FR", "France"),
    "toulouse": ("Toulouse", "FR", "France"),
    "lille": ("Lille", "FR", "France"),
    "dublin": ("Dublin", "IE", "Ireland"),
    "tokyo": ("Tokyo", "JP", "Japan"),
    "seoul": ("Seoul", "KR", "South Korea"),
    "sydney": ("Sydney", "AU", "Australia"),
    "melbourne": ("Melbourne", "AU", "Australia"),
    "zurich": ("Zurich", "CH", "Switzerland"),
    "zürich": ("Zürich", "CH", "Switzerland"),
    "geneva": ("Geneva", "CH", "Switzerland"),
    "genf": ("Geneva", "CH", "Switzerland"),
    "basel": ("Basel", "CH", "Switzerland"),
    "lausanne": ("Lausanne", "CH", "Switzerland"),
    "bern": ("Bern", "CH", "Switzerland"),
    "zug": ("Zug", "CH", "Switzerland"),
    "winterthur": ("Winterthur", "CH", "Switzerland"),
    "vienna": ("Vienna", "AT", "Austria"),
    "wien": ("Vienna", "AT", "Austria"),
    "graz": ("Graz", "AT", "Austria"),
    "linz": ("Linz", "AT", "Austria"),
    "stockholm": ("Stockholm", "SE", "Sweden"),
    "copenhagen": ("Copenhagen", "DK", "Denmark"),
    "aarhus": ("Aarhus", "DK", "Denmark"),
    "oslo": ("Oslo", "NO", "Norway"),
    "helsinki": ("Helsinki", "FI", "Finland"),
    "brussels": ("Brussels", "BE", "Belgium"),
    "antwerp": ("Antwerp", "BE", "Belgium"),
    "madrid": ("Madrid", "ES", "Spain"),
    "barcelona": ("Barcelona", "ES", "Spain"),
    "milan": ("Milan", "IT", "Italy"),
    "milano": ("Milan", "IT", "Italy"),
    "rome": ("Rome", "IT", "Italy"),
    "warsaw": ("Warsaw", "PL", "Poland"),
    "krakow": ("Krakow", "PL", "Poland"),
    "kraków": ("Krakow", "PL", "Poland"),
    "wroclaw": ("Wroclaw", "PL", "Poland"),
    "prague": ("Prague", "CZ", "Czech Republic"),
    "budapest": ("Budapest", "HU", "Hungary"),
    "bucharest": ("Bucharest", "RO", "Romania"),
    "belgrade": ("Belgrade", "RS", "Serbia"),
    "lisbon": ("Lisbon", "PT", "Portugal"),
    "tel aviv": ("Tel Aviv", "IL", "Israel"),
    "singapore": ("Singapore", "SG", "Singapore"),
    "mexico city": ("Mexico City", "MX", "Mexico"),
    "ciudad de méxico": ("Mexico City", "MX", "Mexico"),
    "são paulo": ("São Paulo", "BR", "Brazil"),
    "sao paulo": ("São Paulo", "BR", "Brazil"),
    "bogota": ("Bogota", "CO", "Colombia"),
    "buenos aires": ("Buenos Aires", "AR", "Argentina"),
    "taipei": ("Taipei", "TW", "Taiwan"),
    "beijing": ("Beijing", "CN", "China"),
    "shanghai": ("Shanghai", "CN", "China"),
    "manila": ("Manila", "PH", "Philippines"),
    "doha": ("Doha", "QA", "Qatar"),
    "kuwait city": ("Kuwait City", "KW", "Kuwait"),
    "dubai": ("Dubai", "AE", "United Arab Emirates"),
}

_MODE_PREFIX_RE = re.compile(
    r"^\s*(?:remote|hybrid|on[\s-]*site|in[\s-]*office|home[\s-]*based|home[\s-]*office)\s*(?:[-–—:,/|]+|\bin\b)\s*",
    re.IGNORECASE,
)
_MODE_EDGE_RE = re.compile(
    r"^(?:remote|hybrid|on[\s-]*site|in[\s-]*office|home[\s-]*based|home[\s-]*office)\s+|"
    r"\s*(?:[-–—]+\s*)?(?:remote|hybrid|hq|office)\s*$",
    re.IGNORECASE,
)
_PAREN_MODE_RE = re.compile(
    r"\((?:remote|hybrid|on[\s-]*site|in[\s-]*office|home[\s-]*based|home[\s-]*office|wfh)\)",
    re.IGNORECASE,
)


def _strip_edge_modes(token: str) -> str:
    prev = None
    cur = token.strip()
    while prev != cur:
        prev = cur
        cur = _MODE_EDGE_RE.sub("", cur).strip()
        # Strip outer parentheses around a single remaining sub-token like "(U.S.)" -> "U.S."
        if len(cur) >= 3 and cur.startswith("(") and cur.endswith(")"):
            cur = cur[1:-1].strip()
    return cur


def _split_tokens(raw: str) -> list[str]:
    cleaned = _PAREN_MODE_RE.sub("", raw)
    stripped = _MODE_PREFIX_RE.sub("", cleaned).strip()
    # Split on commas, slashes, pipes, or spaced dashes ("India - Bengaluru", "Remote — US")
    parts: list[str] = []
    for raw_part in re.split(r"[,/|]+|\s+[-–—]\s+", stripped):
        part = _strip_edge_modes(raw_part)
        if not part:
            continue
        parts.append(part)
        # Also expose trailing country word in space-separated pairs like "Tokyo Japan" or "Remote Switzerland"
        words = part.split()
        if len(words) == 2 and part.lower() not in _KNOWN_CITIES and part.lower() not in _COUNTRY_ALIASES:
            if words[1].lower() in _COUNTRY_ALIASES:
                parts.extend([words[0], words[1]])
            elif words[0].lower() in _COUNTRY_ALIASES and words[1].lower() in {"remote", "hybrid", "hq", "office"}:
                parts.append(words[0])
    return parts


def _normalize_single_branch(
    raw_branch: str | None,
    country_hint: str | None = None,
    city_hint: str | None = None,
) -> dict[str, str | None]:
    cleaned_raw = clean_text(raw_branch)
    cleaned_city = clean_text(city_hint)
    if cleaned_city and cleaned_city.lower() in _NON_CITY_TOKENS:
        cleaned_city = None

    country_code = "XX"
    country_name = "Unknown / Global"
    region: str | None = None

    # 1. Extract known city first (prevents "San Francisco, CA" from mis-resolving "CA" as Canada)
    if cleaned_city is None and cleaned_raw:
        for token in _split_tokens(cleaned_raw):
            low = token.lower()
            if low in _KNOWN_CITIES:
                known_city, known_cc, known_cn = _KNOWN_CITIES[low]
                cleaned_city = known_city
                country_code = known_cc
                country_name = known_cn
                break

    # 2. Resolve country from explicit hint or raw tokens (right-to-left so trailing country wins)
    for candidate in (country_hint, cleaned_raw):
        if not candidate:
            continue
        tokens = _split_tokens(candidate)
        for idx, token in enumerate(reversed(tokens)):
            low = token.lower()
            # Guard against treating US state "CA" after a known US city as Canada
            if low == "ca" and country_code == "US":
                continue
            if low in _COUNTRY_ALIASES:
                country_code, country_name = _COUNTRY_ALIASES[low]
                break
            if low in _US_STATE_TOKENS and country_code == "XX":
                country_code, country_name = ("US", "United States")
                break
            if low in _INDIAN_STATE_TOKENS and country_code == "XX":
                country_code, country_name = ("IN", "India")
                break
        if country_code != "XX":
            break

    # 3. Extract region from tokens (never treat regions as cities)
    if cleaned_raw:
        for token in _split_tokens(cleaned_raw):
            low = token.lower()
            if low in _REGION_LABELS and region is None:
                region = _REGION_LABELS[low]

    # 4. City fallback for comma-separated structured strings like "Austin, TX"
    if cleaned_city is None and cleaned_raw:
        for token in _split_tokens(cleaned_raw):
            low = token.lower()
            if low in _NON_CITY_TOKENS or low in _COUNTRY_ALIASES or "timezone" in low:
                continue
            if "," in cleaned_raw:
                cleaned_city = token
                break
    elif cleaned_city and country_code == "XX":
        known = _KNOWN_CITIES.get(cleaned_city.lower())
        if known:
            cleaned_city, country_code, country_name = known

    return {
        "raw_location": cleaned_raw,
        "country_code": country_code,
        "country_name": country_name,
        "city": cleaned_city,
        "region": region,
    }


_MULTI_BRANCH_SPLIT_RE = re.compile(r"\s*[;|]+\s*|(?<!,)\s+\bor\b\s+", re.IGNORECASE)


def normalize_location(
    raw_location: str | None,
    country_hint: str | None = None,
    city_hint: str | None = None,
) -> dict[str, str | None]:
    """Normalize location text (including multi-office strings) without guessing countries."""
    cleaned_raw = clean_text(raw_location)
    if not cleaned_raw or not _MULTI_BRANCH_SPLIT_RE.search(cleaned_raw):
        return _normalize_single_branch(cleaned_raw, country_hint=country_hint, city_hint=city_hint)

    branches = [b.strip() for b in _MULTI_BRANCH_SPLIT_RE.split(cleaned_raw) if b.strip()]
    resolved = [
        _normalize_single_branch(b, country_hint=country_hint, city_hint=city_hint)
        for b in branches
    ]
    concrete_countries = {r["country_code"] for r in resolved if r["country_code"] != "XX"}
    first_region = next((r["region"] for r in resolved if r["region"]), None)

    if len(concrete_countries) == 1:
        winner = next(r for r in resolved if r["country_code"] != "XX")
        return {
            "raw_location": cleaned_raw,
            "country_code": winner["country_code"],
            "country_name": winner["country_name"],
            "city": winner["city"],
            "region": winner["region"] or first_region,
        }

    # Multiple different countries or all XX: do not guess a single country
    return {
        "raw_location": cleaned_raw,
        "country_code": "XX",
        "country_name": "Unknown / Global",
        "city": None,
        "region": first_region,
    }
