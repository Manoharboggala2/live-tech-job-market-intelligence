# Phase 21 — Final Pre-Approval Audit Report

> **Status**: Audit-Only. **Phase 21 Core Write is NOT authorized or executed.**

---

## 1. Duplicate Candidate Audit (`greenhouse:toast:8038744`)
- **Matches existing core job?**: **NO** (0 matches in `job_postings`).
- **Matches another record in Phase 20 batch?**: **YES** — matches `stg_id=52` (`greenhouse:toast:8333416`) inside `stg_job_postings`.
- **Both records**:
  - `stg_id=52`: `greenhouse:toast:8333416` — `Android Software Engineer`, `Toast`, `Dublin, Ireland` (`IE`, `Dublin`)
  - `stg_id=53`: `greenhouse:toast:8038744` — `Android Software Engineer`, `Toast`, `Dublin, Ireland` (`IE`, `Dublin`)
- **Deduplication Rule**: `compute_dedup_hash()` hashes `title.lower() | company_normalized_name | country_code | city.lower()` (`SHA-256` = `37a7493c35af62900e82d7ab9ae5b0d53f28e04a6df6d4bf7da2d29490bccfc5`). Because `source_job_id` differs (`toast:8333416` vs `toast:8038744`), `uq_job_source (source_name, source_job_id)` treats them as distinct source postings.
- **Disposition & Determinism**: Deterministic — `CoreLoader` inserts **both** rows and records `toast:8038744` in `cross_source_duplicate_candidates` for review (neither is silently dropped).

---

## 2. Location Mapping Audit (All 14 Planned Insertions)

| # | `raw_location` | `country_code` | `country_name` | `city` | `region` | `work_mode` | `XX` / Review | Assessment |
|---:|---|---|---|---|---|---|---|---|
| 1 | `Magdeburg` | `XX` | `Unknown / Global` | `None` | `None` | `on_site` | `XX` (Review) | Conservative fallback (German city not in hub map; not guessed). |
| 2 | `Berlin` | `DE` | `Germany` | `Berlin` | `None` | `remote` | No | Accurate. |
| 3 | `Hamburg` | `DE` | `Germany` | `Hamburg` | `None` | `on_site` | No | Accurate. |
| 4 | `Konz` | `XX` | `Unknown / Global` | `None` | `None` | `remote` | `XX` (Review) | Conservative fallback (not guessed). |
| 5 | `Bengaluru, India` | `IN` | `India` | `Bengaluru` | `None` | `unknown` | No | Accurate. |
| 6 | `Bengaluru-VTP, India` | `IN` | `India` | `Bengaluru-VTP` | `None` | `unknown` | No | Country accurate (`IN`); ATS sub-campus suffix retained in `city`. |
| 7 | `Tokyo, Japan` | `JP` | `Japan` | `Tokyo` | `None` | `unknown` | No | Accurate. |
| 8 | `Costa Rica` | `XX` | `Unknown / Global` | `None` | `None` | `unknown` | `XX` (Review) | Conservative fallback (`Costa Rica` not in `_COUNTRY_ALIASES`). |
| 9 | `Seoul, South Korea` | `XX` | `Unknown / Global` | `Seoul` | `None` | `unknown` | `XX` (Review) | `city` parsed; `country_code` stays `XX` safely (`South Korea` not in `_COUNTRY_ALIASES`). |
| 10 | `Dublin, Ireland` | `IE` | `Ireland` | `Dublin` | `None` | `unknown` | No | Accurate. |
| 11 | `Bangalore, Karnataka` | `IN` | `India` | `Bangalore` | `None` | `on_site` | No | Accurate. |
| 12 | `bengaluru` | `IN` | `India` | `Bengaluru` | `None` | `on_site` | No | Accurate. |
| 13 | `Hyderabad` | `IN` | `India` | `Hyderabad` | `None` | `on_site` | No | Accurate. |
| 14 | `Mumbai` | `IN` | `India` | `Mumbai` | `None` | `on_site` | No | Accurate. |

*(Additional `REUSE` note: `stg_id=84` `raw_location='East Coast'` mapped to `US` via explicit Lever `country` field hint and reuses an existing `US / remote` row; `stg_id=23` `Eschenburg` and `stg_id=26` `Karlsruhe` resolve to `XX` and reuse existing `XX / on_site` rows and appear in `manual_review_notes`.)*

---

