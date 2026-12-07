# Phase 23 — Data Quality Report (Pre-Approval Expansion Audit)

**Audit Date:** `2026-12-07`  
**Scope:** End-to-end validation of the `8,802`-record five-source collection dry-run and the `20`-record legacy remediation preview.

---

## 1. Quality Scorecard (Five-Source Read-Only Dry-Run: `5,779` New Unique Tech Candidates)

| Quality Dimension | Measured Result (`5,779` New) | Target / SLA | Status |
|---|---:|---:|---|
| Schema & URL Validity (`valid http/https` `job_url`) | **5,779 / 5,779 (`100.0%`)** | `100%` | **PASS** |
| Publication Date Preserved (`posted_date IS NOT NULL`) | **5,779 / 5,779 (`100.0%`)** | `>= 95%` | **PASS** |
| Source ID Compliance (`<= 100` chars) | **8,802 / 8,802 (`100.0%`)** | `100%` | **PASS** |
| Core Normalization / Mapping Errors | **0** | `0` | **PASS** |
| Non-Technical Exclusion Rate | **2,781 / 8,802 (`31.6%`)** | Active filtering | **PASS** *(see German/unknown gap)* |
| Same-Source Duplicates Excluded | **214** (`greenhouse: 126`, `arbeitnow: 85`, `lever: 3`) | `0` promoted | **PASS** |
| Cross-Source Duplicates Excluded (`ATS > aggregator`) | **6** (`arbeitnow` duplicates suppressed) | `ATS` precedence active | **PASS** *(alias refinement noted)* |
| Structured Salary Coverage | **368 / 5,779 (`6.4%`)** *(Ashby `47.8%`, Lever `26.4%`, Remotive `100%`)* | `>= 15%` in focused Phase 1 slice | **ACTION NEEDED** *(diluted by high GH/Arbeitnow volume)* |
| Skill Extraction Coverage (`>= 1` skill) | **4,098 / 5,779 (`70.9%`)** | `>= 90%` | **ACTION NEEDED** *(diluted by `UNKNOWN` roles)* |
| `Unknown` Role Rate | **2,477 / 5,779 (`42.9%`)** *(new promotions)* | `<= 5%` | **BLOCKER FOR BLIND FULL LOAD** |
| Unknown Location (`country_code = 'XX'`) | **1,472 / 5,779 (`25.5%`)** | `<= 10–15%` | **ACTION NEEDED** *(mostly multi-city / remote strings)* |

---

## 2. Critical Quality Findings Discovered During Phase 23 Dry-Run

### Finding Q1 — Unclassified `RoleCategory.UNKNOWN` Roles (`2,477` Candidates)
- `CoreLoader(include_non_technical=False)` currently filters **only** `RoleCategory.NON_TECHNICAL`, allowing `RoleCategory.UNKNOWN` postings to promote unreviewed.
- Across `8,802` rows (`especially Arbeitnow German titles + generalized ATS titles`), `2,477` promoted candidates (`42.9%`) fall into `Unknown`:
  - Some are unrecognized non-technical German postings (driving up `promoted_zero_skills = 1,681`), while
  - Some are legitimate engineering titles missing explicit patterns in `roles.py` (e.g., `WordPress Theme & Plugin Developer`, `Tech Lead Full-Stack Rails Engineer`, German `Entwickler`/`Fachinformatiker`).
- **Required Safeguard Before Bulk Live Load:** Gate bulk promotion to require known technical roles (`exclude_unknown_roles=True` in batch mode or add missing tech + German non-tech patterns to `roles.py` first) so non-technical noise never pollutes `job_postings`.

### Finding Q2 — `Canonical_Managed_Posts` Alias & Location `"XX"` Volume (`1,472`)
- **Company Dedup Aliasing:** On Arbeitnow, Canonical uses `"Canonical_Managed_Posts"` (`canonical-managed-posts`), whereas on Greenhouse it uses board token `"canonical"`. Mapping known aggregator company aliases (`canonical-managed-posts` → `canonical`) before `compute_dedup_hash()` prevents cross-source double-counting.
- **Unresolved Country (`XX = 1,472`):** Large Greenhouse boards frequently supply multi-office strings (`"San Francisco, New York, London"`, `"APAC"`, `"AMER"`, `"EMEA"`, or US state abbreviations without country suffix `"Austin, TX"`). Expanding US state-code detection and multi-location primary parsing will drop `XX` below `10%` without fabricating locations.

### Finding Q3 — Salary Dilution Across `5,779` vs. Focused `500–1,000+` Phase 1 Subset
- Ashby delivered **`162 / 339` (`47.8%`)** structured salary records, and Lever delivered **`204 / 774` (`26.4%`)**, whereas Greenhouse (`3,534`) and Arbeitnow (`1,130`) contributed `0` structured salaries — diluting aggregate salary percentage down to `6.4%`.
- Focusing Phase 1 execution on a curated **`700 – 1,000` verified tech posting subset** (prioritizing Ashby + Lever + select balanced Greenhouse/Remotive/Arbeitnow with `UNKNOWN` roles filtered out) preserves **high skill coverage (~`90%+`)** and **strong salary coverage (~`15–25%`)**.

---

## 3. Recommended Pre-Write Checklist (Gate Before Approval)

1. Approve whether Phase 1 live execution should promote:
   - **Option A (Recommended — Targeted `~800–1,000` High-Quality Core Batch):** Filter out `RoleCategory.UNKNOWN` (after adding `Rails Engineer`, `WordPress Developer`, `Tech Lead`, and German tech/non-tech patterns in `roles.py`), prioritize Ashby + Lever + curated mid-size Greenhouse/Remotive/Arbeitnow boards, and achieve **`500–1,000+` clean active tech jobs** with high skill & salary density.
   - **Option B (Full 24-Board Batch after `roles.py` & `location.py` US-state hardening):** Promote all `~3,500–5,000` strict-tech jobs across all 24 Greenhouse + 13 Lever + 6 Ashby boards after tightening `UNKNOWN` exclusion and US state parsing.
2. Approve executing legacy remediation (`ENRICH_IN_PLACE` on valid technical pilot rows `job_id` 25–30, plus handling for non-tech pilot rows `15, 16, 18, 20, 21, 23, 24`).
3. Keep Neon read-only / GitHub Actions schedules disabled until live execution and post-write API checks pass.
