# Phase 24 — Role Classification Report

**Generated:** 2026-12-07  
**Module:** [roles.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/transformers/roles.py)  
**Regression Tests:** [test_phase24_quality.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase24_quality.py)  
**Execution Mode:** Read-only offline & live dry-run (0 Neon DB writes)

---

## 1. Objective & Classification Philosophy

Phase 23 revealed `2,477` promoted candidate postings (`2,600` pre-dedup raw postings) falling into `RoleCategory.UNKNOWN` across all five connectors. Rather than force-labelling every `UNKNOWN` job as technical, Phase 24 implemented **evidence-based pattern additions** for verified technical titles (including English ATS titles and German technical roles) alongside **explicit `Non-Technical` rules** for unambiguous German/English business, sales, customer success, HR, compliance, and retail roles—while **preserving genuinely ambiguous titles (`Deployment Strategist`, `Associate`, mechanical/electrical non-software engineering) as `RoleCategory.UNKNOWN`**.

Key design choices:
- **Order of precedence preserved:** Explicit technical titles (`_TECH_PATTERNS`) are matched before non-technical title rules (`_NON_TECH_PATTERNS`) so engineers inside commercial/FinTech departments are never dropped.
- **No wildcard German suffix trap:** Only explicit tech-prefixed German `*-Entwickler` compounds (`Software-`, `Fullstack-`, `Frontend-`, `Backend-`, `Cloud-`, `SAP-`, `AI-`, `KI-`, `Java-`, etc.) match `Software Engineering`; non-software compounds such as `Geschäftsentwickler` or `Immobilienentwickler` never match.
- **`DevSecOps` classification alignment:** `devsecops` is placed under `Cybersecurity` to preserve domain accuracy and existing Phase 21.7 expectations (`DevSecOps Engineer II` / `Cloud & Product Security` → `Cybersecurity`).
- **`Forward Deployed Software Engineer` vs `Forward Deployed Engineer`:** `Forward Deployed Software Engineer` resolves to `Software Engineering`, while `Forward Deployed Engineer` resolves to `Technical Support`.

---

## 2. Rules Added

### New Confirmed Technical Rules (`_TECH_PATTERNS` + Department Map)
| Role Category | Added Title / Department Evidence |
|---|---|
| `Software Engineering` | `Tech Lead`, `Technical Lead`, `Engineering Lead`, `Rails Engineer`, `Ruby on Rails Developer`, `WordPress Developer`, `Product Engineer`, `(Founding) Integration Engineer/Architect`, `Founding Engineer`, `Enterprise/Technical/System Architect`, `Software-/Fullstack-/Frontend-/Backend-/Cloud-/SAP-/AI-Entwickler(:in)`, `Wirtschaftsinformatiker`, `Fachinformatiker`, `Informatiker` |
| `Data & Analytics` | `Computer Vision Engineer`, `(AI) Applied Engineer / Scientist`, `Research Engineer`, `AI/ML Researcher`, `GenAI / LLM Engineer`, `Data Platform / Modeling / Governance Engineer`, `BI Berater / Consultant`, `SAP BW Consultant`, department `AI Research & Engineering` |
| `DevOps & Cloud` | `Cloud Native Senior Architect`, `Platform Architect / Lead`, `Integration Reliability Engineer`, `Developer / Build Infrastructure Engineer`, `Kubernetes Engineer / Architect`, department `Infrastructure` |
| `Cybersecurity` | `DevSecOps`, `Security Engineering`, `Offensive Security`, `Threat Intelligence / Detection Engineer`, `IAM Engineer / Architect`, `IT-Security`, department `Security & Privacy` |
| `QA & Testing` | `Software Quality Engineer`, `Testmanagement`, `Softwaretest(er/ing)` |
| `Technical Support` | `Forward Deployed Engineer`, `Sales Engineer(ing)`, `Consulting Engineer`, `Implementation Engineer`, `Enablement Engineer`, `Technical Account Manager`, `Technical Trainer`, department `Support Engineering` |
| `IT & Infrastructure` | `IT-Administrator(in)`, `Netzwerkadmin / -techniker / -ingenieur`, `Workplace Engineer / IT`, `ERP Consultant / Berater`, `SAP Berater / Inhouse Consultant / S/4HANA / Fiori` |
| `Product & Technical Management` | `Director, Engineering`, `VP / Head / Director of Product / Software / Data / AI / ML / Platform / Security / IT / Technology`, `Product Lead`, `Product Design (Manager / Lead)`, `IT-Projektleiter`, `Projekt-Manager – Softwareentwicklung & Digitalisierung`, department `Product Design` |

### New Explicit Non-Technical Exclusions (`_NON_TECH_PATTERNS` + Department Map)
- **German commercial / operations / HR:** `Werkstudent Kundenberatung`, `Außendienst` / `Vertrieb` (`Vertriebsmitarbeiter`, `Neukundenvertrieb`), `(Stellvertretende) Filialleitung`, `Fahrzeugankauf`, `Finanzvertrieb`, `Buchhaltung` / `Buchhalter`, `Controlling`, `Kaufmännische Leitung`, `Personalreferent` / `Rekrutierung` / `HR Berater`, `Performance Manager SEA`, `Sachbearbeiter`, `Teamassistenz`, `Einkäufer`.
- **ATS commercial / compliance / CS:** `Customer Success / Service / Care Manager / Specialist / Associate`, `Renewals Specialist`, `Partner Manager`, `New Business Manager`, `Client Partner`, `Revenue Strategist`, `Artist Manager`, `Influencer Manager`, `Recruitment Analyst`, `Talent Analytics`, `Complaints Analyst`, `Compliance, International Investigations`, `Trust & Safety`, `Public Policy`, departments `People`, `Customer Success`, `Customer Experience`, `Customer Renewals`, `Legal Operations`, `Public Policy`, `Communications`, `Marketing & Brand`, `HQ Management`.