## 3. Core SQL Audit (`PsycopgCoreRepository` vs Live `neondb.public` Constraints)
Inspected [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py) and live `information_schema.columns` / `pg_constraint`:
- **`companies`**: `name VARCHAR(200)`, `normalized_name VARCHAR(200)` (`uq_companies_norm_name`). `insert_company` slices `[:200]`, uses `ON CONFLICT (normalized_name) DO UPDATE SET name = companies.name RETURNING company_id`.
- **`locations`**: `raw_location VARCHAR(400)`, `country_code CHAR(2)`, `country_name VARCHAR(100)`, `city VARCHAR(100)`, `region VARCHAR(100)`, `classification VARCHAR(20)` (`ck_locations_classification`). `insert_location` slices string lengths safely and returns `location_id`.
- **`skills`**: `name VARCHAR(100)` (`uq_skills_name`), `category VARCHAR(50)`. `insert_skill` slices `name[:100]`, uses `ON CONFLICT (name) DO UPDATE SET name = skills.name RETURNING skill_id`.
- **`job_postings`**: `uq_job_source UNIQUE (source_name, source_job_id)`, `ck_job_postings_work_mode`, `ck_job_postings_salary_period`, `ck_job_postings_salary_non_negative`, `ck_job_postings_salary_range`, `ck_job_postings_salary_currency_upper`, `ck_job_postings_job_url_scheme`, `job_url TEXT`. `insert_job_postings_batch` chunks by `250`, omits `first_seen_at`/`last_seen_at`/`is_active` so PostgreSQL applies defaults (`CURRENT_TIMESTAMP`, `true`), uses `ON CONFLICT (source_name, source_job_id) DO NOTHING RETURNING source_name, source_job_id, job_id` + fallback `SELECT` on conflict.
- **`job_skills`**: `uq_job_skill UNIQUE (job_id, skill_id)`, `ck_job_skills_confidence CHECK (0..1)`. `insert_job_skills_bulk` chunks by `1000`, inserts `confidence=Decimal("1.00")`, `ON CONFLICT (job_id, skill_id) DO NOTHING`.

---

## 4. Trigger and Analytics Isolation Audit
Queried `pg_trigger` directly in `neondb.public`:
- **Only 1 non-internal trigger exists in `public`**:
  - `trg_sync_dim_skill` on `public.skills` (`AFTER INSERT OR UPDATE OF name, category ON public.skills FOR EACH ROW EXECUTE FUNCTION sync_dim_skill_from_skills()`), which executes `INSERT INTO dim_skill (skill_id, skill_name, category) ... ON CONFLICT (skill_id) DO UPDATE`.
- **Zero triggers** exist on `companies`, `locations`, `job_postings`, or `job_skills`.
- **Isolation Confirmation**: Writing to core tables **cannot** modify `fact_job_postings`, `bridge_job_skill`, `dim_date`, `dim_country`, `dim_role`, `dim_employment_type`, or trigger snapshot generation/expiry. The only cross-schema effect is `trg_sync_dim_skill` syncing the `+7` new canonical skills into `dim_skill` (`84 -> 91`).

---

## 5. Exact Write Manifest (`33` Planned Insertions; `20` Baseline Skipped; `37` Non-Tech Excluded)

