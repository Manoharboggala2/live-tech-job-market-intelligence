"""Offline tests and deterministic evaluation for Phase 17.3 taxonomy-matched skill extraction."""

from __future__ import annotations

from datetime import datetime, timezone
import time

from app.core_loader.loader import CoreLoader
from app.core_loader.models import StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.transformers.skills import (
    TaxonomySkillExtractor,
    extract_skills,
    normalize_skills,
)


def test_canonical_and_alias_extraction_case_insensitive() -> None:
    desc = (
        "We use python3, TypeScript, javascript, postgres, k8s, DOCKER, "
        "NodeJS, ReactJS, Angular, .net, C++, C#, Git, AWS, Azure, and google cloud platform."
    )
    res = extract_skills(explicit_skills=None, description=desc)
    expected = {
        "Python",
        "TypeScript",
        "JavaScript",
        "PostgreSQL",
        "Kubernetes",
        "Docker",
        "Node.js",
        "React",
        "Angular",
        ".NET",
        "C++",
        "C#",
        "Git",
        "AWS",
        "Azure",
        "GCP",
    }
    assert expected.issubset(set(res.skills))


def test_multi_word_skills_and_deduplication() -> None:
    desc = (
        "Experience with Spring Boot, springboot, Machine Learning, "
        "Artificial Intelligence, Data Analysis, React Native, and Ruby on Rails."
    )
    res = extract_skills(explicit_skills=["Spring Boot", "python3"], description=desc)
    assert res.skills.count("Spring Boot") == 1
    assert "Machine Learning" in res.skills
    assert "Artificial Intelligence" in res.skills
    assert "Data Analysis" in res.skills
    assert "React Native" in res.skills
    assert "Ruby on Rails" in res.skills
    assert "Python" in res.skills


def test_boundary_aware_prevents_substring_false_positives() -> None:
    desc = (
        "We follow employment laws without flaws. Our Django team uses JavaScript "
        "and TypeScript alongside Google Docs and GitHub."
    )
    res = extract_skills(explicit_skills=None, description=desc)
    assert "JavaScript" in res.skills
    assert "TypeScript" in res.skills
    assert "GitHub" in res.skills
    assert "Java" not in res.skills
    assert "AWS" not in res.skills
    assert "Go" not in res.skills
    assert "Git" not in res.skills


def test_ambiguous_terms_conservative_disambiguation() -> None:
    # Non-tech prose mentions should NOT match Go, R, C, Spring, Excel
    prose = (
        "We plan to go to market in Spring 2026. You will excel in a fast-paced "
        "R&D team. Section C and Option C apply to C-suite travel."
    )
    res_prose = extract_skills(explicit_skills=None, description=prose)
    for term in ("Go", "R", "C", "Spring Boot", "Excel"):
        assert term not in res_prose.skills
    assert {"C", "Spring"}.issubset(set(res_prose.ambiguous_excluded))

    # Clear tech-context mentions SHOULD match
    tech = (
        "Backend services in Go, Python, and C/C++ with Kubernetes. "
        "Java microservices using Spring and Hibernate. "
        "Data analysis with Python, R, SQL, and Microsoft Excel."
    )
    res_tech = extract_skills(explicit_skills=None, description=tech)
    for term in ("Go", "R", "C", "Spring Boot", "Excel", "Java", "Python", "SQL", "Kubernetes"):
        assert term in res_tech.skills


def test_empty_unknown_and_boilerplate_handling() -> None:
    assert extract_skills(None, None).skills == []
    assert extract_skills([], "   ").skills == []

    desc_with_eeo = (
        "Build Python and SQL pipelines.\n\n"
        "Equal Opportunity Employer: We do not discriminate based on race, "
        "religion, or anything else. Experience with MadeUpFrameworkXYZ is not real."
    )
    res = extract_skills(explicit_skills=["UnknownBuzzword"], description=desc_with_eeo)
    assert res.skills == ["Python", "SQL"]
    assert "UnknownBuzzword" not in res.skills


