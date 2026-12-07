"""Deterministic job role classification and non-technical role identification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re

from app.transformers.text import clean_text


class RoleCategory(str, Enum):
    SOFTWARE_ENGINEERING = "Software Engineering"
    DATA_ANALYTICS = "Data & Analytics"
    DEVOPS_CLOUD = "DevOps & Cloud"
    CYBERSECURITY = "Cybersecurity"
    IT_INFRASTRUCTURE = "IT & Infrastructure"
    PRODUCT_TECH_MGMT = "Product & Technical Management"
    QA_TESTING = "QA & Testing"
    TECHNICAL_SUPPORT = "Technical Support"
    NON_TECHNICAL = "Non-Technical"
    UNKNOWN = "Unknown"


@dataclass(frozen=True)
class RoleClassificationResult:
    canonical_role: str
    category: RoleCategory
    is_technical: bool  # True for technical categories AND Unknown (conservative preservation)
    raw_role: str | None
    reason: str


# Ordered technical rules (checked against title first, then department/raw_role).
_TECH_PATTERNS: tuple[tuple[RoleCategory, re.Pattern[str], str], ...] = (
    (
        RoleCategory.CYBERSECURITY,
        re.compile(
            r"\b(?:cyber\s*security|infosec|information\s+security|appsec|application\s+security|"
            r"product\s+security|security\s+(?:engineer|analyst|architect|specialist)|"
            r"cloud\s*(?:&|and)\s*product\s+security|penetration\s+tester|soc\s+analyst)\b",
            re.IGNORECASE,
        ),
        "cybersecurity_role",
    ),
    (
        RoleCategory.QA_TESTING,
        re.compile(
            r"\b(?:qa|quality\s+assurance|sdet|test\s+(?:engineer|automation|lead)|"
            r"automation\s+tester|software\s+tester)\b",
            re.IGNORECASE,
        ),
        "qa_testing_role",
    ),
    (
        RoleCategory.DATA_ANALYTICS,
        re.compile(
            r"\b(?:data\s+(?:engineer|analyst|scientist|architect)|analytics\s+engineer|"
            r"machine\s+learning|ml\s+engineer|ai\s+engineer|applied\s+ai|ai/ml|"
            r"business\s+intelligence|bi\s+(?:engineer|analyst|developer)|risk\s+analytics|"
            r"quantitative\s+(?:analyst|researcher|developer)|research\s+scientist)\b",
            re.IGNORECASE,
        ),
        "data_analytics_role",
    ),
    (
        RoleCategory.DEVOPS_CLOUD,
        re.compile(
            r"\b(?:devops|sre|site\s+reliability|cloud\s+(?:engineer|architect|infrastructure)|"
            r"platform\s+engineer(?:ing)?|infrastructure\s+engineer(?:ing)?|release\s+engineer|"
            r"kubernetes|terraform)\b",
            re.IGNORECASE,
        ),
        "devops_cloud_role",
    ),
    (
        RoleCategory.SOFTWARE_ENGINEERING,
        re.compile(
            r"\b(?:software\s+(?:engineer|developer|architect)|backend\s+(?:engineer|developer)|"
            r"front[\s-]*end\s+(?:engineer|developer)|full[\s-]*stack\s+(?:engineer|developer)|"
            r"web\s+(?:engineer|developer)|mobile\s+(?:engineer|developer)|"
            r"(?:ai\s+)?automation\s+engineer|"
            r"(?:ios|android|python|java|golang|go|rust|react|node\.?js|\.net|c\+\+)\s+"
            r"(?:engineer|developer)|embedded\s+(?:software|systems)\s+engineer|"
            r"staff\s+engineer|principal\s+engineer|systems\s+engineer|application\s+developer)\b",
            re.IGNORECASE,
        ),
        "software_engineering_role",
    ),
    (
        RoleCategory.TECHNICAL_SUPPORT,
        re.compile(
            r"\b(?:technical\s+support(?:\s+engineer)?|support\s+engineer|"
            r"solutions?\s+(?:engineer(?:ing)?|architect)|delivery\s+solutions\s+architects?|"
            r"customer\s+(?:support|success)\s+engineer|field\s+engineer|"
            r"developer\s+advocate|developer\s+relations)\b",
            re.IGNORECASE,
        ),
        "technical_support_role",
    ),
    (
        RoleCategory.IT_INFRASTRUCTURE,
        re.compile(
            r"\b(?:systems?\s+administrator|sysadmin|it[\s-]*systemadministrator(?:in)?|systemadministrator(?:in)?|"
            r"network\s+(?:engineer|administrator)|system\s+engineer|windows\s+server|active\s+directory|"
            r"database\s+administrator|dba|it\s+(?:engineer|administrator|support|specialist|systems)|"
            r"information\s+technology|help\s*desk|desktop\s+support|"
            r"sap\s+(?:ectr|basis|erp|system|administrator|engineer|developer|consultant)|"
            r"(?:administrator|projektleiter)\s+.*?\bsap\b)\b",
            re.IGNORECASE,
        ),
        "it_infrastructure_role",
    ),
    (
        RoleCategory.PRODUCT_TECH_MGMT,
        re.compile(
            r"\b(?:technical\s+program\s+manager|technical\s+project\s+manager|"
            r"technical\s+product\s+manager|product\s+manager|product\s+owner|"
            r"engineering\s+manager|vp\s+of\s+engineering|head\s+of\s+engineering|cto|"
            r"scrum\s+master|agile\s+coach|ui/ux\s+designer|product\s+designer|ux\s+(?:designer|researcher))\b",
            re.IGNORECASE,
        ),
        "product_tech_mgmt_role",
    ),
)

_NON_TECH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\b(?:sales\s+(?:executive|manager|director|rep|representative|development|ops|operations)|"
            r"enterprise\s+sales|account\s+(?:executive|manager|director)|"
            r"(?:business\s+)?category\s+lead|(?:bill\s+payments|issuance)\s+growth|growth\s+lead|"
            r"business\s+development|bdr|sdr|revenue\s+operations|partnerships)\b",
            re.IGNORECASE,
        ),
        "sales_business_development",
    ),
    (
        re.compile(
            r"\b(?:finance\s+(?:analyst|manager|director|controller)|financial\s+(?:analyst|controller|services)|"
            r"finanzberater(?:in)?|verm[öo]gensberater(?:in)?|kaufm[äa]nnisch(?:er|e|es)?\s+betriebsmanager|"
            r"business\s+finance|accountant|accounting|payroll|tax\s+(?:analyst|manager)|"
            r"private\s+wealth|wealth\s+management|private\s+banking|treasury|audit(?:or)?|lending|collections|"
            r"internal\s+controls|underwriter)\b",
            re.IGNORECASE,
        ),
        "finance_accounting_lending",
    ),
    (
        re.compile(
            r"\b(?:hr\s+(?:manager|business\s+partner(?:ing)?|specialist|generalist)|"
            r"human\s+resources|people\s+(?:operations|partner|success)|"
            r"recruiter|recruiting|talent\s+acquisition|compensation\s+&\s+benefits)\b",
            re.IGNORECASE,
        ),
        "hr_people_talent",
    ),
    (
        re.compile(
            r"\b(?:legal\s+(?:counsel|manager|director|specialist)|general\s+counsel|"
            r"paralegal|compliance\s+(?:officer|manager)|attorney|corporate\s+counsel)\b",
            re.IGNORECASE,
        ),
        "legal_compliance",
    ),
    (
        re.compile(
            r"\b(?:operations\s+(?:manager|director|coordinator|lead|executive|excellence)|"
            r"betriebsmanager(?:in)?|filialleiter(?:in)?|store\s+manager|branch\s+manager|house\s+manager|"
            r"(?:assistant\s+)?program\s+manager\s*[-–—:]\s*(?:catalog|community|growth|customer\s+experience)|"
            r"office\s+(?:manager|administrator)|administration\s*&\s*secretarial|"
            r"executive\s+assistant|receptionist|facilities|logistics|supply\s+chain|procurement)\b",
            re.IGNORECASE,
        ),
        "operations_admin",
    ),
    (
        re.compile(
            r"\b(?:marketing\s+(?:manager|director|specialist|coordinator)|online[\s-]*marketing|"
            r"performance\s+marketing|growth\s+marketing|influencer\s+marketing|seo\s*/\s*sem|brand\s+manager|"
            r"public\s+relations|communications\s+manager|(?:creative\s+)?illustrator|"
            r"content\s+(?:writer|strategist|manager|creator)|content\s*-\s*intern|social\s+media|copywriter)\b",
            re.IGNORECASE,
        ),
        "marketing_pr_communications",
    ),
)

# Ambiguous/broad department strings and synthetic placeholders that must NOT force classification.
_GENERIC_AMBIGUOUS_TOKENS = {
    "unknown",
    "all teams",
    "rew",
    "growth",
    "business",
    "general",
    "other",
    "consumer products",
}


def _match_tech(text: str) -> tuple[RoleCategory, str] | None:
    for cat, pattern, reason in _TECH_PATTERNS:
        if pattern.search(text):
            return cat, reason
    return None


def _match_non_tech(text: str) -> str | None:
    for pattern, reason in _NON_TECH_PATTERNS:
        if pattern.search(text):
            return reason
    return None


def classify_role(
    title: str | None,
    raw_role: str | None = None,
    description: str | None = None,
) -> RoleClassificationResult:
    """Classify job role deterministically using title first, then department/raw_role.

    Unknown/ambiguous roles stay `Unknown` with `is_technical=True` (never auto-excluded).
    """
    clean_title = clean_text(title) or ""
    clean_raw_role = clean_text(raw_role)

    # 1. Check title for explicit technical role first (prevents excluding engineers in FinTech/Sales teams).
    if clean_title:
        tech_hit = _match_tech(clean_title)
        if tech_hit is not None:
            cat, reason = tech_hit
            return RoleClassificationResult(
                canonical_role=cat.value,
                category=cat,
                is_technical=True,
                raw_role=clean_raw_role,
                reason=f"title:{reason}",
            )

    # 2. Check title for explicit non-technical role before checking department.
    if clean_title:
        non_tech_reason = _match_non_tech(clean_title)
        if non_tech_reason is not None:
            return RoleClassificationResult(
                canonical_role=RoleCategory.NON_TECHNICAL.value,
                category=RoleCategory.NON_TECHNICAL,
                is_technical=False,
                raw_role=clean_raw_role,
                reason=f"title:{non_tech_reason}",
            )

    # 3. Check raw_role / department (if not an ambiguous generic placeholder).
    if clean_raw_role and clean_raw_role.lower() not in _GENERIC_AMBIGUOUS_TOKENS:
        tech_dept = _match_tech(clean_raw_role)
        if tech_dept is not None:
            cat, reason = tech_dept
            return RoleClassificationResult(
                canonical_role=cat.value,
                category=cat,
                is_technical=True,
                raw_role=clean_raw_role,
                reason=f"department:{reason}",
            )
        # Department-level non-tech check (e.g. "Enterprise Sales", "Legal", "Business Finance").
        non_tech_dept = _match_non_tech(clean_raw_role)
        if non_tech_dept is not None:
            return RoleClassificationResult(
                canonical_role=RoleCategory.NON_TECHNICAL.value,
                category=RoleCategory.NON_TECHNICAL,
                is_technical=False,
                raw_role=clean_raw_role,
                reason=f"department:{non_tech_dept}",
            )
        if clean_raw_role.lower() in {"legal", "finance", "sales", "marketing", "hr"}:
            return RoleClassificationResult(
                canonical_role=RoleCategory.NON_TECHNICAL.value,
                category=RoleCategory.NON_TECHNICAL,
                is_technical=False,
                raw_role=clean_raw_role,
                reason=f"department_exact:{clean_raw_role.lower()}",
            )
        if clean_raw_role.lower() in {"engineering", "software engineering", "r&d"}:
            return RoleClassificationResult(
                canonical_role=RoleCategory.SOFTWARE_ENGINEERING.value,
                category=RoleCategory.SOFTWARE_ENGINEERING,
                is_technical=True,
                raw_role=clean_raw_role,
                reason=f"department_exact:{clean_raw_role.lower()}",
            )

    # 4. Conservative fallback: check description ONLY for strong engineering/developer/data role headers
    if description:
        snippet = clean_text(description[:400]) or ""
        tech_desc = _match_tech(snippet)
        if tech_desc is not None:
            cat, reason = tech_desc
            return RoleClassificationResult(
                canonical_role=cat.value,
                category=cat,
                is_technical=True,
                raw_role=clean_raw_role,
                reason=f"description:{reason}",
            )

    # 5. Ambiguous / unknown -> preserve safely as Unknown (never force Non-Technical)
    return RoleClassificationResult(
        canonical_role=RoleCategory.UNKNOWN.value,
        category=RoleCategory.UNKNOWN,
        is_technical=True,
        raw_role=clean_raw_role,
        reason="ambiguous_or_unknown",
    )
