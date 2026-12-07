# Phase 24 — Location Normalization Report

**Generated:** 2026-12-07  
**Module:** [location.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/transformers/location.py)  
**Regression Tests:** [test_phase24_quality.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase24_quality.py)  
**Execution Mode:** Read-only offline & live dry-run (0 Neon DB writes)

---

## 1. Objective & Conservative Rules

In Phase 23, `1,472` of `5,779` promoted candidates (`25.5%`) resolved to `country_code = 'XX'`. Audit of the live payloads showed two distinct causes:
1. **Resolvable locations failing string parsing**, including space-joined US remote forms (`US Remote`, `US-Remote`, `Remote (U.S.)`, `Remote - Washington D.C.`), US metro areas (`San Francisco Bay Area`), `" or "` multi-branch strings (`San Francisco Bay Area or Remote (U.S.)`), space-separated `<City> <Country>` (`Tokyo Japan`), native country names (`Nederland`, `Schweiz`), and major German, Swiss, Dutch, French, Spanish, and Eastern European tech hubs (`München`, `Köln`, `Düsseldorf`, `Stuttgart`, `Zürich`, `Geneva`, `Lausanne, Vaud`, `Utrecht, Utrecht, Nederland`, `Rotterdam`, `Lyon`, `Nantes`, `Madrid`, `Barcelona`, `Bucharest`, `Belgrade`, `Mexico City`).
2. **Genuinely country-less or multi-country locations that MUST stay `XX`**, such as `Hybrid`, `In-Office`, `Home based - Worldwide`, `Home based - EMEA`, `Remote, Global`, `Munich, Germany; Zürich, Switzerland`, `London or New York`, and placeholder strings (`None`, `N/A`, `LOCATION`).

All `raw_location` strings remain preserved verbatim without fabrication.

---

## 2. Improvements Implemented

1. **Edge Work-Mode Stripping (`_strip_edge_modes` & `_MODE_PREFIX_RE`):**
   - Extended prefixes/suffixes beyond `remote|hybrid|on-site` to `in-office`, `home-based`, `homeoffice`, `hq`, `office`, and outer country parentheses such as `Remote (U.S.)` → `US`, `US-Remote` → `US`, `Home based - Worldwide` → `XX` + `region='Worldwide'`, `Home based - EMEA` → `XX` + `region='EMEA'`.
   - Added space-separated trailing-country splitter ONLY for `{remote, hybrid, hq, office}` suffixes or known trailing countries (`Tokyo Japan`), while explicitly shielding `USA timezones` so Phase 13 region precedence (`Americas, LATAM, Canada, USA timezones` → `CA`) remains intact.
2. **Multi-Branch `" or "` Splitting (`_MULTI_BRANCH_SPLIT_RE`):**
   - Splits `X or Y` only when not preceded by a comma (`(?<!,)\s+\bor\b\s+`), safely resolving `San Francisco Bay Area or Remote (U.S.)` → `US` while keeping `Portland, OR` untouched as `US` and `London or New York` untouched as `XX`.
3. **US Metro & State Normalization:**
   - Added `San Francisco Bay Area`, `Bay Area`, `Washington D.C.` / `Washington, D.C.` / `Washington DC` / `D.C.`, `Brooklyn`, `Menlo Park`, `Redwood City`, `Sunnyvale`, `Santa Clara`, `Cupertino`, `Bellevue`, `Redmond`, `San Diego`, `Miami`, `Dallas`, `Houston`, `Phoenix`, `Philadelphia`, `Salt Lake City`, `Raleigh`.
4. **Expanded `_COUNTRY_ALIASES` & `_KNOWN_CITIES`:**
   - Countries added: `Schweiz`/`Suisse` (`CH`), `Nederland`/`Holland` (`NL`), `Belgium`/`Belgien`/`België`/`Belgique` (`BE`), `Austria`/`Österreich` (`AT`), `Denmark`/`Danmark` (`DK`), `Norway` (`NO`), `Finland` (`FI`), `Italy`/`Italia` (`IT`), `Romania` (`RO`), `Serbia` (`RS`), `Taiwan` (`TW`), `China` (`CN`), `Qatar` (`QA`), `Philippines` (`PH`), `Kuwait` (`KW`), `Luxembourg` (`LU`), `Czech Republic`/`Czechia` (`CZ`), `Hungary` (`HU`), `Greece` (`GR`), `Turkey`/`Türkiye` (`TR`), `UAE` (`AE`), `Argentina` (`AR`), `Colombia` (`CO`), `Chile` (`CL`), `South Africa`/`Nigeria`/`Egypt`/`Kenya`, `Hong Kong`, `Vietnam`/`Indonesia`/`Malaysia`/`Thailand`.
   - Cities added across `DE` (`München`, `Köln`, `Düsseldorf`, `Stuttgart`, `Frankfurt am Main`, `Würzburg`, `Hanover`/`Hannover`, `Nürnberg`, `Leipzig`, `Dresden`, `Dortmund`, `Essen`, `Mannheim`, `Bremen`, `Erlangen`, `Fürth`, `Mülheim`, `Osnabrück`, `Bonn`, `Mainz`, `Wiesbaden`, `Aachen`, etc.), `CH` (`Zürich`, `Geneva`/`Genf`, `Basel`, `Lausanne`, `Bern`, `Zug`, `Winterthur`), `NL` (`Rotterdam`, `Utrecht`, `Eindhoven`, `The Hague`/`Den Haag`, `Schiphol`, `'s-Hertogenbosch`), `FR` (`Lyon`, `Nantes`, `Marseille`, `Bordeaux`, `Toulouse`, `Lille`), `AT`, `BE`, `DK`, `ES`, `IT`, `PL`, `RO`, `RS`, `MX`, `TW`, `CN`, `PH`, `QA`, `KW`, `AE`.