def test_source_skill_handling_and_core_loader_integration() -> None:
    # Greenhouse-style job: no explicit tags, rich description
    repo = InMemoryCoreRepository(
        [
            StagingRowInput(
                stg_id=1,
                source_name="greenhouse",
                source_job_id="gh-100",
                raw_payload={
                    "title": "Senior Backend Engineer",
                    "company_name": "Stripe",
                    "location": {"name": "Remote - US"},
                    "content": "Build distributed systems in Python, Go, PostgreSQL, and Kubernetes on AWS.",
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
            # Remotive-style job: explicit tags present
            StagingRowInput(
                stg_id=2,
                source_name="remotive",
                source_job_id="rem-200",
                raw_payload={
                    "title": "Full Stack Engineer",
                    "company_name": "Acme",
                    "tags": ["React", "fintech", "python3"],
                    "description": "Uses Docker and AWS.",
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
        ]
    )

    report = CoreLoader(repo).run(dry_run=False)
    assert len(report.job_postings_inserted) == 2
    gh_posting = report.job_postings_inserted[0]
    assert gh_posting.skills_count == 5  # Python, Go, PostgreSQL, Kubernetes, AWS
    assert set(repo.skills.keys()) >= {"python", "go", "postgresql", "kubernetes", "aws", "react"}

    # With supplement_skills_from_description=True, Remotive job also gets Docker and AWS
    repo_supp = InMemoryCoreRepository(repo.staging_rows)
    supp_report = CoreLoader(repo_supp).run(
        dry_run=False, supplement_skills_from_description=True
    )
    assert supp_report.job_postings_inserted[1].skills_count == 4  # React, Python, Docker, AWS


def test_normalize_skills_backward_compatible() -> None:
    skills = normalize_skills(["python3", "fintech"], "Uses FastAPI and PostgreSQL.")
    assert skills == ["Python", "FastAPI", "PostgreSQL"]


def test_skill_extraction_synthetic_performance() -> None:
    extractor = TaxonomySkillExtractor()
    sample_desc = (
        "We are looking for a Senior Software Engineer proficient in Python, TypeScript, "
        "React, Node.js, PostgreSQL, Docker, Kubernetes, AWS, Terraform, and Git. "
        "Experience with Machine Learning, FastAPI, Redis, and Kafka is a plus."
    )
    start = time.perf_counter()
    for _ in range(2000):
        skills, _ = extractor.extract_from_description(sample_desc)
    elapsed = time.perf_counter() - start
    assert len(skills) == 14
    assert elapsed < 2.0, f"2000 extractions took {elapsed:.3f}s (expected < 2.0s)"


def evaluate_extraction_fixtures() -> dict[str, float | int]:
    """Deterministic offline evaluation on curated synthetic fixtures (not production metrics)."""
    fixtures: list[tuple[str, set[str]]] = [
        (
            "Senior Python & FastAPI engineer building PostgreSQL and Redis services on AWS with Docker and Kubernetes.",
            {"Python", "FastAPI", "PostgreSQL", "Redis", "AWS", "Docker", "Kubernetes"},
        ),
        (
            "Frontend developer with React, TypeScript, JavaScript, HTML, CSS, and Tailwind CSS.",
            {"React", "TypeScript", "JavaScript", "HTML", "CSS", "Tailwind CSS"},
        ),
        (
            "Java backend role using Spring Boot, Apache Kafka, and MySQL.",
            {"Java", "Spring Boot", "Kafka", "MySQL"},
        ),
        (
            "Data Scientist experienced in Machine Learning, PyTorch, TensorFlow, SQL, and Python, R.",
            {"Machine Learning", "PyTorch", "TensorFlow", "SQL", "Python", "R"},
        ),
        (
            "Systems engineer writing C/C++ and Rust on Linux with Git.",
            {"C", "C++", "Rust", "Linux", "Git"},
        ),
        (
            "We plan to go live in Spring 2026. You will excel in R&D and follow company laws.",
            set(),
        ),
        (
            "Cloud architect working with GCP, Azure, Terraform, Snowflake, and CI/CD.",
            {"GCP", "Azure", "Terraform", "Snowflake", "CI/CD"},
        ),
        (
            "Full stack .NET and C# developer with Angular and SQL Server.",
            {".NET", "C#", "Angular", "SQL"},
        ),
    ]

    extractor = TaxonomySkillExtractor()
    tp = fp = fn = 0
    ambiguous_excluded_total = 0

    for desc, expected in fixtures:
        predicted_list, ambig = extractor.extract_from_description(desc)
        predicted = set(predicted_list)
        ambiguous_excluded_total += len(ambig)
        tp += len(predicted & expected)
        fp += len(predicted - expected)
        fn += len(expected - predicted)

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "cases": len(fixtures),
        "expected_total": tp + fn,
        "actual_total": tp + fp,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "ambiguous_excluded": ambiguous_excluded_total,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def test_offline_evaluation_fixtures_meet_quality_thresholds() -> None:
    metrics = evaluate_extraction_fixtures()
    assert metrics["precision"] >= 0.95
    assert metrics["recall"] >= 0.95
    assert metrics["f1"] >= 0.95
    assert metrics["false_positives"] == 0
    assert metrics["false_negatives"] == 0
