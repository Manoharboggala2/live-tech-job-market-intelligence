"""Unit tests for Phase 30.1.5 deterministic experience-level classifier."""

from app.services.experience_classifier import classify_experience


def test_explicit_zero_years_and_fresher_phrases() -> None:
    r1 = classify_experience("Software Engineer", "<p>Requires 0 years of experience in Python.</p>")
    assert r1.experience_level == "fresher"
    assert r1.classification_status == "confirmed"
    assert r1.required_years_min == 0

    r2 = classify_experience("Backend Developer", "No prior experience required. We provide full training.")
    assert r2.experience_level == "fresher"
    assert r2.classification_status == "confirmed"

    r3 = classify_experience("Graduate Analyst", "Fresh graduates are welcome to apply for this cohort.")
    assert r3.experience_level == "fresher"
    assert r3.classification_status == "confirmed"

    r4 = classify_experience("Software Engineer - Virtual Platform", "CS degree with 0-1 years of experience.")
    assert r4.experience_level == "fresher"
    assert r4.classification_status == "confirmed"
    assert r4.required_years_min == 0
    assert r4.required_years_max == 1


def test_junior_mid_senior_numeric_ranges() -> None:
    jr = classify_experience("Backend Engineer", "Requires 1-2 years of experience with Python and SQL.")
    assert jr.experience_level == "junior"
    assert jr.classification_status == "confirmed"
    assert jr.required_years_min == 1
    assert jr.required_years_max == 2

    mid = classify_experience("Platform Engineer", "Must have 3-5 years of experience in Kubernetes and AWS.")
    assert mid.experience_level == "mid"
    assert mid.classification_status == "confirmed"
    assert mid.required_years_min == 3
    assert mid.required_years_max == 5

    sr1 = classify_experience("Staff Engineer", "5+ years of experience building distributed systems.")
    assert sr1.experience_level == "senior"
    assert sr1.classification_status == "confirmed"
    assert sr1.required_years_min == 5

    sr2 = classify_experience("Principal Architect", "Requires more than 6 years of experience in cloud architecture.")
    assert sr2.experience_level == "senior"
    assert sr2.classification_status == "confirmed"
    assert sr2.required_years_min == 6

    sr3 = classify_experience("Principal Engineer", "6+ years of experience designing distributed systems.")
    assert sr3.experience_level == "senior"
    assert sr3.classification_status == "confirmed"
    assert sr3.required_years_min == 6


def test_open_ended_three_plus_and_four_plus_are_ambiguous() -> None:
    r3_plus = classify_experience("Backend Engineer", "Requires 3+ years of experience with Python.")
    assert r3_plus.experience_level == "not_specified"
    assert r3_plus.classification_status == "ambiguous"
    assert r3_plus.required_years_min == 3

    r4_plus = classify_experience("Data Engineer", "4+ years of experience in SQL and ETL pipelines.")
    assert r4_plus.experience_level == "not_specified"
    assert r4_plus.classification_status == "ambiguous"
    assert r4_plus.required_years_min == 4


def test_internship_precedence_and_false_positive_guard() -> None:
    intern_title = classify_experience("Software Engineer Intern", "0 years of experience required.")
    assert intern_title.experience_level == "internship"
    assert intern_title.classification_status == "confirmed"

    intern_desc = classify_experience("Summer Cohort", "Join us for this internship program in Berlin.")
    assert intern_desc.experience_level == "internship"
    assert intern_desc.classification_status == "confirmed"


def test_title_alone_never_classifies_fresher_or_junior() -> None:
    jr_title = classify_experience("Junior Python Developer", "Build backend APIs and collaborate with product teams.")
    assert jr_title.experience_level == "not_specified"
    assert jr_title.classification_status == "not_specified"

    grad_title = classify_experience("Graduate Software Engineer", "Join our engineering organization in London.")
    assert grad_title.experience_level == "not_specified"
    assert grad_title.classification_status == "not_specified"


def test_conflicting_ambiguous_and_missing_descriptions() -> None:
    conflict = classify_experience(
        "Software Engineer",
        "No experience required for trainees, however 5+ years of experience in Java is mandatory.",
    )
    assert conflict.experience_level == "not_specified"
    assert conflict.classification_status == "ambiguous"

    cross_boundary = classify_experience("Android Engineer", "Minimum 2-4 years of experience with Kotlin.")
    assert cross_boundary.experience_level == "not_specified"
    assert cross_boundary.classification_status == "ambiguous"
    assert cross_boundary.required_years_min == 2
    assert cross_boundary.required_years_max == 4

    missing = classify_experience("Entry Level Engineer", None)
    assert missing.experience_level == "not_specified"
    assert missing.classification_status == "not_specified"

    empty = classify_experience("Associate Engineer", "   ")
    assert empty.experience_level == "not_specified"
    assert empty.classification_status == "not_specified"
