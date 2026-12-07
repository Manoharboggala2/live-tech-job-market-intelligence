# Phase 24 — Controlled Batch Selection Report

**Generated:** 2026-12-07  
**Selector Module:** [batch_selector.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/batch_selector.py)  
**Target Window:** ~800–1,000 verified, deduplicated, confirmed technology postings  
**Execution Mode:** Read-only simulation against live feeds & Neon PostgreSQL (`BEGIN READ ONLY`)

---

## 1. Selection Criteria & Deterministic Ranking

[select_controlled_batch](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/batch_selector.py) enforces strict quality gates before ranking and never pads the batch if fewer than `target_limit=1000` records qualify:

### Mandatory Eligibility Gates
1. Non-empty `title` and `company_name`.
2. Valid `http://` or `https://` `job_url`.
3. Non-empty `dedup_hash`.
4. Confirmed technical `RoleCategory` (`Non-Technical` and unvetted `Unknown` strictly excluded).
5. Not already present in Neon `job_postings` by `(source_name, source_job_id)` or `dedup_hash`.
6. Cross-source and same-source deduplication on `dedup_hash` preferring ATS sources (`greenhouse`, `lever`, `ashby`) over aggregators (`remotive`, `arbeitnow`).

### Deterministic Priority Ordering
Eligible candidates are sorted by descending quality/recency tuple:
1. Extracted skills present (`skills > 0`)
2. Location completeness (`country_code != 'XX' and city` > `country_code != 'XX'` > `region` > `XX`)
3. `posted_date` presence & recency (`posted_date.toordinal()`)
4. Skill richness (`min(len(skills), 5)`), structured salary presence, concrete `work_mode`, and ATS source precedence (`greenhouse`/`lever`/`ashby` > `remotive` > `arbeitnow`), with deterministic `(source_name, source_job_id)` tie-breaking.

---

## 2. Funnel & Selection Results

| Stage / Bucket | Count | Notes |
|---|---:|---|
| Schema-validated live postings | 8,821 | All 5 sources |
| Already in Neon Core / Excluded Non-Tech / Source-Cross Dups | 3,311 | 22 existing, 3,167 non-tech, 122 dups |
| Candidates passed to batch selector | 5,510 | Unique non-excluded pool |
| Rejected by selector (`unvetted_unknown_role`) | -1,641 | No `Unknown` roles promoted blindly |
| **Eligible Confirmed Tech Pool** | **3,869** | Qualified across all gates |
| Overflow excluded above cap (`1,000`) | -2,869 | Kept strictly within 800–1,000 window |
| **Selected Controlled Batch** | **1,000** | Top-ranked verified tech jobs |

### Quality Metrics of the Selected 1,000 Jobs
- **Confirmed technology roles:** `1,000 / 1,000` (`100.0%`) — `0` `Unknown`, `0` `Non-Technical`
- **Extracted skills present:** `1,000 / 1,000` (`100.0%`)
- **Resolved country code (`country_code != 'XX'`):** `1,000 / 1,000` (`100.0%`) across **26 countries** (`0` `XX`)
- **Resolved city (`city IS NOT NULL`):** `1,000 / 1,000` (`100.0%`)
- **Valid `posted_date` present:** `1,000 / 1,000` (`100.0%`)
- **Distinct companies represented:** `177`
- **Structured salary present:** `8 / 1,000` *(Note: because `posted_date` recency ranked ahead of salary, `2026-12-07` Greenhouse and Arbeitnow postings outranked older Lever/Ashby postings carrying compensation ranges; if broader salary coverage is desired in Phase 25, Lever/Ashby recency weighting or per-source quotas can be adjusted before live load.)*

### Breakdown by Source
| Source | Selected Count | Share |
|---|---:|---:|
| `greenhouse` | 734 | 73.4% |
| `arbeitnow` | 249 | 24.9% |
| `lever` | 12 | 1.2% |
| `ashby` | 5 | 0.5% |
| `remotive` | 0 | 0.0% |
| **Total** | **1,000** | **100.0%** |

*(Observation: Inspection of `sample_selected_jobs` caught one real-world cross-company string edge case on Arbeitnow where the same `AI Applied Engineer` role in Lausanne had company `"Artefactlinkedin"` in `16173` and `"Artefact"` in `277902`, producing different `dedup_hash` keys. Normalized company suffix cleanup for `"linkedin"` artifacts could collapse that edge case in future runs.)*

### Breakdown by Role Category
| Role Category | Selected Count |
|---|---:|
| `Software Engineering` | 325 |
| `Technical Support` | 324 |
| `Data & Analytics` | 123 |
| `Product & Technical Management` | 123 |
| `DevOps & Cloud` | 50 |
| `Cybersecurity` | 25 |
| `IT & Infrastructure` | 23 |
| `QA & Testing` | 7 |
| **Total** | **1,000** |

### Breakdown by Top Countries (26 Resolved Countries, `0` `XX`)
`US: 355`, `IN: 91`, `DE: 89`, `GB: 79`, `NL: 74`, `CH: 57`, `FR: 55`, `IE: 41`, `JP: 34`, `CA: 30`, `AU: 22`, `SG: 16`, `RS: 11`, `MX: 8`, `SE: 6`, `BR: 5`, `DK: 5`, `ES: 5`, `IT: 5`, `KR: 4`, `NZ: 3`, `CN: 1`, `CR: 1`, `CZ: 1`, `IL: 1`, `PL: 1`.

---

## 3. Live URL Verification Summary

Active HTTP URL verification was executed across all `5` Ashby jobs, `20` sampled Greenhouse jobs, `50` sampled Arbeitnow jobs, and `12` Lever jobs (`87` total live URL checks on top of live API retrieval across all boards):
- **HTTP 200 live active:** `85 / 87` (`97.7%`)
  - `ashby`: `5 / 5`
  - `greenhouse`: `20 / 20`
  - `arbeitnow`: `50 / 50`
  - `lever`: `10 / 12` (`2` returned `unknown` due to transient HTTP/client response; `0` confirmed `404`/`410` dead/closed pages)
- **Confirmed dead / closed (`404`/`410`/closed banner):** `0`