---

## 3. Before vs. After Category Counts

### Promoted Candidate Pool (After Non-Technical Exclusion & Deduplication)
*(Phase 23 baseline: `8,802` raw → `5,779` promoted vs. Phase 24 live run: `8,821` raw → `5,510` promoted)*

| Role Category | Phase 23 Promoted | Phase 24 Promoted | Delta |
|---|---:|---:|---:|
| `Software Engineering` | 1,244 | 1,324 | +80 |
| `Technical Support` | 577 | 873 | +296 |
| `Product & Technical Management` | 665 | 734 | +69 |
| `Data & Analytics` | 429 | 479 | +50 |
| `Cybersecurity` | 140 | 193 | +53 |
| `DevOps & Cloud` | 154 | 171 | +17 |
| `IT & Infrastructure` | 50 | 57 | +7 |
| `QA & Testing` | 43 | 38 | -5 *(live feed variance)* |
| `Unknown` | **2,477** | **1,641** | **-836 (-33.8%)** |
| **Total Promoted Pool** | **5,779** | **5,510** | **-269** |
| *(Excluded `Non-Technical`)* | *2,781* | *3,167* | *+386* |

### Phase 24 Breakdown by Source (`8,821` Schema-Validated Records / `5,510` Promoted Candidates)

#### Schema-Validated Records (`valid_roles_by_source`)
| Role Category | Arbeitnow | Ashby | Greenhouse | Lever | Remotive | Total |
|---|---:|---:|---:|---:|---:|---:|
| `Software Engineering` | 136 | 109 | 888 | 225 | 4 | **1,362** |
| `Technical Support` | 63 | 31 | 814 | 21 | 0 | **929** |
| `Product & Technical Management` | 94 | 49 | 505 | 95 | 0 | **743** |
| `Data & Analytics` | 82 | 25 | 311 | 77 | 1 | **496** |
| `Cybersecurity` | 19 | 9 | 134 | 34 | 0 | **196** |
| `DevOps & Cloud` | 33 | 16 | 92 | 32 | 0 | **173** |
| `IT & Infrastructure` | 24 | 2 | 31 | 4 | 0 | **61** |
| `QA & Testing` | 13 | 0 | 14 | 11 | 0 | **38** |
| `Non-Technical` | 381 | 308 | 2,199 | 278 | 5 | **3,171** |
| `Unknown` | 624 | 78 | 678 | 268 | 4 | **1,652** |
| **Total Schema-Validated** | **1,469** | **627** | **5,666** | **1,045** | **14** | **8,821** |

#### Promoted Candidate Pool (`promoted_roles_by_source`)
| Source | Confirmed Tech Roles | `Unknown` Remaining | Total Promoted | `Unknown` Share |
|---|---:|---:|---:|---:|
| `greenhouse` | 2,687 | 674 | 3,361 | 20.1% |
| `arbeitnow` | 451 | 620 | 1,071 | 57.9% |
| `lever` | 490 | 267 | 757 | 35.3% |
| `ashby` | 241 | 78 | 319 | 24.5% |
| `remotive` | 0 | 2 | 2 | 100.0% |
| **Total** | **3,869** | **1,641** | **5,510** | **29.8%** |

*(Note: In Remotive `software-dev`, 12 of 14 fetched records were already present in Neon Core from Phase 21/pilot or excluded as non-technical, leaving 2 `Unknown` Remotive records in the unpromoted pool.)*

---

## 4. Manual Review Sample of Remaining `UNKNOWN` Records

Eighteen remaining `RoleCategory.UNKNOWN` candidate payloads were sampled directly from the live dry-run across sources:
- **Hybrid / Enablement roles conservatively held `UNKNOWN`:** `Customer Enablement Architect` (Databricks / `Education & Training`), `Deployment Strategist, FDE` (Databricks / `Professional Services Operations`), `Product Support Specialist` (Linear / `GTM`), `Werkstudent Technische Dokumentation` (Arbeitnow).
- **Non-software / ops / commercial roles held `UNKNOWN` (excluded from controlled batch):** `APJ Manufacturing & Automotive Industry GTM Leader`, `AI Transformation Leader` (Go To Market), `Cluster Head (Security & Investigation)`, `Cluster Head - Last Mile`, `Deal Desk`, `Freelance Writer` (`Writing`), `US Remote Patient Care Advocate (Customer Service)`, `Assistant Program Manager – Fulfilment & Experience`.
- **Gate implication:** Leaving ambiguous titles `UNKNOWN` rather than forcing classification guarantees `0` unvetted `UNKNOWN` jobs enter the Phase 24 controlled batch (`1,641` `UNKNOWN` records rejected cleanly by [batch_selector.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/batch_selector.py)).