5. **Placeholder & Region Protection (`_NON_CITY_TOKENS`):**
   - Added `AMER` → `Americas` region label and guarded `N/A`, `na`, `none`, `location`, `undisclosed`, `tbd`, `flexible`, `multiple locations`, `all offices`, `in-office`, `homeoffice`, `home based` from leaking into `city`.

---

## 3. Before vs. After Location Coverage (Promoted Candidate Pool)

- **Phase 23 `XX` count:** `1,472 / 5,779` (**25.5%**) across `22` resolved countries (+ `XX`).
- **Phase 24 `XX` count:** `858 / 5,510` (**15.6%**) across **`36` resolved countries** (+ `XX`), reducing `XX` records by **614 (-41.7%)** and resolving `city` on **`3,760` (`68.2%`)** of all promoted candidates.

| Metric / Country | Phase 23 Promoted | Phase 24 Promoted | Delta |
|---|---:|---:|---:|
| Unknown / Global (`XX`) | **1,472** | **858** | **-614 (-41.7%)** |
| United States (`US`) | 2,294 | 2,259 | -35 *(variance)* |
| India (`IN`) | 386 | 441 | +55 |
| United Kingdom (`GB`) | 423 | 395 | -28 *(variance)* |
| Germany (`DE`) | 252 | 281 | +29 |
| Netherlands (`NL`) | 115 | **217** | **+102** |
| France (`FR`) | 196 | 202 | +6 |
| Switzerland (`CH`) | 79 | **185** | **+106** |
| Ireland (`IE`) | 130 | 122 | -8 |
| Canada (`CA`) | 119 | 116 | -3 |
| Japan (`JP`) | 63 | 66 | +3 |
| Singapore (`SG`) | 75 | 60 | -15 |
| Australia (`AU`) | 65 | 56 | -9 |
| Mexico (`MX`) | 9 | **41** | **+32** |
| Serbia (`RS`) | 0 | **23** | **+23** |
| Sweden (`SE`) | 21 | 20 | -1 |
| Brazil (`BR`) | 17 | 19 | +2 |
| South Korea (`KR`) | 20 | 19 | -1 |
| Taiwan (`TW`) | 0 | **18** | **+18** |
| Spain (`ES`) | 5 | **17** | **+12** |
| Remaining 18 Countries (`IL`, `PL`, `IT`, `RO`, `KW`, `CN`, `LU`, `DK`, `QA`, `AE`, `CR`, `NZ`, `PT`, `FI`, `MY`, `AR`, `CZ`) | 37 | **85** | **+48** |

### Breakdown of the Remaining 858 `XX` Records

| Remaining `XX` Classification | Count | Share of `XX` | Share of Total Pool (5,510) | Interpretation |
|---|---:|---:|---:|---|
| `work_mode_only` | 238 | 27.7% | 4.3% | Literal `"Hybrid"`, `"In-Office"`, `"Remote"`, `"Homeoffice"` with no geography |
| `regional_remote` | 149 | 17.4% | 2.7% | `"Home based - EMEA"`, `"Europe"`, `"North America"`, `"APAC"`, `"LATAM"` |
| `worldwide_or_global_remote` | 128 | 14.9% | 2.3% | `"Home based - Worldwide"`, `"Remote, Global"`, `"Anywhere"` |
| `multi_country_ambiguous` | 103 | 12.0% | 1.9% | Multi-country strings (e.g., `"Seoul, South Korea; Singapore; Tokyo, Japan"`) intentionally not guessed |
| `missing_or_placeholder` | 87 | 10.1% | 1.6% | Null / `None` / `N/A` / `LOCATION` |
| `unresolved_text` | **153** | 17.8% | **2.8%** | Long-tail regional/office formats still unmapped |
| **Total Remaining `XX`** | **858** | **100.0%** | **15.6%** | **82.2% (`705/858`) are legitimately country-unspecified** |

Top remaining `unresolved_text` strings (`153` records across `5,510`):
- `Distributed` (Greenhouse, `24`), `Remote job` (Arbeitnow, `14`), `NYC-Privy` (`5`), `Moorgate London` (`4`), smaller German/Swiss towns (`Bad Oeynhausen`, `Ebersberg`, `Weßling`, `Laufenburg`, `Thun`, `St. Gallen`, `Schwäbisch Gmünd`, `Lucerne`, `Neuchâtel`), and hyphen-prefixed US sub-tokens (`USCA`, `US-SF`, `US-NY`, `US-Seattle, US-Chicago`, `Omaha, NE`, `Honolulu, HI`, `Alabama`, `Nebraska`). These represent `< 2.8%` of the pool and were excluded from top priority by the controlled batch selector.
