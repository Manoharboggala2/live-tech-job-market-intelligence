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
            r"\b(?:cyber\s*security|infosec|information\s+security|appsec|application\s+security|devsecops|"
            r"product\s+security|security\s+(?:engineer(?:ing)?|analyst|architect|specialist)|"
            r"cloud\s*(?:&|and)\s*product\s+security|security\s*(?:&|and)\s*privacy|"
            r"offensive\s+security|threat\s+(?:intelligence|research|detection)\s+engineer|"
            r"iam\s+(?:engineer|architect|specialist)|it[\s-]*security|penetration\s+tester|soc\s+analyst)\b",
            re.IGNORECASE,
        ),
        "cybersecurity_role",
    ),
    (
        RoleCategory.QA_TESTING,
        re.compile(
            r"\b(?:qa|quality\s+assurance|sdet|test\s+(?:engineer|automation|lead)|"
            r"automation\s+tester|software\s+tester|software\s+quality\s+engineer|"
            r"testmanagement|softwaretest(?:er|ing))\b",
            re.IGNORECASE,
        ),
        "qa_testing_role",
    ),
    (
        RoleCategory.DATA_ANALYTICS,
        re.compile(
            r"\b(?:data\s+(?:engineer|analyst|scientist|architect|platform\s+engineer|modeling\s+engineer|governance\s+engineer)|"
            r"analytics\s+engineer|machine\s+learning|ml\s+engineer|ai\s+engineer|applied\s+ai|ai/ml|"
            r"(?:ai\s+)?applied\s+(?:engineer|scientist)|computer\s+vision\s+engineer|"
            r"research\s+engineer|(?:ai|ml)\s+researcher|(?:generative|genai|llm)\s+(?:ai\s+)?engineer|"
            r"business\s+intelligence|bi\s+(?:engineer|analyst|developer|consultant|berater|entwickler)|"
            r"sap\s+(?:bw|business\s+warehouse)\s+(?:consultant|berater|entwickler)|"
            r"risk\s+analytics|quantitative\s+(?:analyst|researcher|developer)|research\s+scientist)\b",
            re.IGNORECASE,
        ),
        "data_analytics_role",
    ),
    (
        RoleCategory.DEVOPS_CLOUD,
        re.compile(
            r"\b(?:devops|sre|site\s+reliability|cloud\s+(?:engineer|architect|infrastructure)|"
            r"cloud\s+native\s+(?:senior\s+)?architect|platform\s+(?:engineer(?:ing)?|architect|lead)|"
            r"infrastructure\s+engineer(?:ing)?|integration\s+reliability\s+engineer|"
            r"(?:developer|build|tooling)\s+infrastructure\s+engineer|release\s+engineer|"
            r"(?:kubernetes|k8s)\s+(?:engineer|architect|administrator)|kubernetes|terraform)\b",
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
            r"(?:founding\s+)?product\s+engineer|founding\s+engineer|"
            r"(?:founding\s+)?integration\s+(?:engineer|architect)|"
            r"rails\s+engineer(?:ing)?|ruby\s+on\s+rails\s+(?:engineer|developer)|"
            r"wordpress(?:\s+[^,;/\n]{0,30})?\s+(?:developer|engineer)|"
            r"(?:ai\s+)?automation\s+engineer|developer\s+(?:tools|experience|productivity)\s+engineer|"
            r"(?:ios|android|python|java|golang|go|rust|react|typescript|javascript|php|ruby|node\.?js|\.net|c\+\+|scala|kotlin|elixir|flutter)\s+"
            r"(?:engineer|developer)|embedded\s+(?:software|systems)\s+engineer|"
            r"tech(?:nical)?\s+lead|engineering\s+lead|staff\s+engineer|principal\s+engineer|"
            r"systems\s+engineer|application\s+developer|enterprise\s+architect|technical\s+architect|system\s+architect|"
            r"(?:software|full[\s-]*stack|fullstack|front[\s-]*end|frontend|back[\s-]*end|backend|web|mobile|app|cloud|ai|ki|sap|abap|java|php|python|\.net|c\+\+|embedded|datenbank|system|api)[\s-]*entwickler(?:in|[:/]?in)?|"
            r"entwickler(?:in|[:/]?in)?\s+(?:f[üu]r\s+)?(?:software|sap|it|web|cloud|java|python|ai|erp|d365|dynamics)|"
            r"wirtschaftsinformatiker(?:in|[:/]?in)?|fachinformatiker(?:in|[:/]?in)?|informatiker(?:in|[:/]?in)?)\b",
            re.IGNORECASE,
        ),
        "software_engineering_role",
    ),
    (
        RoleCategory.TECHNICAL_SUPPORT,
        re.compile(
            r"\b(?:technical\s+support(?:\s+engineer)?|support\s+engineer(?:ing)?|"
            r"forward[\s-]+deployed\s+(?:software\s+)?engineer(?:ing)?|"
            r"solutions?\s+(?:engineer(?:ing)?|architect(?:ure)?)|delivery\s+solutions\s+architects?|"
            r"sales\s+engineer(?:ing)?|consulting\s+engineer|implementation\s+engineer|"
            r"(?:ubuntu\s+)?enablement\s+engineer|technical\s+account\s+manager|"
            r"customer\s+(?:support|success)\s+engineer|field\s+engineer(?:ing)?|"
            r"developer\s+advocate|developer\s+relations|technical\s+trainer)\b",
            re.IGNORECASE,
        ),
        "technical_support_role",
    ),
    (
        RoleCategory.IT_INFRASTRUCTURE,
        re.compile(
            r"\b(?:systems?\s+administrator|sysadmin|it[\s-]*systemadministrator(?:in)?|systemadministrator(?:in)?|"
            r"it[\s-]+administrator(?:in)?|netzwerk(?:admin(?:istrator)?|techniker|ingenieur)(?:in)?|"
            r"network\s+(?:engineer|administrator)|system\s+engineer|windows\s+server|active\s+directory|"
            r"database\s+administrator|dba|it[\s-]+(?:engineer|administrator|support|specialist|systems|koordinator|leiter|consultant|architect|architekt|systemelektroniker)(?:in)?|"
            r"information\s+technology|help\s*desk|desktop\s+support|workplace\s+(?:engineer|administrator|it)|"
            r"erp[\s-]+(?:consultant|berater|developer|entwickler|administrator)|"
            r"sap\s+(?:ectr|basis|erp|system|administrator|engineer|developer|consultant|berater|inhouse\s+consultant|s/4hana|fiori)|"
            r"(?:administrator|projektleiter)\s+.*?\bsap\b)\b",
            re.IGNORECASE,
        ),
        "it_infrastructure_role",
    ),
    (
        RoleCategory.PRODUCT_TECH_MGMT,
        re.compile(
            r"\b(?:technical\s+program\s+manager|technical\s+project\s+manager|"
            r"technical\s+product\s+manager|product\s+manager|product\s+owner|product\s+lead|product\s+operations|"
            r"it[\s-]*projekt(?:leiter|manager)(?:in)?|projekt[\s-]*manager\s*[-–—:]?\s*(?:softwareentwicklung|it|digitalisierung|erp|sap)|"
            r"engineering\s+(?:manager|director|program\s+manager)|director,?\s+(?:of\s+)?engineering|"
            r"(?:vp|head|director)\s+(?:of\s+)?(?:engineering|product|software|data|ai|ml|platform|security|infrastructure|it|technology)|"
            r"cto|scrum\s+master|agile\s+coach|ui/ux\s+designer|product\s+designer|product\s+design(?:\s+(?:manager|lead|intern))?|ux\s+(?:designer|researcher))\b",
            re.IGNORECASE,
        ),
        "product_tech_mgmt_role",
    ),
)

