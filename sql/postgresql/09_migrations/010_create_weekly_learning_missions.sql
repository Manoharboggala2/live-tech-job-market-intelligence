-- Phase 2A: Weekly Learning Missions Database Foundation, Taxonomy Seed, and Curated Catalogue.
-- NOTE: Local migration file prepared for review; NOT applied to live Neon.
-- Safe & idempotent: uses CREATE TABLE/INDEX IF NOT EXISTS and ON CONFLICT UPSERTs.
-- Keeps existing public.career_missions (Migration 009) untouched.

-- ============================================================================
-- 1. TAXONOMY: CATEGORIES & TECHNOLOGIES
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.learning_categories (
    category_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug        VARCHAR(64) NOT NULL,
    name        VARCHAR(120) NOT NULL,
    description TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_learning_categories_slug UNIQUE (slug),
    CONSTRAINT ck_learning_categories_sort_nonneg CHECK (sort_order >= 0)
);

CREATE INDEX IF NOT EXISTS idx_learning_categories_active_sort
    ON public.learning_categories (is_active, sort_order, name);

CREATE TABLE IF NOT EXISTS public.learning_technologies (
    technology_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category_id        UUID NOT NULL REFERENCES public.learning_categories(category_id) ON DELETE RESTRICT,
    canonical_skill_id BIGINT REFERENCES public.skills(skill_id) ON DELETE SET NULL,
    slug               VARCHAR(64) NOT NULL,
    name               VARCHAR(120) NOT NULL,
    description        TEXT,
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_learning_technologies_slug UNIQUE (slug),
    CONSTRAINT uq_learning_technologies_cat_slug UNIQUE (category_id, slug),
    CONSTRAINT uq_learning_technologies_tech_cat UNIQUE (technology_id, category_id)
);

CREATE INDEX IF NOT EXISTS idx_learning_technologies_skill_id
    ON public.learning_technologies (canonical_skill_id)
    WHERE canonical_skill_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_learning_technologies_cat_active
    ON public.learning_technologies (category_id, is_active, name);

-- ============================================================================
-- 2. USER LEARNING PREFERENCES (NORMALISED)
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.user_learning_preferences (
    user_id               UUID PRIMARY KEY REFERENCES public.users(user_id) ON DELETE CASCADE,
    learning_mode         VARCHAR(20) NOT NULL DEFAULT 'blended',
    daily_minutes         INTEGER NOT NULL DEFAULT 30,
    difficulty_preference VARCHAR(20) NOT NULL DEFAULT 'adaptive',
    created_at            TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_user_learning_pref_mode CHECK (
        learning_mode IN ('recommended', 'custom', 'blended')
    ),
    CONSTRAINT ck_user_learning_pref_minutes CHECK (
        daily_minutes IN (15, 30, 45, 60)
    ),
    CONSTRAINT ck_user_learning_pref_difficulty CHECK (
        difficulty_preference IN ('adaptive', 'beginner', 'intermediate', 'advanced')
    )
);

CREATE TABLE IF NOT EXISTS public.user_learning_technologies (
    user_id       UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    technology_id UUID NOT NULL REFERENCES public.learning_technologies(technology_id) ON DELETE CASCADE,
    priority      SMALLINT NOT NULL DEFAULT 1,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, technology_id),
    CONSTRAINT ck_user_learning_tech_priority CHECK (priority BETWEEN 1 AND 5)
);

CREATE INDEX IF NOT EXISTS idx_user_learning_tech_user
    ON public.user_learning_technologies (user_id, priority DESC);

