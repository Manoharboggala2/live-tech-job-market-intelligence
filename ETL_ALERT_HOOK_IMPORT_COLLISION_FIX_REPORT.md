# ETL Alert Hook Import Collision Fix Report

**Status:** Fixed and verified locally (no Neon writes, no ETL execution, no deployments, no Git push).

---

## 1. Root Cause

Both `etl/` and `backend/` define top-level packages named `app`. When the ETL pipeline runs, `sys.modules["app"]` is bound to `etl/app`. Previously, `etl/app/pipeline/alert_hook.py` called `_ensure_backend_on_path()` and attempted:

```python
from app.services.alert_evaluator import AlertEvaluator
from app.services.email_provider import MockEmailProvider, SmtpEmailProvider
```

Because `sys.modules["app"]` already pointed to `etl/app`, Python resolved `app.services.*` against `etl/app` and raised `ModuleNotFoundError`. In addition, `backend/app/services/alert_evaluator.py` imported `app.services.skill_match`, which pulls in `app.models.skill_match` / `app.repositories.skill_match` / `psycopg_pool` (not installed in `etl/requirements.txt`).

---

## 2. Implementation

1. **Isolated Module Loader in [alert_hook.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/alert_hook.py):**
   - Replaced `_ensure_backend_on_path()` with `_load_backend_service_module(module_name, filename)` using `importlib.util.spec_from_file_location` (matching `etl/app/transformers/experience.py`), loading `email_provider.py` (`_shared_backend_email_provider`) and `alert_evaluator.py` (`_shared_backend_alert_evaluator`) without touching `sys.modules["app"]`.
   - Preserved `persisted_changed_job_ids` new-job-only evaluation, `tables_ready()` Migration 007 check, non-fatal `try ... except` isolation, and the existing GitHub Actions schedule.

2. **Package-Aware Standalone Support in [alert_evaluator.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/alert_evaluator.py):**
   - When `__package__` starts with `"app."` (normal FastAPI backend execution), imports `app.services.email_provider` and `app.services.skill_match` unchanged.
   - When loaded standalone via `importlib` from ETL (`__package__` empty), loads sibling `email_provider.py` via `importlib.util.spec_from_file_location` and uses a pure-Python `compute_skill_match` helper with identical rounding/matching semantics and zero FastAPI/`psycopg_pool` dependencies.

---

## 3. Regression Tests & Verification Results

Added regression coverage in [test_alert_hook.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_alert_hook.py) verifying all five scenarios:
1. Alert tables exist with `sys.modules["app"]` bound to `etl/app` (reproducing the collision preconditions): `sys.modules["app"]` remains `etl/app`, notification + mock email deliveries are recorded, and `conn.commit()` is called.
2. Alert tables missing (`migration_007_not_applied`).
3. No changed jobs (`no_changed_jobs`).
4. Backend evaluator missing (`FileNotFoundError` caught non-fatally).
5. Unexpected DB/cursor error (`RuntimeError` caught non-fatally without interrupting job collection).

### Suite Results
- **ETL (`python -m compileall etl\app -q` + `pytest etl\tests -q`):** **258 passed** (0 failed, 1 warning) in `3.92s`.
- **Backend (`python -m compileall backend\app -q` + `pytest backend\tests -v`):** **60 passed** (0 failed, 3 warnings) in `9.84s`.

---

## 4. Remaining Risks

- Live end-to-end execution against Neon still requires applying Migration `007` (`sql/postgresql/09_migrations/007_create_job_alerts_notifications.sql`) and pushing the local Release 30.2–30.6 changes to `origin/main`.