_NON_TECH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\b(?:sales\s+(?:executive|manager|director|rep|representative|development|ops|operations|specialist|district\s+manager|associate|consultant|trainer|coordinator)|"
            r"enterprise\s+sales|account\s+(?:executive|manager|director)|key\s+account\s+manager|client\s+partner|"
            r"(?:business\s+)?category\s+lead|(?:bill\s+payments|issuance)\s+growth|growth\s+lead|"
            r"business\s+development|business\s+developer|new\s+business\s+manager|partner\s+manager|channel\s+manager|"
            r"customer\s+(?:success|service|care|experience)\s+(?:manager|specialist|representative|associate|lead|agent)|renewals\s+specialist|"
            r"au[ßs]endienst|vertrieb(?:s[a-zäöüß]+)?|neukundenvertrieb|"
            r"fahrzeugankauf|revenue\s+strategist|gesch[äa]ftsf[üu]hrer|"
            r"bdr|sdr|revenue\s+operations|partnerships)\b",
            re.IGNORECASE,
        ),
        "sales_business_development",
    ),
    (
        re.compile(
            r"\b(?:finance\s+(?:analyst|manager|director|controller)|financial\s+(?:analyst|controller|services)|"
            r"finanzberater(?:in)?|finanzvertrieb|verm[öo]gensberater(?:in)?|kaufm[äa]nnisch(?:er|e|es)?\s+(?:betriebsmanager|leitung|angestellte)|"
            r"buchhalter(?:in)?|buchhaltung|bilanzbuchhalter(?:in)?|controlling|strategic\s+finance|"
            r"business\s+finance|accountant|accounting|payroll(?:\s+specialist)?|tax\s+(?:analyst|manager)|"
            r"invoicing|billing\s+(?:specialist|coordinator)|credit\s+(?:analyst|officer)|claims\s+(?:analyst|handler|specialist)|complaints\s+analyst|"
            r"private\s+wealth|wealth\s+management|private\s+banking|treasury|audit(?:or)?|lending|collections|"
            r"internal\s+controls|underwriter)\b",
            re.IGNORECASE,
        ),
        "finance_accounting_lending",
    ),
    (
        re.compile(
            r"\b(?:hr\s+(?:manager|business\s+partner(?:ing)?|specialist|generalist|berater|assistant|coordinator)|"
            r"human\s+resources|people\s+(?:operations|partner|success|consultant|experience)|"
            r"personal(?:referent|sachbearbeiter|berater|marketing|entwicklung)|rekrutierung|"
            r"recruiter|recruiting|recruitment\s+analyst|talent\s+(?:acquisition|analytics|partner|specialist)|"
            r"workplace\s+experience|office\s+experience|compensation\s+&\s+benefits)\b",
            re.IGNORECASE,
        ),
        "hr_people_talent",
    ),
    (
        re.compile(
            r"\b(?:legal\s+(?:counsel|manager|director|specialist)|general\s+counsel|"
            r"paralegal|compliance\s+(?:officer|manager|analyst|specialist|associate|counsel)|"
            r"compliance,?\s+international\s+investigations|regulatory\s+affairs|trust\s*&\s*safety|"
            r"public\s+policy|policy\s+(?:manager|lead|analyst)|privacy\s+counsel|datenschutzbeauftragte|"
            r"attorney|corporate\s+counsel)\b",
            re.IGNORECASE,
        ),
        "legal_compliance",
    ),
    (
        re.compile(
            r"\b(?:operations\s+(?:manager|director|coordinator|lead|executive|excellence)|"
            r"betriebsmanager(?:in)?|(?:stellvertretende\s+)?filialleit(?:er|ung)(?:in)?|store\s+(?:manager|assistant)|branch\s+manager|house\s+manager|"
            r"retail\s+(?:manager|specialist|operations)|kundenberatung|kundenbetreu(?:er|ung)|kundenservice|service[\s-]*mitarbeiter|"
            r"(?:assistant\s+)?program\s+manager\s*[-–—:]\s*(?:catalog|community|growth|customer\s+experience)|"
            r"event\s*(?:&|und)?\s*(?:trade\s+show\s+)?manager|internal\s+event\s+manager|"
            r"office\s+(?:manager|administrator)|administration\s*&\s*secretarial|backoffice|sachbearbeiter|teamassistenz|"
            r"executive\s+assistant|receptionist|facilities|logistics|logistik|lager(?:mitarbeiter|leiter)|fahrer(?:in)?|auslieferungsfahrer|"
            r"hausmeister|supply\s+chain|procurement|eink[äa]ufer(?:in)?|purchasing)\b",
            re.IGNORECASE,
        ),
        "operations_admin",
    ),
    (
        re.compile(
            r"\b(?:marketing\s+(?:manager|director|specialist|coordinator)|online[\s-]*marketing|"
            r"performance\s+marketing|performance\s+manager\s+sea|sea\s*/\s*seo|programmatic|paid\s+(?:social|search|media)|"
            r"growth\s+marketing|influencer\s+(?:marketing|manager)|artist\s+manager|seo\s*/\s*sem|brand\s+(?:manager|ambassador|designer|strategist)|"
            r"e-commerce\s+(?:content|merchandising)|merchandising\s+manager|eventmarketing|vertriebsmarketing|"
            r"public\s+relations|pr\s+(?:manager|specialist)|communications\s+manager|community\s+manager|(?:creative\s+)?illustrator|"
            r"creative\s+(?:director|lead|producer)|video\s+editor|"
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
        dept_lower = clean_raw_role.lower()
        if dept_lower in {
            "legal",
            "finance",
            "sales",
            "marketing",
            "hr",
            "people",
            "human resources",
            "recruiting",
            "customer success",
            "customer experience",
            "customer renewals",
            "legal operations",
            "public policy",
            "communications",
            "marketing & brand",
            "hq management",
            "accounting",
        }:
            return RoleClassificationResult(
                canonical_role=RoleCategory.NON_TECHNICAL.value,
                category=RoleCategory.NON_TECHNICAL,
                is_technical=False,
                raw_role=clean_raw_role,
                reason=f"department_exact:{dept_lower}",
            )
        _dept_tech_map = {
            "engineering": RoleCategory.SOFTWARE_ENGINEERING,
            "software engineering": RoleCategory.SOFTWARE_ENGINEERING,
            "r&d": RoleCategory.SOFTWARE_ENGINEERING,
            "ai research & engineering": RoleCategory.DATA_ANALYTICS,
            "infrastructure": RoleCategory.DEVOPS_CLOUD,
            "support engineering": RoleCategory.TECHNICAL_SUPPORT,
            "security & privacy": RoleCategory.CYBERSECURITY,
            "product design": RoleCategory.PRODUCT_TECH_MGMT,
        }
        if dept_lower in _dept_tech_map:
            dept_cat = _dept_tech_map[dept_lower]
            return RoleClassificationResult(
                canonical_role=dept_cat.value,
                category=dept_cat,
                is_technical=True,
                raw_role=clean_raw_role,
                reason=f"department_exact:{dept_lower}",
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
