"""Regression tests for Phase 21.7 role exclusions, location normalization, and engineering skills."""

from __future__ import annotations

import pytest

from app.transformers.location import normalize_location
from app.transformers.roles import RoleCategory, classify_role
from app.transformers.skills import extract_skills


@pytest.mark.parametrize(
    ("title", "dept"),
    [
        ("Content - Intern", "Growth"),
        ("Creative Illustrator", "Growth"),
        ("Finance Content Creator", "Growth"),
        ("Assistant Manager - Performance Marketing (Kirana Club)", "All teams"),
        ("Assistant Program Manager - Catalog (Kirana Club)", "All teams"),
        ("Assistant Program Manager - Community (Kirana Club)", "All teams"),
        ("Assistant Program Manager - Growth (Kirana Club)", "All teams"),
        ("Assistant Program Manager – Customer Experience & Automation (Kirana Club)", "All teams"),
        ("business category lead – UPI + BBPS", "Business - Central growth"),
        ("credit card bill payments growth", "consumer products"),
        ("issuance growth lead", "business - cards"),
        ("House Manager", "REW"),
    ],
)
def test_non_technical_false_positives_are_excluded(title: str, dept: str) -> None:
    res = classify_role(title, dept)
    assert res.category == RoleCategory.NON_TECHNICAL, f"{title} got {res.category} ({res.reason})"
    assert res.is_technical is False


@pytest.mark.parametrize(
    ("title", "dept", "expected_cat"),
    [
        ("AI Automation Engineer", "Infrastructure", RoleCategory.SOFTWARE_ENGINEERING),
        ("Technical Program Manager", "Engineering", RoleCategory.PRODUCT_TECH_MGMT),
        ("AM/M - Risk Analytics - User Lending", "Financial Services", RoleCategory.DATA_ANALYTICS),
        ("Director - Product and Solutions Engineering", "Solution Engineering", RoleCategory.TECHNICAL_SUPPORT),
        ("Director – Enterprise Applications, Integration, AI & IT Infrastructure", "Information Technology", RoleCategory.IT_INFRASTRUCTURE),
        ("Executive - IT Support", "Information Technology", RoleCategory.IT_INFRASTRUCTURE),
        ("Projektleiter und Administrator (w/m/d) SAP ECTR im Anlagenbau (1738)", None, RoleCategory.IT_INFRASTRUCTURE),
        ("DevSecOps Engineer II", "Cloud & Product Security", RoleCategory.CYBERSECURITY),
    ],
)
def test_genuine_tech_roles_remain_preserved(
    title: str, dept: str | None, expected_cat: RoleCategory
) -> None:
    res = classify_role(title, dept)
    assert res.category == expected_cat
    assert res.is_technical is True


def test_location_mapping_covers_karlsruhe_costa_rica_south_korea_and_preserves_worldwide() -> None:
    assert normalize_location("Karlsruhe") == {
        "raw_location": "Karlsruhe",
        "country_code": "DE",
        "country_name": "Germany",
        "city": "Karlsruhe",
        "region": None,
    }
    assert normalize_location("Costa Rica") == {
        "raw_location": "Costa Rica",
        "country_code": "CR",
        "country_name": "Costa Rica",
        "city": None,
        "region": None,
    }
    assert normalize_location("Seoul, South Korea") == {
        "raw_location": "Seoul, South Korea",
        "country_code": "KR",
        "country_name": "South Korea",
        "city": "Seoul",
        "region": None,
    }
    assert normalize_location("Worldwide") == {
        "raw_location": "Worldwide",
        "country_code": "XX",
        "country_name": "Unknown / Global",
        "city": None,
        "region": "Worldwide",
    }


def test_sap_and_cad_aliases_extract_safely_without_fabrication() -> None:
    res = extract_skills(
        explicit_skills=["SAP/ERP Consulting", "Development"],
        description=(
            "Einführung von SAP ECTR mit Anbindung an SOLIDWORKS und EPLAN als Ablösung von "
            "CAD Desktop sowie fundierte Kenntnisse in SAP PLM und CAD-Standards."
        ),
        supplement_from_description=False,
    )
    assert set(res.skills) == {"SAP ECTR", "SAP PLM", "SOLIDWORKS", "EPLAN", "CAD"}

    # Ensure lowercase prose "cad" and unrelated prose never invent skills
    prose = extract_skills(
        explicit_skills=[],
        description="A fictional cad in prose without engineering tools should extract nothing.",
        supplement_from_description=False,
    )
    assert prose.skills == []
