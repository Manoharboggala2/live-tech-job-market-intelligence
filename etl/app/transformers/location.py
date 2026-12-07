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
        "european timezones",
        "usa timezones",
        "us timezones",
        "uk timezones",
        "timezones",
        "ca",
    }
)

# Unambiguous major tech hub cities -> (canonical_city, country_code, country_name)
_KNOWN_CITIES: dict[str, tuple[str, str, str]] = {
    "new york": ("New York", "US", "United States"),
    "new york city": ("New York", "US", "United States"),
    "nyc": ("New York", "US", "United States"),
    "san francisco": ("San Francisco", "US", "United States"),
    "seattle": ("Seattle", "US", "United States"),
    "austin": ("Austin", "US", "United States"),
    "boston": ("Boston", "US", "United States"),
    "chicago": ("Chicago", "US", "United States"),
    "los angeles": ("Los Angeles", "US", "United States"),
    "san jose": ("San Jose", "US", "United States"),
    "palo alto": ("Palo Alto", "US", "United States"),
    "mountain view": ("Mountain View", "US", "United States"),
    "denver": ("Denver", "US", "United States"),
    "atlanta": ("Atlanta", "US", "United States"),
    "berlin": ("Berlin", "DE", "Germany"),
    "munich": ("Munich", "DE", "Germany"),
    "hamburg": ("Hamburg", "DE", "Germany"),
    "frankfurt": ("Frankfurt", "DE", "Germany"),
    "karlsruhe": ("Karlsruhe", "DE", "Germany"),
    "london": ("London", "GB", "United Kingdom"),
    "manchester": ("Manchester", "GB", "United Kingdom"),
    "edinburgh": ("Edinburgh", "GB", "United Kingdom"),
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
    "paris": ("Paris", "FR", "France"),
    "dublin": ("Dublin", "IE", "Ireland"),
    "tokyo": ("Tokyo", "JP", "Japan"),
    "seoul": ("Seoul", "KR", "South Korea"),
    "sydney": ("Sydney", "AU", "Australia"),
    "melbourne": ("Melbourne", "AU", "Australia"),
    "zurich": ("Zurich", "CH", "Switzerland"),
    "stockholm": ("Stockholm", "SE", "Sweden"),
    "warsaw": ("Warsaw", "PL", "Poland"),
    "lisbon": ("Lisbon", "PT", "Portugal"),
    "tel aviv": ("Tel Aviv", "IL", "Israel"),
    "singapore": ("Singapore", "SG", "Singapore"),
}

_MODE_PREFIX_RE = re.compile(
    r"^\s*(?:remote|hybrid|on[\s-]*site)\s*(?:[-–—:,/|]+|\bin\b)\s*", re.IGNORECASE
)
_PAREN_MODE_RE = re.compile(r"\((?:remote|hybrid|on[\s-]*site|wfh)\)", re.IGNORECASE)


def _split_tokens(raw: str) -> list[str]:
    cleaned = _PAREN_MODE_RE.sub("", raw)
    stripped = _MODE_PREFIX_RE.sub("", cleaned).strip()
    # Split on commas, slashes, pipes, or spaced dashes ("India - Bengaluru", "Remote — US")
    parts = [p.strip() for p in re.split(r"[,/|]+|\s+[-–—]\s+", stripped) if p.strip()]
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


def normalize_location(
    raw_location: str | None,
    country_hint: str | None = None,
    city_hint: str | None = None,
) -> dict[str, str | None]:
    """Normalize location text (including multi-office strings) without guessing countries."""
    cleaned_raw = clean_text(raw_location)
    if not cleaned_raw or (";" not in cleaned_raw and "|" not in cleaned_raw):
        return _normalize_single_branch(cleaned_raw, country_hint=country_hint, city_hint=city_hint)

    branches = [b.strip() for b in re.split(r"[;|]+", cleaned_raw) if b.strip()]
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