-- ============================================================================
-- 3. CURATED MISSION CATALOGUE
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.mission_templates (
    template_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug                VARCHAR(100) NOT NULL,
    category_id         UUID NOT NULL REFERENCES public.learning_categories(category_id) ON DELETE RESTRICT,
    technology_id       UUID NOT NULL REFERENCES public.learning_technologies(technology_id) ON DELETE RESTRICT,
    title               VARCHAR(180) NOT NULL,
    description         TEXT NOT NULL,
    mission_type        VARCHAR(40) NOT NULL,
    difficulty          VARCHAR(20) NOT NULL,
    estimated_minutes   INTEGER NOT NULL,
    learning_objectives JSONB NOT NULL DEFAULT '[]'::jsonb,
    prerequisites       JSONB NOT NULL DEFAULT '[]'::jsonb,
    instructions_md     TEXT NOT NULL,
    hints               JSONB NOT NULL DEFAULT '[]'::jsonb,
    resources           JSONB NOT NULL DEFAULT '[]'::jsonb,
    acceptance_criteria JSONB NOT NULL DEFAULT '[]'::jsonb,
    evaluation_mode     VARCHAR(32) NOT NULL,
    evaluation_config   JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_weekly_project   BOOLEAN NOT NULL DEFAULT FALSE,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_mission_templates_slug UNIQUE (slug),
    CONSTRAINT fk_mission_templates_tech_cat
        FOREIGN KEY (technology_id, category_id)
        REFERENCES public.learning_technologies(technology_id, category_id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_mission_templates_type CHECK (
        mission_type IN (
            'coding', 'dsa', 'sql', 'frontend', 'backend', 'debugging',
            'cloud', 'devops', 'ai_ml', 'deep_learning', 'rag',
            'system_design', 'github_project', 'quiz'
        )
    ),
    CONSTRAINT ck_mission_templates_difficulty CHECK (
        difficulty IN ('beginner', 'intermediate', 'advanced')
    ),
    CONSTRAINT ck_mission_templates_minutes CHECK (
        estimated_minutes BETWEEN 5 AND 240
    ),
    CONSTRAINT ck_mission_templates_eval_mode CHECK (
        evaluation_mode IN (
            'deterministic_quiz',
            'structured_rubric',
            'self_report_evidence',
            'deferred_sandbox'
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_mission_templates_lookup
    ON public.mission_templates (technology_id, difficulty, estimated_minutes)
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_mission_templates_cat_active
    ON public.mission_templates (category_id, is_active, difficulty);

-- ============================================================================
-- 4. WEEKLY PLANS, ASSIGNMENTS, SUBMISSIONS & SKILL EVIDENCE
-- Composite FKs (plan_id, user_id) and (assignment_id, user_id) enforce strict
-- user ownership at the database level so cross-user references are impossible.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.weekly_learning_plans (
    plan_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    week_start        DATE NOT NULL,
    week_end          DATE NOT NULL,
    daily_minutes     INTEGER NOT NULL,
    learning_mode     VARCHAR(20) NOT NULL,
    weekly_objectives JSONB NOT NULL DEFAULT '[]'::jsonb,
    joined_midweek    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_weekly_learning_plans_user_week UNIQUE (user_id, week_start),
    CONSTRAINT uq_weekly_learning_plans_plan_user UNIQUE (plan_id, user_id),
    CONSTRAINT ck_weekly_learning_plans_monday CHECK (EXTRACT(ISODOW FROM week_start) = 1),
    CONSTRAINT ck_weekly_learning_plans_bounds CHECK (week_end = week_start + 6),
    CONSTRAINT ck_weekly_learning_plans_minutes CHECK (daily_minutes IN (15, 30, 45, 60)),
    CONSTRAINT ck_weekly_learning_plans_mode CHECK (
        learning_mode IN ('recommended', 'custom', 'blended')
    )
);

CREATE TABLE IF NOT EXISTS public.mission_assignments (
    assignment_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id           UUID NOT NULL,
    user_id           UUID NOT NULL,
    template_id       UUID NOT NULL REFERENCES public.mission_templates(template_id) ON DELETE RESTRICT,
    scheduled_date    DATE NOT NULL,
    day_index         SMALLINT NOT NULL,
    is_weekly_project BOOLEAN NOT NULL DEFAULT FALSE,
    source_reason     VARCHAR(32) NOT NULL,
    status            VARCHAR(24) NOT NULL DEFAULT 'assigned',
    attempts_count    INTEGER NOT NULL DEFAULT 0,
    completed_at      TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_mission_assignments_plan_user
        FOREIGN KEY (plan_id, user_id)
        REFERENCES public.weekly_learning_plans(plan_id, user_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_mission_assignments_plan_template UNIQUE (plan_id, template_id),
    CONSTRAINT uq_mission_assignments_assign_user UNIQUE (assignment_id, user_id),
    CONSTRAINT ck_mission_assignments_day CHECK (day_index BETWEEN 1 AND 7),
    CONSTRAINT ck_mission_assignments_attempts CHECK (attempts_count >= 0),
    CONSTRAINT ck_mission_assignments_reason CHECK (
        source_reason IN ('role_gap', 'market_demand', 'user_selected', 'adaptive_review')
    ),
    CONSTRAINT ck_mission_assignments_status CHECK (
        status IN ('assigned', 'in_progress', 'submitted', 'verified', 'self_completed', 'skipped', 'expired')
    )
);

CREATE INDEX IF NOT EXISTS idx_mission_assignments_user_date_status
    ON public.mission_assignments (user_id, scheduled_date, status);

CREATE INDEX IF NOT EXISTS idx_mission_assignments_plan_day
    ON public.mission_assignments (plan_id, day_index);

CREATE INDEX IF NOT EXISTS idx_mission_assignments_user_template_status
    ON public.mission_assignments (user_id, template_id, status);

CREATE TABLE IF NOT EXISTS public.mission_submissions (
    submission_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id     UUID NOT NULL,
    user_id           UUID NOT NULL,
    attempt_number    INTEGER NOT NULL,
    submission_type   VARCHAR(32) NOT NULL,
    payload           JSONB NOT NULL DEFAULT '{}'::jsonb,
    evaluation_status VARCHAR(24) NOT NULL DEFAULT 'pending',
    execution_status  VARCHAR(24),
    execution_job_id  VARCHAR(128),
    execution_provider VARCHAR(40),
    idempotency_key   VARCHAR(128),
    score             NUMERIC(5, 2),
    feedback          JSONB NOT NULL DEFAULT '{}'::jsonb,
    evaluated_at      TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_mission_submissions_assign_user
        FOREIGN KEY (assignment_id, user_id)
        REFERENCES public.mission_assignments(assignment_id, user_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_mission_submissions_assign_attempt UNIQUE (assignment_id, attempt_number),
    CONSTRAINT uq_mission_submissions_sub_user UNIQUE (submission_id, user_id),
    CONSTRAINT uq_mission_submissions_sub_assign_user UNIQUE (submission_id, assignment_id, user_id),
    CONSTRAINT uq_mission_submissions_user_idempotency UNIQUE (user_id, assignment_id, idempotency_key),
    CONSTRAINT ck_mission_submissions_attempt CHECK (attempt_number >= 1),
    CONSTRAINT ck_mission_submissions_type CHECK (
        submission_type IN ('quiz', 'code', 'sql', 'url', 'design_doc', 'self_report')
    ),
    CONSTRAINT ck_mission_submissions_eval_status CHECK (
        evaluation_status IN ('pending', 'passed', 'failed', 'needs_review', 'error')
    ),
    CONSTRAINT ck_mission_submissions_exec_status CHECK (
        execution_status IS NULL OR execution_status IN (
            'queued', 'running', 'passed', 'failed', 'timed_out', 'rejected', 'infrastructure_error'
        )
    ),
    CONSTRAINT ck_mission_submissions_score CHECK (
        score IS NULL OR (score >= 0 AND score <= 100)
    )
);

CREATE INDEX IF NOT EXISTS idx_mission_submissions_user_assign
    ON public.mission_submissions (user_id, assignment_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_mission_submissions_exec_job
    ON public.mission_submissions (execution_job_id)
    WHERE execution_job_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.user_skill_evidence (
    evidence_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    skill_id       BIGINT NOT NULL REFERENCES public.skills(skill_id) ON DELETE RESTRICT,
    assignment_id  UUID NOT NULL,
    submission_id  UUID NOT NULL,
    evidence_level VARCHAR(24) NOT NULL,
    difficulty     VARCHAR(20) NOT NULL,
    verified_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_user_skill_evidence_assign_user
        FOREIGN KEY (assignment_id, user_id)
        REFERENCES public.mission_assignments(assignment_id, user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_user_skill_evidence_sub_user
        FOREIGN KEY (submission_id, user_id)
        REFERENCES public.mission_submissions(submission_id, user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_user_skill_evidence_sub_assign_user
        FOREIGN KEY (submission_id, assignment_id, user_id)
        REFERENCES public.mission_submissions(submission_id, assignment_id, user_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_user_skill_evidence_sub_skill UNIQUE (submission_id, skill_id),
    CONSTRAINT ck_user_skill_evidence_level CHECK (
        evidence_level IN ('self_reported', 'automated_verified', 'project_verified')
    ),
    CONSTRAINT ck_user_skill_evidence_difficulty CHECK (
        difficulty IN ('beginner', 'intermediate', 'advanced')
    )
);

CREATE INDEX IF NOT EXISTS idx_user_skill_evidence_user_skill
    ON public.user_skill_evidence (user_id, skill_id, evidence_level);

-- ============================================================================
-- 5. SEED 14 TAXONOMY CATEGORIES (IDEMPOTENT UPSERT)
-- ============================================================================

INSERT INTO public.learning_categories (slug, name, description, sort_order)
VALUES
    ('programming-dsa', 'Programming & DSA', 'Core programming languages, data structures, and algorithmic problem solving.', 1),
    ('frontend', 'Frontend Development', 'Modern web UI, React, TypeScript, accessibility, and frontend architecture.', 2),
    ('backend', 'Backend Development', 'APIs, validation, authentication, services, and distributed backend systems.', 3),
    ('databases', 'Databases', 'Relational modeling, SQL querying, indexing, transactions, and NoSQL.', 4),
    ('cloud', 'Cloud Computing', 'Cloud infrastructure, IAM, networking, serverless, and managed services.', 5),
    ('devops', 'DevOps', 'Containers, orchestration, Linux, CI/CD pipelines, and observability.', 6),
    ('ai-ml', 'AI & Machine Learning', 'Supervised/unsupervised ML, feature engineering, and model evaluation.', 7),
    ('deep-learning', 'Deep Learning', 'Neural networks, PyTorch, TensorFlow, training, and fine-tuning.', 8),
    ('generative-ai', 'Generative AI', 'LLMs, prompt engineering, structured outputs, and model evaluation.', 9),
    ('rag', 'Retrieval-Augmented Generation', 'Embeddings, vector databases, chunking, reranking, and RAG evaluation.', 10),
    ('ai-agents', 'AI Agents', 'Tool calling, multi-step workflows, memory, and agent safety.', 11),
    ('system-design', 'System Design & Software Architecture', 'Scalability, caching, consistency, queues, and architectural trade-offs.', 12),
    ('software-engineering', 'Software Engineering', 'Testing, debugging, security, Git workflows, and design patterns.', 13),
    ('data-engineering', 'Data Engineering', 'ETL pipelines, orchestration, data warehouses, and batch/stream processing.', 14)
ON CONFLICT (slug) DO UPDATE SET
    name        = EXCLUDED.name,
    description = EXCLUDED.description,
    sort_order  = EXCLUDED.sort_order,
    updated_at  = CURRENT_TIMESTAMP;

-- ============================================================================
-- 6. SEED LAUNCH TECHNOLOGIES (4 LAUNCH CATEGORIES)
-- Maps canonical_skill_id dynamically from public.skills by exact name match;
-- leaves canonical_skill_id NULL when no verified canonical skill exists.
-- ============================================================================

WITH tech_seed(category_slug, slug, name, canonical_skill_name, description) AS (
    VALUES
        ('programming-dsa', 'java', 'Java', 'Java', 'Object-oriented programming, collections, and DSA in Java.'),
        ('programming-dsa', 'python', 'Python', 'Python', 'Pythonic problem solving, data structures, and algorithms.'),
        ('programming-dsa', 'javascript', 'JavaScript', 'JavaScript', 'Modern ES6+ problem solving and async fundamentals.'),
        ('backend', 'fastapi', 'FastAPI', 'FastAPI', 'High-performance async Python APIs with Pydantic validation.'),
        ('backend', 'spring-boot', 'Spring Boot', 'Spring Boot', 'Enterprise Java REST services, DI, and persistence.'),
        ('backend', 'nodejs', 'Node.js', 'Node.js', 'Event-driven backend services and Express/Fastify APIs.'),
        ('databases', 'postgresql', 'PostgreSQL', 'PostgreSQL', 'Advanced SQL, indexing, CTEs, and ACID transactions.'),
        ('databases', 'mysql', 'MySQL', 'MySQL', 'Relational querying, InnoDB indexing, and schema design.'),
        ('generative-ai', 'llms', 'LLMs', NULL, 'Large language model fundamentals, tokens, and structured outputs.'),
        ('generative-ai', 'prompt-engineering', 'Prompt Engineering', NULL, 'Systematic prompting, few-shot design, and evaluation.'),
        ('rag', 'embeddings', 'Embeddings', NULL, 'Dense vector representations and semantic similarity.'),
        ('rag', 'vector-databases', 'Vector Databases', NULL, 'ANN indexing, metadata filtering, and hybrid vector search.'),
        ('rag', 'rag-pipelines', 'RAG', NULL, 'Document chunking, retrieval, reranking, and grounded generation.')
)
INSERT INTO public.learning_technologies (category_id, canonical_skill_id, slug, name, description)
SELECT lc.category_id,
       s.skill_id,
       ts.slug,
       ts.name,
       ts.description
FROM tech_seed ts
JOIN public.learning_categories lc ON lc.slug = ts.category_slug
LEFT JOIN public.skills s
       ON ts.canonical_skill_name IS NOT NULL
      AND s.is_active = TRUE
      AND LOWER(s.name) = LOWER(ts.canonical_skill_name)
ON CONFLICT (slug) DO UPDATE SET
    category_id        = EXCLUDED.category_id,
    canonical_skill_id = EXCLUDED.canonical_skill_id,
    name               = EXCLUDED.name,
    description        = EXCLUDED.description,
    updated_at         = CURRENT_TIMESTAMP;

-- ============================================================================
-- 7. SEED 24 CURATED LAUNCH MISSION TEMPLATES (6 PER LAUNCH CATEGORY)
-- ============================================================================

WITH mission_seed(
    slug, category_slug, tech_slug, title, description, mission_type, difficulty,
    estimated_minutes, objectives, prereqs, instructions_md, hints, resources,
    criteria, eval_mode, eval_config, is_weekly_project
) AS (
    VALUES
    -- Programming & DSA (6)
    (
        'dsa-py-two-sum-hashmap', 'programming-dsa', 'python',
        'Two Sum with O(n) HashMap Lookup',
        'Solve the classic pair-sum problem in linear time using a dictionary.',
        'dsa', 'beginner', 25,
        '["Use hash maps for O(1) complement lookup","Handle duplicate values without reusing the same index"]'::jsonb,
        '["Python lists and dictionaries"]'::jsonb,
        'Implement `two_sum(nums: list[int], target: int) -> tuple[int, int]` returning indices of two numbers adding up to `target` without using nested loops.',
        '["Store value -> index as you iterate once","Check (target - num) before inserting current num"]'::jsonb,
        '["https://docs.python.org/3/tutorial/datastructures.html#dictionaries"]'::jsonb,
        '["O(n) time complexity","Handles negative numbers and duplicates","Passes edge cases with 2 elements"]'::jsonb,
        'deferred_sandbox', '{"language":"python","supported_languages":["python","javascript","java"],"test_suite":"two_sum_v1","pass_score":100,"hidden_tests":[{"id":"t1","input":{"nums":[2,7,11,15],"target":9},"expected":[0,1]},{"id":"t2","input":{"nums":[3,3],"target":6},"expected":[0,1]},{"id":"t3","input":{"nums":[-3,4,3,90],"target":0},"expected":[0,2]}]}'::jsonb, FALSE
    ),
    (
        'dsa-js-valid-anagram', 'programming-dsa', 'javascript',
        'Frequency Counting: Valid Anagram in JavaScript',
        'Compare character frequencies efficiently using a Map or fixed-size array.',
        'dsa', 'beginner', 20,
        '["Normalize string frequency counting","Analyze O(n) time and O(1) alphabet space"]'::jsonb,
        '["JavaScript strings and Map"]'::jsonb,
        'Write `isAnagram(s, t)` returning `true` if `t` is an anagram of `s` and `false` otherwise.',
        '["Return false immediately when lengths differ","Decrement counts while scanning the second string"]'::jsonb,
        '["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Map"]'::jsonb,
        '["O(n) time","No sorting-based O(n log n) shortcut","Handles empty and single-char inputs"]'::jsonb,
        'deferred_sandbox', '{"language":"javascript","function_name":"isAnagram","test_suite":"valid_anagram_v1","pass_score":100,"hidden_tests":[{"id":"t1","input":{"s":"anagram","t":"nagaram"},"expected":true},{"id":"t2","input":{"s":"rat","t":"car"},"expected":false},{"id":"t3","input":{"s":"","t":""},"expected":true},{"id":"t4","input":{"s":"a","t":"a"},"expected":true},{"id":"t5","input":{"s":"a","t":"b"},"expected":false}]}'::jsonb, FALSE
    ),
    (
        'dsa-java-two-pointers-palindrome', 'programming-dsa', 'java',
        'Two-Pointer String Validation in Java',
        'Use inward two pointers to validate alphanumeric palindromes in O(1) extra space.',
        'dsa', 'intermediate', 30,
        '["Apply two-pointer traversal","Skip non-alphanumeric characters cleanly"]'::jsonb,
        '["Java Character utilities and loops"]'::jsonb,
        'Implement `boolean isPalindrome(String s)` ignoring case and non-alphanumeric characters without allocating a reversed copy.',
        '["Use Character.isLetterOrDigit","Compare Character.toLowerCase on left and right"]'::jsonb,
        '["https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/lang/Character.html"]'::jsonb,
        '["O(n) time and O(1) auxiliary space","Handles punctuation and mixed case"]'::jsonb,
        'deferred_sandbox', '{"language":"java","test_suite":"valid_palindrome_v1"}'::jsonb, FALSE
    ),
    (
        'dsa-py-sliding-window-substring', 'programming-dsa', 'python',
        'Longest Substring Without Repeating Characters',
        'Maintain a dynamic sliding window over a stream of characters.',
        'dsa', 'intermediate', 40,
        '["Maintain left/right window invariants","Jump left pointer using last-seen index map"]'::jsonb,
        '["Two pointers","Hash maps"]'::jsonb,
        'Implement `length_of_longest_substring(s: str) -> int` in O(n) time.',
        '["Ensure left never moves backward: left = max(left, seen[ch] + 1)"]'::jsonb,
        '["https://docs.python.org/3/library/stdtypes.html#str"]'::jsonb,
        '["O(n) worst-case time","Handles empty string and all-unique strings"]'::jsonb,
        'deferred_sandbox', '{"language":"python","test_suite":"longest_substring_v1"}'::jsonb, FALSE
    ),
    (
        'dsa-complexity-quiz', 'programming-dsa', 'python',
        'Algorithmic Complexity & Data Structure Selection Quiz',
        'Evaluate time/space trade-offs across arrays, hash maps, heaps, and trees.',
        'quiz', 'beginner', 15,
        '["Identify amortized O(1) vs worst-case O(n) operations","Select appropriate data structures for latency constraints"]'::jsonb,
        '["Big-O notation basics"]'::jsonb,
        'Answer 4 multiple-choice questions on HashMap collisions, sliding window bounds, and heap operations.',
        '["Consider worst-case hash collision complexity"]'::jsonb,
        '["https://wiki.python.org/moin/TimeComplexity"]'::jsonb,
        '["Score >= 75% across all 4 questions"]'::jsonb,
        'deterministic_quiz', '{"pass_score":75,"questions":[{"id":"q1","order":1,"prompt":"What is the average-case time complexity of looking up a key in a Python dict or Java HashMap?","context":"Consider well-distributed hash functions.","choices":[{"id":"a","text":"O(log n)"},{"id":"b","text":"O(1) amortized"},{"id":"c","text":"O(n)"},{"id":"d","text":"O(n log n)"}],"correct":"b"},{"id":"q2","order":2,"prompt":"When all keys collide into the same bucket in a hash table using chaining, what does lookup time degrade to?","choices":[{"id":"a","text":"O(1)"},{"id":"b","text":"O(log log n)"},{"id":"c","text":"O(n)"},{"id":"d","text":"O(n^2)"}],"correct":"c"},{"id":"q3","order":3,"prompt":"In a sliding-window substring algorithm, why should the left pointer never move backward?","choices":[{"id":"a","text":"To preserve O(n) total pointer movement across the string"},{"id":"b","text":"Because Python strings are immutable"},{"id":"c","text":"To avoid hash collisions"},{"id":"d","text":"Because the right pointer moves backward instead"}],"correct":"a"},{"id":"q4","order":4,"prompt":"Which data structure best supports repeatedly extracting the smallest element in O(log n) time while inserting in O(log n) time?","choices":[{"id":"a","text":"Singly linked list"},{"id":"b","text":"Unsorted array"},{"id":"c","text":"Stack"},{"id":"d","text":"Binary min-heap"}],"correct":"d"}]}'::jsonb, FALSE
    ),
    (
        'dsa-java-lru-cache-project', 'programming-dsa', 'java',
        'Weekly Mini-Project: Thread-Safe LRU Cache',
        'Design and implement an O(1) LRU Cache backed by a HashMap and doubly linked list.',
        'github_project', 'advanced', 60,
        '["Combine HashMap and doubly linked list for O(1) get/put","Document concurrency trade-offs"]'::jsonb,
        '["Java OOP","HashMap internals"]'::jsonb,
        'Build an `LRUCache<K, V>` repository with unit tests covering eviction order, capacity 1, and concurrent reads.',
        '["Use sentinel head/tail nodes to simplify unlink/insert"]'::jsonb,
        '["https://docs.oracle.com/javase/8/docs/api/java/util/LinkedHashMap.html"]'::jsonb,
        '["GitHub repo URL submitted","O(1) get and put verified by unit tests","Edge cases documented"]'::jsonb,
        'self_report_evidence', '{"required_fields":["repo_url","summary"]}'::jsonb, TRUE
    ),

    -- Backend Development (6)
    (
        'be-fastapi-pydantic-validation', 'backend', 'fastapi',
        'Strict Request Validation with FastAPI & Pydantic v2',
        'Build a typed POST endpoint rejecting malformed payloads with structured 422 errors.',
        'backend', 'beginner', 25,
        '["Define Pydantic Field constraints and custom validators","Return clean HTTP 422 responses"]'::jsonb,
        '["Python type hints"]'::jsonb,
        'Design a `JobAlertCreateRequest` schema validating non-empty titles, country ISO codes, and percentage bounds `[0, 100]`.',
        '["Use Annotated/Field(min_length=..., ge=..., le=...)"]'::jsonb,
        '["https://fastapi.tiangolo.com/tutorial/body/"]'::jsonb,
        '["Rejects invalid ISO codes","Enforces numeric bounds","Zero raw dict parsing"]'::jsonb,
        'structured_rubric', '{"checklist":["field_bounds","custom_validator","status_422"]}'::jsonb, FALSE
    ),
    (
        'be-nodejs-error-middleware', 'backend', 'nodejs',
        'Centralized Error Handling & Correlation IDs in Node.js',
        'Standardize async error propagation and safe client-facing error payloads.',
        'backend', 'beginner', 30,
        '["Attach X-Request-ID headers","Prevent stack-trace leakage in 500 responses"]'::jsonb,
        '["Node.js async/await"]'::jsonb,
        'Implement an Express/Fastify error handler mapping domain errors to 400/404/409 and unexpected errors to 500 with redacted logs.',
        '["Never serialize err.stack in production HTTP responses"]'::jsonb,
        '["https://nodejs.org/api/errors.html"]'::jsonb,
        '["Maps domain errors cleanly","Includes request_id in logs"]'::jsonb,
        'structured_rubric', '{"checklist":["request_id","domain_mapping","no_stack_leak"]}'::jsonb, FALSE
    ),
    (
        'be-fastapi-auth-quiz', 'backend', 'fastapi',
        'JWT Access Tokens & Refresh-Token Rotation Quiz',
        'Test understanding of stateless access tokens, HttpOnly cookies, and replay detection.',
        'quiz', 'intermediate', 15,
        '["Distinguish access token vs refresh token lifetimes","Explain token-hash storage and reuse revocation"]'::jsonb,
        '["HTTP cookies and Bearer auth"]'::jsonb,
        'Complete the 4-question security quiz on Argon2id, HttpOnly/SameSite=None cookies, and refresh rotation.',
        '["Refresh tokens should be stored hashed, never plaintext"]'::jsonb,
        '["https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_for_Java_Cheat_Sheet.html"]'::jsonb,
        '["Score >= 75%"]'::jsonb,
        'deterministic_quiz', '{"pass_score":75,"questions":[{"id":"q1","order":1,"prompt":"Why should refresh tokens be stored hashed in the database instead of plaintext?","context":"Assume an attacker obtains a read-only database backup.","choices":[{"id":"a","text":"To reduce column storage size"},{"id":"b","text":"To allow JWT decoding without a secret"},{"id":"c","text":"So leaked database rows cannot be replayed directly as valid refresh tokens"},{"id":"d","text":"To bypass HTTPS requirements"}],"correct":"c"},{"id":"q2","order":2,"prompt":"Which cookie attribute prevents client-side JavaScript from reading a refresh token cookie via document.cookie?","choices":[{"id":"a","text":"HttpOnly"},{"id":"b","text":"SameSite=None"},{"id":"c","text":"Max-Age"},{"id":"d","text":"Path=/"}],"correct":"a"},{"id":"q3","order":3,"prompt":"What should happen when a previously rotated (revoked) refresh token is presented again?","choices":[{"id":"a","text":"Issue a new token silently"},{"id":"b","text":"Reject the request and revoke the compromised session/family"},{"id":"c","text":"Return HTTP 200 with cached user profile"},{"id":"d","text":"Extend the token TTL"}],"correct":"b"},{"id":"q4","order":4,"prompt":"Why is Argon2id preferred over fast hashes like SHA-256 for password storage?","choices":[{"id":"a","text":"Argon2id is reversible for password recovery"},{"id":"b","text":"SHA-256 cannot hash strings longer than 32 bytes"},{"id":"c","text":"Argon2id skips salting"},{"id":"d","text":"Argon2id is memory-hard and computationally expensive against brute-force attacks"}],"correct":"d"}]}'::jsonb, FALSE
    ),
    (
        'be-spring-boot-repository-layer', 'backend', 'spring-boot',
        'Paginated Service & Repository Design in Spring Boot',
        'Implement deterministic keyset/offset pagination with DTO projection.',
        'backend', 'intermediate', 40,
        '["Avoid N+1 entity lazy-loading","Use deterministic tie-breaker sorting"]'::jsonb,
        '["Java & Spring Data JPA basics"]'::jsonb,
        'Submit a service/repository design and implementation snippet supporting filtered pagination without exposing JPA entities directly.',
        '["Always include primary key as final ORDER BY tie-breaker"]'::jsonb,
        '["https://spring.io/guides/gs/accessing-data-jpa"]'::jsonb,
        '["DTO projection used","Deterministic ORDER BY","Bounded page_size"]'::jsonb,
        'structured_rubric', '{"checklist":["dto_projection","tie_breaker_sort","bounded_page_size"]}'::jsonb, FALSE
    ),
    (
        'be-fastapi-pool-debugging', 'backend', 'fastapi',
        'Debugging Async Connection-Pool Exhaustion in FastAPI',
        'Diagnose and fix a FastAPI endpoint holding two pooled DB connections simultaneously.',
        'debugging', 'advanced', 45,
        '["Identify dependency-scoped connection leaks","Minimize DB connection hold duration"]'::jsonb,
        '["FastAPI Depends lifecycle","psycopg_pool"]'::jsonb,
        'Analyze why `Depends(get_current_user)` holding a generator connection starves `max_size=5` under 3 concurrent requests, and write the fix.',
        '["Release auth DB connection before entering the route handler"]'::jsonb,
        '["https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/"]'::jsonb,
        '["Explains root cause","Fixes 2-connection hold","Adds concurrency regression test"]'::jsonb,
        'structured_rubric', '{"checklist":["root_cause","single_conn_fix","regression_test"]}'::jsonb, FALSE
    ),
    (
        'be-fastapi-mini-service-project', 'backend', 'fastapi',
        'Weekly Mini-Project: Idempotent Webhook Ingestion API',
        'Build a FastAPI service persisting webhook events idempotently into PostgreSQL.',
        'github_project', 'advanced', 60,
        '["Implement idempotency keys with ON CONFLICT","Return deterministic 200/201 responses"]'::jsonb,
        '["FastAPI","PostgreSQL"]'::jsonb,
        'Create a small GitHub repo with `POST /webhooks/events`, parameterized psycopg SQL, and pytest tests covering duplicate delivery.',
        '["Use UNIQUE(event_id) + ON CONFLICT DO NOTHING"]'::jsonb,
        '["https://www.psycopg.org/psycopg3/docs/"]'::jsonb,
        '["GitHub repo URL submitted","Idempotency test passes","Parameterized SQL only"]'::jsonb,
        'self_report_evidence', '{"required_fields":["repo_url","summary"]}'::jsonb, TRUE
    ),

    -- Databases (6)
    (
        'db-pg-joins-and-filtering', 'databases', 'postgresql',
        'Multi-Table Joins & NULL-Safe Filtering in PostgreSQL',
        'Write accurate LEFT JOIN queries without accidentally filtering out unmatched rows.',
        'sql', 'beginner', 25,
        '["Differentiate ON vs WHERE predicates in LEFT JOIN","Handle NULLs with COALESCE"]'::jsonb,
        '["Basic SELECT/WHERE SQL"]'::jsonb,
        'Write a query listing active jobs, company names, and optional skill counts including jobs with 0 skills.',
        '["Filter joined optional tables in ON or use LEFT JOIN + COUNT(DISTINCT ...)"]'::jsonb,
        '["https://www.postgresql.org/docs/current/queries-table-expressions.html"]'::jsonb,
        '["Preserves 0-skill jobs","No duplicate job rows"]'::jsonb,
        'deferred_sandbox', '{"dialect":"postgresql","dataset":"jobs_sample_v1","pass_score":100,"ordered":false,"expected_columns":["job_id","company_name","skill_count"],"expected_rows":[{"job_id":1,"company_name":"Acme","skill_count":3},{"job_id":2,"company_name":"Beta","skill_count":0}]}'::jsonb, FALSE
    ),
    (
        'db-mysql-aggregation-having', 'databases', 'mysql',
        'Role Demand Aggregation with GROUP BY & HAVING',
        'Aggregate job counts and filter high-demand groups in MySQL.',
        'sql', 'beginner', 25,
        '["Use COUNT(DISTINCT) accurately","Filter aggregated groups with HAVING"]'::jsonb,
        '["SQL GROUP BY basics"]'::jsonb,
        'Write a SQL query returning top 10 roles with at least 5 active postings and their average midpoint salary.',
        '["Exclude NULL salaries from AVG without treating missing as 0"]'::jsonb,
        '["https://dev.mysql.com/doc/refman/8.0/en/group-by-handling.html"]'::jsonb,
        '["Excludes NULL salaries","Uses HAVING >= 5"]'::jsonb,
        'deferred_sandbox', '{"dialect":"mysql","dataset":"jobs_sample_v1","pass_score":100,"ordered":true,"expected_columns":["technology_role","job_count","avg_salary"],"expected_rows":[{"technology_role":"Backend","job_count":12,"avg_salary":130000}]}'::jsonb, FALSE
    ),
    (
        'db-pg-indexing-quiz', 'databases', 'postgresql',
        'PostgreSQL B-Tree, Partial & GIN Indexing Quiz',
        'Select the right index type and column order for real query patterns.',
        'quiz', 'intermediate', 15,
        '["Apply leftmost-prefix rule on composite B-Tree indexes","Choose partial indexes for active-row filters"]'::jsonb,
        '["SQL WHERE and ORDER BY"]'::jsonb,
        'Complete 4 questions on composite index column ordering, partial index predicates, and GIN trigram/FTS indexes.',
        '["Equality columns precede range/sort columns in B-Tree indexes"]'::jsonb,
        '["https://www.postgresql.org/docs/current/indexes-partial.html"]'::jsonb,
        '["Score >= 75%"]'::jsonb,
        'deterministic_quiz', '{"pass_score":75,"questions":[{"id":"q1","order":1,"prompt":"In a composite B-Tree index on (country_code, posted_date), which query pattern uses the index most effectively?","choices":[{"id":"a","text":"WHERE country_code = ''US'' AND posted_date >= ''2026-12-01''"},{"id":"b","text":"WHERE posted_date >= ''2026-12-01'' only"},{"id":"c","text":"WHERE title ILIKE ''%engineer%''"},{"id":"d","text":"WHERE LOWER(country_code) = ''us'' without expression index"}],"correct":"a"},{"id":"q2","order":2,"prompt":"When is a PostgreSQL partial index (WHERE is_active = TRUE) most beneficial?","choices":[{"id":"a","text":"When queries never filter on is_active"},{"id":"b","text":"When most queries target active rows and inactive rows are a large historical portion"},{"id":"c","text":"When you need to enforce a foreign key"},{"id":"d","text":"Only on tables with fewer than 100 rows"}],"correct":"b"},{"id":"q3","order":3,"prompt":"Why can OR-ing title ILIKE and full description ILIKE across large TOASTed descriptions cause latency spikes?","choices":[{"id":"a","text":"PostgreSQL forbids OR in WHERE clauses"},{"id":"b","text":"ILIKE automatically drops B-Tree indexes on other tables"},{"id":"c","text":"TOAST columns are always stored in memory"},{"id":"d","text":"It can force sequential scans and expensive TOAST decompression across long descriptions"}],"correct":"d"},{"id":"q4","order":4,"prompt":"Which index type is specifically suited for accelerating trigram ILIKE substring searches or tsvector full-text queries?","choices":[{"id":"a","text":"Hash index"},{"id":"b","text":"BRIN index"},{"id":"c","text":"GIN index"},{"id":"d","text":"Unique B-Tree index"}],"correct":"c"}]}'::jsonb, FALSE
    ),
    (
        'db-pg-explain-optimization', 'databases', 'postgresql',
        'Optimizing Slow Cross-Table OR Search with EXPLAIN ANALYZE',
        'Eliminate sequential TOAST scans caused by multi-column OR ILIKE predicates.',
        'sql', 'intermediate', 40,
        '["Read EXPLAIN (ANALYZE, BUFFERS) plans","Rewrite OR ILIKE into indexed UNION branches"]'::jsonb,
        '["PostgreSQL indexes"]'::jsonb,
        'Explain why `title ILIKE $1 OR description ILIKE $1` forces a sequential scan and rewrite it into index-friendly branches.',
        '["Separate title/company trigram branches from opt-in description FTS"]'::jsonb,
        '["https://www.postgresql.org/docs/current/using-explain.html"]'::jsonb,
        '["Identifies TOAST/Seq Scan bottleneck","Proposes UNION branch rewrite"]'::jsonb,
        'structured_rubric', '{"checklist":["explain_diagnosis","union_rewrite","index_match"]}'::jsonb, FALSE
    ),
    (
        'db-pg-transactions-isolation', 'databases', 'postgresql',
        'ACID Transactions, ON CONFLICT & Deadlock Prevention',
        'Design idempotent batch updates with safe transaction boundaries.',
        'sql', 'advanced', 45,
        '["Use ON CONFLICT DO NOTHING/UPDATE safely","Prevent aborted INERROR transaction poisoning"]'::jsonb,
        '["PostgreSQL transactions"]'::jsonb,
        'Design a batch upsert procedure with keyset pagination, consistent lock ordering, and per-batch rollback handling.',
        '["Sort keys before multi-row updates to prevent deadlocks"]'::jsonb,
        '["https://www.postgresql.org/docs/current/transaction-iso.html"]'::jsonb,
        '["Keyset pagination used","Consistent lock order","Rollback recovery documented"]'::jsonb,
        'structured_rubric', '{"checklist":["keyset_pagination","lock_ordering","rollback_handling"]}'::jsonb, FALSE
    ),
    (
        'db-pg-schema-design-project', 'databases', 'postgresql',
        'Weekly Mini-Project: Multi-Tenant Audit Log Schema',
        'Design a normalised PostgreSQL schema with composite FKs and partial indexes.',
        'github_project', 'advanced', 60,
        '["Enforce tenant/user isolation via composite FKs","Benchmark query plans on 10k synthetic rows"]'::jsonb,
        '["PostgreSQL DDL & constraints"]'::jsonb,
        'Publish a SQL migration + `EXPLAIN ANALYZE` report demonstrating strict tenant isolation and fast time-range queries.',
        '["Include (tenant_id, created_at DESC) index"]'::jsonb,
        '["https://www.postgresql.org/docs/current/ddl-constraints.html"]'::jsonb,
        '["Repo/gist submitted","Composite FK present","EXPLAIN output included"]'::jsonb,
        'self_report_evidence', '{"required_fields":["repo_url","summary"]}'::jsonb, TRUE
    ),

    -- Generative AI & RAG (6)
    (
        'genai-structured-prompting', 'generative-ai', 'prompt-engineering',
        'Deterministic Structured Prompting & Guardrails',
        'Design prompts that enforce strict JSON schemas and abstain on missing context.',
        'ai_ml', 'beginner', 25,
        '["Prevent hallucinated fields via explicit abstention rules","Separate system instructions from untrusted input"]'::jsonb,
        '["JSON basics"]'::jsonb,
        'Write a prompt specification extracting required skills from a job description while returning `"not_specified"` when experience years are absent.',
        '["Include explicit negative examples for title-only assumptions"]'::jsonb,
        '["https://platform.openai.com/docs/guides/prompt-engineering"]'::jsonb,
        '["Enforces schema","Explicit abstention rule","Handles missing data"]'::jsonb,
        'structured_rubric', '{"checklist":["schema_constraint","abstention_rule","injection_boundary"]}'::jsonb, FALSE
    ),
    (
        'rag-embeddings-similarity-quiz', 'rag', 'embeddings',
        'Embeddings, Cosine Similarity & Chunking Quiz',
        'Test core concepts of dense embeddings, overlap, and similarity metrics.',
        'quiz', 'beginner', 15,
        '["Compare cosine similarity vs dot product","Understand chunk size vs context recall trade-offs"]'::jsonb,
        '["Vector basics"]'::jsonb,
        'Answer 4 questions on embedding normalization, chunk overlap, and why exact keyword queries still complement dense retrieval.',
        '["Unit-normalized vectors make cosine similarity equal to dot product"]'::jsonb,
        '["https://www.pinecone.io/learn/chunking-strategies/"]'::jsonb,
        '["Score >= 75%"]'::jsonb,
        'deterministic_quiz', '{"pass_score":75,"questions":[{"id":"q1","order":1,"prompt":"When embedding vectors are unit-normalized (L2 norm = 1), what is cosine similarity equivalent to?","choices":[{"id":"a","text":"Euclidean distance"},{"id":"b","text":"Dot product"},{"id":"c","text":"Manhattan distance"},{"id":"d","text":"Jaccard index"}],"correct":"b"},{"id":"q2","order":2,"prompt":"Why do production RAG pipelines often combine dense vector search with lexical BM25/tsvector search?","choices":[{"id":"a","text":"Dense vectors capture semantic meaning while lexical search preserves exact identifiers and error codes"},{"id":"b","text":"Lexical search replaces the need for an LLM"},{"id":"c","text":"Vector databases cannot store metadata"},{"id":"d","text":"BM25 computes neural embeddings automatically"}],"correct":"a"},{"id":"q3","order":3,"prompt":"What is the main purpose of adding a small overlap between adjacent document chunks?","choices":[{"id":"a","text":"To double the vector database storage cost intentionally"},{"id":"b","text":"To eliminate the need for embeddings"},{"id":"c","text":"To force every query to return the entire document"},{"id":"d","text":"To preserve context that would otherwise be split across chunk boundaries"}],"correct":"d"},{"id":"q4","order":4,"prompt":"What happens if chunk sizes are set excessively large in a RAG pipeline?","choices":[{"id":"a","text":"Retrieval precision increases infinitely"},{"id":"b","text":"Embeddings become 1-dimensional"},{"id":"c","text":"Retrieved passages dilute relevant facts and consume unnecessary LLM context window"},{"id":"d","text":"Cosine similarity always returns 1.0"}],"correct":"c"}]}'::jsonb, FALSE
    ),
    (
        'rag-document-chunking-strategy', 'rag', 'rag-pipelines',
        'Section-Aware Document Chunking for Technical Docs',
        'Design a chunking strategy preserving headings, code blocks, and metadata.',
        'rag', 'intermediate', 35,
        '["Preserve semantic boundaries","Attach source metadata for filtered retrieval"]'::jsonb,
        '["Python text processing"]'::jsonb,
        'Submit a chunking design handling Markdown headings, tables, and token limits without splitting code blocks mid-function.',
        '["Split on Markdown headers first, then apply recursive token splitting"]'::jsonb,
        '["https://python.langchain.com/docs/concepts/text_splitters/"]'::jsonb,
        '["Preserves code blocks","Attaches section metadata","Defines overlap rationale"]'::jsonb,
        'structured_rubric', '{"checklist":["header_splitting","metadata_retention","overlap_rationale"]}'::jsonb, FALSE
    ),
    (
        'rag-vector-hybrid-search', 'rag', 'vector-databases',
        'Hybrid Vector + BM25 Retrieval & Reranking Design',
        'Combine dense vector search with lexical search and Reciprocal Rank Fusion.',
        'rag', 'intermediate', 40,
        '["Explain why dense vectors miss exact identifiers/error codes","Apply Reciprocal Rank Fusion (RRF)"]'::jsonb,
        '["Embeddings","Full-text search"]'::jsonb,
        'Design a hybrid retrieval pipeline combining PostgreSQL `tsvector` with vector similarity and a cross-encoder reranker.',
        '["RRF formula: 1 / (k + rank) combines heterogeneous score scales"]'::jsonb,
        '["https://www.postgresql.org/docs/current/textsearch.html"]'::jsonb,
        '["Lexical + dense branches","RRF fusion explained","Latency budget addressed"]'::jsonb,
        'structured_rubric', '{"checklist":["hybrid_branches","rrf_fusion","latency_budget"]}'::jsonb, FALSE
    ),
    (
        'genai-llm-evaluation-metrics', 'generative-ai', 'llms',
        'Evaluating Groundedness & Faithfulness in LLM Outputs',
        'Define automated evaluation metrics to detect unsupported claims.',
        'ai_ml', 'advanced', 45,
        '["Measure retrieval Recall@k vs answer faithfulness","Build regression eval sets"]'::jsonb,
        '["Prompt engineering","RAG basics"]'::jsonb,
        'Design an evaluation harness measuring Context Precision, Answer Faithfulness, and abstention accuracy on 20 adversarial queries.',
        '["Separate retrieval failures from generation hallucinations"]'::jsonb,
        '["https://docs.ragas.io/"]'::jsonb,
        '["Separates retrieval vs generation metrics","Includes abstention test cases"]'::jsonb,
        'structured_rubric', '{"checklist":["retrieval_metrics","faithfulness_check","adversarial_cases"]}'::jsonb, FALSE
    ),
    (
        'rag-end-to-end-mini-project', 'rag', 'rag-pipelines',
        'Weekly Mini-Project: Grounded Job-Market Q&A RAG Prototype',
        'Build a reproducible RAG pipeline with citations and abstention on unknown facts.',
        'github_project', 'advanced', 60,
        '["Implement ingestion, retrieval, citation formatting, and eval script","Never fabricate unsupported claims"]'::jsonb,
        '["Python","Embeddings","Prompt engineering"]'::jsonb,
        'Submit a GitHub repo implementing a small RAG prototype over Markdown docs with source citations and an evaluation script.',
        '["Return explicit insufficient-context response when top score < threshold"]'::jsonb,
        '["https://huggingface.co/learn"]'::jsonb,
        '["GitHub repo URL submitted","Citations included","Eval script documented"]'::jsonb,
        'self_report_evidence', '{"required_fields":["repo_url","summary"]}'::jsonb, TRUE
    )
)
INSERT INTO public.mission_templates (
    slug, category_id, technology_id, title, description, mission_type, difficulty,
    estimated_minutes, learning_objectives, prerequisites, instructions_md, hints,
    resources, acceptance_criteria, evaluation_mode, evaluation_config, is_weekly_project
)
SELECT ms.slug,
       lc.category_id,
       lt.technology_id,
       ms.title,
       ms.description,
       ms.mission_type,
       ms.difficulty,
       ms.estimated_minutes,
       ms.objectives,
       ms.prereqs,
       ms.instructions_md,
       ms.hints,
       ms.resources,
       ms.criteria,
       ms.eval_mode,
       ms.eval_config,
       ms.is_weekly_project
FROM mission_seed ms
JOIN public.learning_categories lc ON lc.slug = ms.category_slug
JOIN public.learning_technologies lt ON lt.slug = ms.tech_slug
ON CONFLICT (slug) DO UPDATE SET
    category_id         = EXCLUDED.category_id,
    technology_id       = EXCLUDED.technology_id,
    title               = EXCLUDED.title,
    description         = EXCLUDED.description,
    mission_type        = EXCLUDED.mission_type,
    difficulty          = EXCLUDED.difficulty,
    estimated_minutes   = EXCLUDED.estimated_minutes,
    learning_objectives = EXCLUDED.learning_objectives,
    prerequisites       = EXCLUDED.prerequisites,
    instructions_md     = EXCLUDED.instructions_md,
    hints               = EXCLUDED.hints,
    resources           = EXCLUDED.resources,
    acceptance_criteria = EXCLUDED.acceptance_criteria,
    evaluation_mode     = EXCLUDED.evaluation_mode,
    evaluation_config   = EXCLUDED.evaluation_config,
    is_weekly_project   = EXCLUDED.is_weekly_project,
    updated_at          = CURRENT_TIMESTAMP;