| `stg_id` | Source | `source_job_id` | Title | Company (`disp`) | Location (`cc`, `disp`) | Role Category | Skills | Salary |
|---:|---|---|---|---|---|---|---|---|
| 21 | `remotive` | `2091165` | Full-Stack Developer | Fluence International (`INSERT`) | Worldwide (`XX`, `REUSE`) | Software Engineering | API, AWS, Docker, JS, React, UI/UX, AI/ML, TS, Next.js, GitHub, Datadog | `USD 3500-5000/monthly` |
| 22 | `arbeitnow` | `praktikum-im-online-marketing-...-199122` | Praktikum im Online-Marketing & Sales... | DRIVAR (`INSERT`) | Magdeburg (`XX`, `INSERT`) | Software Engineering *(see Risk #1)* | `[]` | `None` |
| 23 | `arbeitnow` | `kaufmannischer-betriebsmanager-...-339674` | Kaufmännischer Betriebsmanager... | farmconnect (`INSERT`) | Eschenburg (`XX`, `REUSE`) | Software Engineering *(see Risk #1)* | `[]` | `None` |
| 24 | `arbeitnow` | `senior-support-engineer-...-371166` | (Senior) Support Engineer Omnissa... | evoila Frankfurt (`INSERT`) | Berlin (`DE`, `INSERT`) | Technical Support | iOS, Android | `None` |
| 25 | `arbeitnow` | `junior-it-systemadministrator-...-322456` | Junior IT Systemadministrator | FKS IT (`INSERT`) | Hamburg (`DE`, `INSERT`) | Software Engineering *(see Risk #1)* | iOS, Android | `None` |
| 26 | `arbeitnow` | `projektleiter-und-administrator-...-318482` | Projektleiter und Administrator SAP... | BRÜGGEN ENGINEERING (`INSERT`) | Karlsruhe (`XX`, `REUSE`) | Software Engineering *(see Risk #1)* | `[]` | `None` |
| 28 | `arbeitnow` | `system-engineer-microsoft-365-...-217670` | System Engineer Microsoft 365... | FKS IT (`INSERT`) | Hamburg (`DE`, `REUSE`) | Software Engineering *(see Risk #1)* | Azure | `None` |
| 30 | `arbeitnow` | `finanzberater-remote-...-491517` | Finanzberater (m/w/d) Remote... | StigRock Hiring (`INSERT`) | Konz (`XX`, `INSERT`) | Software Engineering *(see Risk #1)* | `[]` | `None` |
| 31 | `arbeitnow` | `filialleiter-gerne-...-334342` | Filialleiter - gerne Quereinsteiger | Tipico (`INSERT`) | Berlin (`DE`, `REUSE`) | Software Engineering *(see Risk #1)* | `[]` | `None` |
| 33 | `greenhouse` | `groww:5049076101` | Content - Intern | Groww (`INSERT`) | Bengaluru, India (`IN`, `INSERT`) | Unknown | `[]` | `None` |
| 34 | `greenhouse` | `groww:4979964101` | Creative Illustrator | Groww (`INSERT`) | Bengaluru-VTP, India (`IN`, `INSERT`) | Unknown | Illustrator, Photoshop | `None` |
| 35 | `greenhouse` | `groww:5000706101` | Finance Content Creator | Groww (`INSERT`) | Bengaluru, India (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 41 | `greenhouse` | `databricks:8805655002` | デリバリーソリューションアーキテクト | Databricks (`INSERT`) | Tokyo, Japan (`JP`, `INSERT`) | Technical Support | Python, SQL, AI/ML, AWS, Azure, GCP | `None` |
| 49 | `greenhouse` | `databricks:8829033002` | AI Automation Engineer | Databricks (`INSERT`) | Costa Rica (`XX`, `INSERT`) | Unknown | Python, Git, CI/CD, GitHub, Go | `None` |
| 50 | `greenhouse` | `databricks:8574655002` | AI Engineer - FDE | Databricks (`INSERT`) | Seoul, South Korea (`XX`, `INSERT`) | Data & Analytics | Data Science, ML, Pandas, Scikit-learn, PyTorch, AWS, Azure, GCP, Spark | `None` |
| 52 | `greenhouse` | `toast:8333416` | Android Software Engineer | Toast (`INSERT`) | Dublin, Ireland (`IE`, `INSERT`) | Software Engineering | Android, Java, GraphQL, PostgreSQL | `None` |
| 53 | `greenhouse` | `toast:8038744` | Android Software Engineer | Toast (`INSERT`) | Dublin, Ireland (`IE`, `REUSE`) | Software Engineering | Android, Java, GraphQL, PostgreSQL | `None` |
| 62 | `lever` | `meesho:1969c4c1-...` | AM/M - Risk Analytics - User Lending | meesho (`INSERT`) | Bangalore, Karnataka (`IN`, `INSERT`) | Data & Analytics | `[]` | `None` |
| 64 | `lever` | `meesho:7fe37a31-...` | Assistant Manager - Performance Marketing | meesho (`INSERT`) | Bangalore, Karnataka (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 67 | `lever` | `meesho:651ffa7c-...` | Assistant Program Manager - Catalog | meesho (`INSERT`) | Bangalore, Karnataka (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 68 | `lever` | `meesho:2d525344-...` | Assistant Program Manager - Community | meesho (`INSERT`) | Bangalore, Karnataka (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 69 | `lever` | `meesho:081a3505-...` | Assistant Program Manager - Growth | meesho (`INSERT`) | Bangalore, Karnataka (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 70 | `lever` | `meesho:47e8e25f-...` | Assistant Program Manager – CX & Automation | meesho (`INSERT`) | Bangalore, Karnataka (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 74 | `lever` | `cred:78ee55e7-...` | business category lead – UPI + BBPS | cred (`INSERT`) | bengaluru (`IN`, `INSERT`) | Unknown | `[]` | `None` |
| 77 | `lever` | `cred:b3fdba2a-...` | credit card bill payments growth | cred (`INSERT`) | bengaluru (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 78 | `lever` | `cred:913a6616-...` | fraud analytics engineer | cred (`INSERT`) | bengaluru (`IN`, `REUSE`) | Data & Analytics | Data Science | `None` |
| 79 | `lever` | `cred:224c14b0-...` | issuance growth lead | cred (`INSERT`) | bengaluru (`IN`, `REUSE`) | Unknown | `[]` | `None` |
| 81 | `lever` | `zeta:38accd53-...` | Analyst II - SIEM/SecOps | zeta (`INSERT`) | Hyderabad (`IN`, `INSERT`) | Cybersecurity | AWS, Kubernetes, Azure, Linux | `None` |
| 83 | `lever` | `zeta:a83bd184-...` | DevSecOps Engineer II | zeta (`INSERT`) | Hyderabad (`IN`, `REUSE`) | Cybersecurity | Kubernetes | `None` |
| 84 | `lever` | `zeta:fe9b2558-...` | Director - Product & Solutions Eng | zeta (`INSERT`) | East Coast (`US`, `REUSE`) | Technical Support | `[]` | `None` |
| 85 | `lever` | `zeta:500c585f-...` | Director – Enterprise Apps, Integration, AI & IT Infra | zeta (`INSERT`) | Bangalore - DD (`IN`, `REUSE`) | IT & Infrastructure | `[]` | `None` |
| 86 | `lever` | `zeta:aa98c726-...` | Executive - IT Support | zeta (`INSERT`) | Mumbai (`IN`, `INSERT`) | IT & Infrastructure | `[]` | `None` |
| 89 | `lever` | `zeta:e9e396a8-...` | House Manager | zeta (`INSERT`) | Bangalore - WF (`IN`, `REUSE`) | Unknown | `[]` | `None` |

### Exact Expected Table Modifications
- `companies`: `+14` (`10 -> 24`)
- `locations`: `+14` (`7 -> 21`)
- `skills`: `+7` (`84 -> 91`) — `Datadog`, `CI/CD`, `Machine Learning`, `Pandas`, `Scikit-learn`, `GraphQL`, `Linux`
- `dim_skill` (via `trg_sync_dim_skill`): `+7` (`84 -> 91`)
- `job_postings`: `+33` (`20 -> 53`; `0` expired/reactivated/refreshed)
- `job_skills`: `+52` (`144 -> 196`)
- Staging, `fact_job_postings`, `bridge_job_skill`, `dim_date`, `dim_country`, `dim_role`, `dim_employment_type`: **0 changes**

---

## 6. Transaction & Recovery Audit
- `CoreLoader.run()` wraps the entire execution inside a single `with self._conn.transaction():` block when `not dry_run and self._conn is not None`.
- Any exception (SQL error, constraint violation, network drop) triggers automatic PostgreSQL `ROLLBACK` before exiting `CoreLoader.run()`, rolling back all company, location, skill, trigger (`dim_skill`), job, and `job_skills` writes atomically so partial writes cannot persist.
- Post-write integrity is checked inside a separate `BEGIN READ ONLY` preflight + SQL orphan/uniqueness query pass.

---

## 7. Remaining Risks (Important Audit Findings)
1. **German Arbeitnow Synthetic `"Software Engineer"` Fallback Leak**: `JobNormalizer._extract_role()` defaults missing roles to `"Software Engineer"`, which caused 4 German non-technical Arbeitnow postings (`stg_id=22` Online-Marketing/Sales, `23` Betriebsmanager, `26` SAP Projektleiter, `30` Finanzberater, `31` Filialleiter) and 2 IT admin postings (`25`, `28`) to receive `RoleCategory = Software Engineering` instead of `Non-Technical` / `IT & Infrastructure` / `Unknown`.
2. **Duplicate Toast Posting (`toast:8038744`)**: Shares `dedup_hash` with `toast:8333416` (`stg_id=52`); both will be inserted unless manually deduplicated before Phase 21.
3. **Conservative `Unknown` & Non-English Postings**: `13` `Unknown` roles (e.g. `Content - Intern`, `House Manager`, `Assistant Program Manager`) remain included per the `preserve Unknown roles` policy.
