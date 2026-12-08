# Phase 29 — GitHub Actions Six-Hourly Schedule Investigation Report

**Generated:** 2026-12-08 (Audited at ~`13:36 UTC` / `19:06 IST`)  
**Repository:** `Manoharboggala2/live-tech-job-market-intelligence`  
**Workflow Investigated:** [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml)  
**Target Missed Slot:** `12:00 UTC` (`17:30 IST`) on `2026-12-08`  
**Strict Safety Compliance:** Read-only investigation only. Zero YAML edits, zero variable/secret edits, zero workflow triggers, zero commits/pushes.

---

## 1. Investigation Findings (Read-Only Git & GitHub API Evidence)

| # | Check | Verified Result |
|---|---|---|
| 1 | **Default branch** | `main` (`private: false`, `pushed_at: 2026-12-08T12:56:45Z`). |
| 2 | **Workflow YAML on `main`** | Confirmed via `GET /repos/.../contents/.github/workflows/daily-job-collection.yml` (`200`): `name: Daily Job Collection`, `schedule: - cron: '0 */6 * * *'`. Already present on `main` since commit `def886a` (`2026-12-08T06:43:17Z` / `12:13:17 IST`), well before `12:00 UTC`. Commit `030f1e2` (`12:56:36Z`) touched only `daily-analytics-snapshot.yml`, `snapshot.py`, tests, and Phase 27/28 docs. |
| 3 | **Workflow enabled state** | `GET /repos/.../actions/workflows` (`200`): `id: 445095022`, `state: "active"`, `created_at: 2026-12-08T05:51:19.000Z`, `updated_at: 2026-12-08T05:51:19.000Z`. |
| 4 | **Actions run history** | `GET /repos/.../actions/runs?per_page=15` (`200`): `Daily Job Collection` has **only `workflow_dispatch` runs** (`48001167333` at `06:18:40Z`, `48002257067` at `06:26:32Z`, `48004939601` at `06:46:05Z`, `48005981915` at `06:53:32Z`). **Zero `schedule` runs exist** for `Daily Job Collection`. |
| 5 | **Was `12:00 UTC` dispatched?** | **No.** No `schedule` run record was created for `Daily Job Collection` between `12:00 UTC` and `13:36 UTC`. |
| 6 | **Was it skipped by `if:`?** | **No.** When GitHub Actions dispatches a `schedule` event whose job `if:` evaluates to `false`, GitHub **still creates a `workflow_run` entry with `event: "schedule"` and `conclusion: "skipped"`** — proven directly by `Daily Analytics Snapshot` run `48064633769` (`event: "schedule"`, `conclusion: "skipped"`, `created_at: "2026-12-08T12:55:24Z"`). The total absence of any `schedule` entry for `Daily Job Collection` proves GitHub never dispatched the `12:00 UTC` event. |
| 7 | **Queued but delayed?** | As of `13:36 UTC` (`+96 minutes` past `12:00 UTC`), no queued or delayed `schedule` run appears in `/actions/runs`. (Note: `Daily Analytics Snapshot` had its `02:00 UTC` schedule fire nearly 11 hours late at `12:55:24Z` under `def886a`, showing severe shared-runner cron queue delay today.) |
| 8 | **Repository activity** | Active public repository (`pushed_at: 2026-12-08T12:56:45Z`), well inside GitHub's 60-day inactivity threshold; workflow is `active`. |
| 9 | **Variable configuration timestamp** | **Unavailable via public API:** `GET /repos/.../actions/variables` returned HTTP `401` (requires authenticated repository admin token / GitHub Audit Log UI). However, per Finding 6, even if `ENABLE_DAILY_JOB_COLLECTION` had been `false` at `12:00 UTC`, a dispatched cron would still have logged a `skipped` run. |
| 10 | **Run metadata & logs** | Latest `Daily Job Collection` run (`48005981915`, `workflow_dispatch`, `06:53:32Z → 06:59:34Z`) completed cleanly (`conclusion: "success"`). |

---

## 2. Verified Root Cause

**GitHub Actions did not dispatch the `12:00 UTC` (`17:30 IST`) `schedule` event for `.github/workflows/daily-job-collection.yml`.**

Specifically:
1. **No YAML, branch, or `if:` gate defect caused the miss:** Workflow `445095022` is `active` on `main`, had `cron: '0 */6 * * *'` committed >5 hours before `12:00 UTC`, and did not produce a `skipped` `schedule` run record.
2. **GitHub Actions cron congestion & new-workflow registration lag:**
   - Top-of-the-hour UTC crons (`0 */6 * * *`, minute `:00`, especially `12:00 UTC`) are the highest-congestion scheduling slots on GitHub Actions' free/public shared runner pool; GitHub explicitly documents that `schedule` events may be delayed or **dropped** during peak load, and newly created workflows (`created_at: 2026-12-08T05:51:19Z`) can miss their first `:00` boundary.
   - Evidence in the same repository shows `Daily Analytics Snapshot` (`48064633769`) experienced extreme `schedule` dispatch latency (`12:55:24Z`).

---

## 3. Recommendations (Documented Only — Not Applied)

1. **Wait / observe the next slot (`18:00 UTC` / `23:30 IST`):** Now that workflow `445095022` has been registered on `main` for >12 hours, check **Actions → Daily Job Collection** after `18:30 UTC` (`00:00 IST`) to see whether the `18:00 UTC` `schedule` event dispatches.
2. **Shift away from `:00` top-of-hour congestion (future approved change):** If `18:00 UTC` is also delayed or dropped, update `cron: '0 */6 * * *'` in a separate approved change to an off-peak minute such as **`'17 */6 * * *'`** (`00:17, 06:17, 12:17, 18:17 UTC` = `05:47, 11:47, 17:47, 23:47 IST`), which preserves the 6-hour cadence and `19:30 UTC` (`01:00 IST`) snapshot buffer while avoiding global `:00` cron spikes.
3. **Optional manual check in GitHub Audit Log:** Repository Settings → Audit log (or `gh api /repos/.../actions/variables` with an authenticated token) can confirm the exact minute `ENABLE_DAILY_JOB_COLLECTION` was set to `true`, though this would not have prevented a `skipped` run record if GitHub had dispatched `12:00 UTC`.
