"""Skill normalization and deterministic 3-way taxonomy classification."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import html
import re


class SkillClassificationOutcome(str, Enum):
    TECHNICAL_SKILL = "technical_skill"
    NON_TECHNICAL_TAG = "non_technical_tag"
    AMBIGUOUS_REVIEW = "ambiguous_review"


_CANONICAL_ALIASES: dict[str, str] = {
    "python": "Python",
    "python3": "Python",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "typescript": "TypeScript",
    "ts": "TypeScript",
    "java": "Java",
    "go": "Go",
    "golang": "Go",
    "sql": "SQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "oracle": "Oracle",
    "redis": "Redis",
    "elasticsearch": "Elasticsearch",
    "snowflake": "Snowflake",
    "react": "React",
    "reactjs": "React",
    "react js": "React",
    "react native": "React Native",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "angular": "Angular",
    "spring boot": "Spring Boot",
    "spring": "Spring Boot",
    "fastapi": "FastAPI",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "terraform": "Terraform",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "spark": "Spark",
    "kafka": "Kafka",
    "c#": "C#",
    "c++": "C++",
    "c": "C",
    ".net": ".NET",
    "dotnet": ".NET",
    "rust": "Rust",
    "scala": "Scala",
    "php": "PHP",
    "laravel": "Laravel",
    "symfony": "Symfony",
    "ruby/rails": "Ruby on Rails",
    "ruby on rails": "Ruby on Rails",
    "rails": "Ruby on Rails",
    "ror": "Ruby on Rails",
    "swift": "Swift",
    "ios": "iOS",
    "android": "Android",
    "flutter": "Flutter",
    "html": "HTML",
    "css": "CSS",
    "es6": "ES6",
    "ajax": "Ajax",
    "jquery": "jQuery",
    "bootstrap": "Bootstrap",
    "wordpress": "WordPress",
    "shopify": "Shopify",
    "magento": "Magento",
    "electron": "Electron",
    "firebase": "Firebase",
    "unity": "Unity",
    "blockchain": "Blockchain",
    "ethereum": "Ethereum",
    "ui/ux": "UI/UX",
    "api": "API",
    "oop": "OOP",
    "git": "Git",
    "github": "GitHub",
    "apache": "Apache",
    "cad": "CAD",
    "excel": "Excel",
    "google sheets": "Google Sheets",
    "crm": "CRM",
    "nlp": "NLP",
    "ai/ml": "AI/ML",
    "data science": "Data Science",
    "data analysis": "Data Analysis",
    "data engineering": "Data Engineering",
    "photoshop": "Photoshop",
    "illustrator": "Illustrator",
}

_EXCLUDED_NON_TECH_TAGS: dict[str, str] = {
    "backend": "generic_role_domain_tag",
    "frontend": "generic_role_domain_tag",
    "fullstack": "generic_role_domain_tag",
    "full-stack": "generic_role_domain_tag",
    "infrastructure": "generic_role_domain_tag",
    "automation": "generic_role_domain_tag",
    "web applications": "generic_role_domain_tag",
    "web engineering": "generic_role_domain_tag",
    "cloud engineering": "generic_role_domain_tag",
    "site reliability": "generic_role_domain_tag",
    "system architecture": "generic_role_domain_tag",
    "micro services": "generic_tag",
    "microservices": "generic_tag",
    "financial services": "industry_category",
    "fintech": "industry_category",
    "insurance": "industry_category",
    "healthcare": "industry_category",
    "education": "industry_category",
    "ecommerce": "industry_category",
    "retail": "industry_category",
    "saas": "industry_category",
    "startup": "industry_category",
    "customer service": "business_function",
    "sales": "business_function",
    "inside sales": "business_function",
    "marketing": "business_function",
    "digital marketing": "business_function",
    "social media": "business_function",
    "advertising": "business_function",
    "content": "business_function",
    "support": "business_function",
    "operations": "business_function",
    "hr": "business_function",
    "human resources": "business_function",
    "recruiting": "business_function",
    "alliances": "business_function",
    "onboarding": "business_function",
    "project management": "business_function",
    "product management": "business_function",
    "data entry": "business_function",
    "admin": "business_function",
    "legal": "business_function",
    "teaching": "business_function",
    "editing": "business_function",
    "video editing": "business_function",
    "research": "generic_tag",
    "video": "generic_tag",
    "themes": "generic_tag",
    "responsive": "generic_tag",
    "graphic design": "non_engineering_role",
    "consulting": "business_function",
    "account management": "business_function",
    "business development": "business_function",
}


@dataclass(frozen=True)
class ClassifiedTag:
    raw_tag: str
    canonical_name: str | None
    outcome: SkillClassificationOutcome
    reason: str


@dataclass
class SkillFilterResult:
    technical_skills: list[str] = field(default_factory=list)
    excluded_tags: list[tuple[str, str]] = field(default_factory=list)
    ambiguous_tags: list[tuple[str, str]] = field(default_factory=list)
    duplicate_tags: list[str] = field(default_factory=list)
    classified: list[ClassifiedTag] = field(default_factory=list)


def classify_single_tag(raw_tag: str) -> ClassifiedTag:
    """Deterministically classify a single source tag into technical, non-technical, or ambiguous."""
    cleaned = str(raw_tag).strip()
    low = cleaned.lower()

    if low in _CANONICAL_ALIASES:
        return ClassifiedTag(
            raw_tag=cleaned,
            canonical_name=_CANONICAL_ALIASES[low],
            outcome=SkillClassificationOutcome.TECHNICAL_SKILL,
            reason="canonical_technical_taxonomy",
        )
    if low in _EXCLUDED_NON_TECH_TAGS:
        return ClassifiedTag(
            raw_tag=cleaned,
            canonical_name=None,
            outcome=SkillClassificationOutcome.NON_TECHNICAL_TAG,
            reason=_EXCLUDED_NON_TECH_TAGS[low],
        )
    if len(cleaned) > 40 or len(cleaned.split()) > 4:
        return ClassifiedTag(
            raw_tag=cleaned,
            canonical_name=None,
            outcome=SkillClassificationOutcome.NON_TECHNICAL_TAG,
            reason="overlong_phrase",
        )
    if cleaned.isdigit():
        return ClassifiedTag(
            raw_tag=cleaned,
            canonical_name=None,
            outcome=SkillClassificationOutcome.NON_TECHNICAL_TAG,
            reason="numeric_only",
        )
    return ClassifiedTag(
        raw_tag=cleaned,
        canonical_name=None,
        outcome=SkillClassificationOutcome.AMBIGUOUS_REVIEW,
        reason="unclassified_tag_requires_review",
    )


def classify_skill_tags(explicit_skills: list[str] | None) -> SkillFilterResult:
    """Deterministically separate technical skills, non-technical tags, and ambiguous tags."""
    result = SkillFilterResult()
    seen_tech: dict[str, str] = {}

    for raw in explicit_skills or []:
        cleaned = str(raw).strip()
        if not cleaned:
            continue

        item = classify_single_tag(cleaned)
        result.classified.append(item)

        if item.outcome == SkillClassificationOutcome.TECHNICAL_SKILL and item.canonical_name:
            canon_key = item.canonical_name.lower()
            if canon_key in seen_tech:
                result.duplicate_tags.append(cleaned)
                continue
            seen_tech[canon_key] = item.canonical_name
            result.technical_skills.append(item.canonical_name)
        elif item.outcome == SkillClassificationOutcome.NON_TECHNICAL_TAG:
            result.excluded_tags.append((cleaned, item.reason))
        else:
            result.ambiguous_tags.append((cleaned, item.reason))

    return result


def normalize_skills(
    explicit_skills: list[str] | None = None,
    description: str | None = None,
    *,
    supplement_from_description: bool = True,
) -> list[str]:
    """Normalize explicit skill tags and optionally extract/supplement from description."""
    return extract_skills(
        explicit_skills=explicit_skills,
        description=description,
        supplement_from_description=supplement_from_description,
    ).skills


@dataclass(frozen=True)
class SkillExtractionMatch:
    canonical_name: str
    source: str  # "explicit_tag" | "description" | "both"
    confidence: float


@dataclass
class SkillExtractionResult:
    skills: list[str] = field(default_factory=list)
    matches: list[SkillExtractionMatch] = field(default_factory=list)
    classified_explicit: SkillFilterResult = field(default_factory=SkillFilterResult)
    ambiguous_excluded: list[str] = field(default_factory=list)
    used_description_fallback: bool = False
    used_supplementation: bool = False


# Unambiguous aliases safe for boundary-aware case-insensitive description matching.
# Generic prose words (e.g. "api", "automation", "infrastructure", "apache", "unity")
# and highly ambiguous short tokens ("go", "r", "c", "spring", "excel") are excluded
# from this unconditional map and handled separately with context guards.
_DESCRIPTION_UNAMBIGUOUS_ALIASES: dict[str, str] = {
    "python": "Python",
    "python3": "Python",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "java": "Java",
    "golang": "Go",
    "sql": "SQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "oracle db": "Oracle",
    "oracle database": "Oracle",
    "redis": "Redis",
    "elasticsearch": "Elasticsearch",
    "snowflake": "Snowflake",
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "react js": "React",
    "react native": "React Native",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "angular": "Angular",
    "vue.js": "Vue.js",
    "vuejs": "Vue.js",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    "fastapi": "FastAPI",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "aws": "AWS",
    "amazon web services": "AWS",
    "azure": "Azure",
    "microsoft azure": "Azure",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "terraform": "Terraform",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "apache spark": "Spark",
    "pyspark": "Spark",
    "apache kafka": "Kafka",
    "kafka": "Kafka",
    "c#": "C#",
    "c++": "C++",
    ".net": ".NET",
    "dotnet": ".NET",
    "rust": "Rust",
    "scala": "Scala",
    "php": "PHP",
    "laravel": "Laravel",
    "symfony": "Symfony",
    "ruby on rails": "Ruby on Rails",
    "swift": "Swift",
    "ios": "iOS",
    "android": "Android",
    "flutter": "Flutter",
    "html": "HTML",
    "css": "CSS",
    "jquery": "jQuery",
    "bootstrap": "Bootstrap",
    "tailwind css": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "wordpress": "WordPress",
    "shopify": "Shopify",
    "magento": "Magento",
    "electron": "Electron",
    "firebase": "Firebase",
    "blockchain": "Blockchain",
    "ethereum": "Ethereum",
    "ui/ux": "UI/UX",
    "git": "Git",
    "github": "GitHub",
    "graphql": "GraphQL",
    "mongodb": "MongoDB",
    "nosql": "NoSQL",
    "linux": "Linux",
    "ci/cd": "CI/CD",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scikit-learn": "Scikit-learn",
    "apache airflow": "Apache Airflow",
    "google sheets": "Google Sheets",
    "nlp": "NLP",
    "ai/ml": "AI/ML",
    "machine learning": "Machine Learning",
    "artificial intelligence": "Artificial Intelligence",
    "data science": "Data Science",
    "data analysis": "Data Analysis",
    "data engineering": "Data Engineering",
    "photoshop": "Photoshop",
    "illustrator": "Illustrator",
    "datadog": "Datadog",
    "django": "Django",
    "flask": "Flask",
    "ansible": "Ansible",
    "prometheus": "Prometheus",
    "grafana": "Grafana",
    "bigquery": "BigQuery",
    "redshift": "Redshift",
    "tableau": "Tableau",
    "power bi": "Power BI",
    "dbt": "dbt",
    "bash": "Bash",
    "sap ectr": "SAP ECTR",
    "sap plm": "SAP PLM",
    "solidworks": "SOLIDWORKS",
    "eplan": "EPLAN",
    "cad desktop": "CAD",
}

# Also register new canonical skills in _CANONICAL_ALIASES so explicit tags map cleanly.
_CANONICAL_ALIASES.update(
    {
        "machine learning": "Machine Learning",
        "artificial intelligence": "Artificial Intelligence",
        "graphql": "GraphQL",
        "vue.js": "Vue.js",
        "vuejs": "Vue.js",
        "vue": "Vue.js",
        "mongodb": "MongoDB",
        "nosql": "NoSQL",
        "linux": "Linux",
        "ci/cd": "CI/CD",
        "pandas": "Pandas",
        "numpy": "NumPy",
        "scikit-learn": "Scikit-learn",
        "tailwind css": "Tailwind CSS",
        "tailwindcss": "Tailwind CSS",
        "apache airflow": "Apache Airflow",
        "r": "R",
        "datadog": "Datadog",
        "django": "Django",
        "flask": "Flask",
        "ansible": "Ansible",
        "prometheus": "Prometheus",
        "grafana": "Grafana",
        "bigquery": "BigQuery",
        "redshift": "Redshift",
        "tableau": "Tableau",
        "power bi": "Power BI",
        "dbt": "dbt",
        "bash": "Bash",
        "sap ectr": "SAP ECTR",
        "sap plm": "SAP PLM",
        "solidworks": "SOLIDWORKS",
        "eplan": "EPLAN",
    }
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_WS_RE = re.compile(r"\s+")
_EEO_BOILERPLATE_RE = re.compile(
    r"(?:equal\s+opportunity\s+employer|we\s+are\s+an\s+equal\s+opportunity|eoe\b)[\s\S]{0,600}$",
    re.IGNORECASE,
)

# Context-guarded patterns for ambiguous terms
_TECH_CONTEXT_RE = re.compile(
    r"\b(?:python|rust|java|c\+\+|c#|typescript|javascript|kubernetes|docker|sql|postgres|postgresql|"
    r"backend|microservices|grpc|api|sdk|programming|language|engineer|developer|pandas|numpy|rstudio|"
    r"spark|kafka|aws|gcp|azure|hibernate|jvm|maven|gradle|rest)\b",
    re.IGNORECASE,
)

_GO_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_])Go(?![A-Za-z0-9_])")
_GO_FALSE_RE = re.compile(r"\bGo(?:-to-market|\s+to\s+market|\s+live|\s+further|\s+beyond)\b")

_R_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_&/])R(?![A-Za-z0-9_&/\-])")
_R_STRONG_RE = re.compile(
    r"(?:\bRStudio\b|\bR\s+(?:programming|language|scripts?|packages?)\b|"
    r"(?:Python|SQL)\s*(?:,|/|or|and)\s*R(?![A-Za-z0-9_])|"
    r"(?<![A-Za-z0-9_])R\s*(?:,|/|or|and)\s*(?:Python|SQL)\b)"
)

_C_STRONG_RE = re.compile(
    r"(?:\b(?:ANSI|Embedded)\s+C(?![A-Za-z0-9_+#])|"
    r"\bC\s+(?:programming|language)\b|"
    r"(?<![A-Za-z0-9_])C\s*/\s*C\+\+|"
    r"(?<![A-Za-z0-9_])C\s*,\s*C\+\+)"
)
_C_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_\-])C(?![A-Za-z0-9_+#\-])")

_SPRING_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_])Spring(?![A-Za-z0-9_])")
_SPRING_FALSE_RE = re.compile(
    r"\bSpring\s+(?:20\d{2}|break|cleaning|semester|internship|cohort|ahead)\b", re.IGNORECASE
)
_SPRING_JAVA_RE = re.compile(
    r"\b(?:Java|JVM|Hibernate|Spring\s+(?:MVC|Cloud|Data|Security|Framework)|Maven|Gradle)\b",
    re.IGNORECASE,
)

_CAD_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_])CAD(?![A-Za-z0-9_+#])")

_EXCEL_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_])Excel(?![A-Za-z0-9_])")
_EXCEL_STRONG_RE = re.compile(
    r"(?:\b(?:Microsoft|MS)\s+Excel\b|\bExcel\s+(?:spreadsheets?|macros?|vba|pivot|formulas?)\b|"
    r"\b(?:SQL|PowerPoint|Tableau|Power\s*BI)\s*(?:,|/|and)\s*Excel\b|"
    r"\bExcel\s*(?:,|/|and)\s*(?:SQL|PowerPoint|Tableau|Power\s*BI)\b)",
    re.IGNORECASE,
)


class TaxonomySkillExtractor:
    """Compiled, deterministic, boundary-aware taxonomy skill extractor."""

    def __init__(self, aliases: dict[str, str] | None = None) -> None:
        alias_map = aliases if aliases is not None else _DESCRIPTION_UNAMBIGUOUS_ALIASES
        self._lower_alias_to_canonical = {k.lower(): v for k, v in alias_map.items()}
        # Sort longest-first so multi-word and suffixed aliases (e.g. "react native", "node.js")
        # take precedence over shorter prefixes.
        sorted_aliases = sorted(self._lower_alias_to_canonical.keys(), key=len, reverse=True)
        if sorted_aliases:
            alternation = "|".join(re.escape(a) for a in sorted_aliases)
            self._unambiguous_re: re.Pattern[str] | None = re.compile(
                rf"(?<![A-Za-z0-9_])(?:{alternation})(?![A-Za-z0-9_+#])",
                re.IGNORECASE,
            )
        else:
            self._unambiguous_re = None

    @staticmethod
    def _strip_boilerplate(text: str) -> str:
        # Unescape HTML entities (twice to handle double-escaped Greenhouse content like &amp;nbsp;)
        unescaped = html.unescape(html.unescape(text)).replace("\xa0", " ")
        plain = _HTML_TAG_RE.sub(" ", unescaped)
        collapsed = _MULTI_WS_RE.sub(" ", plain).strip()
        return _EEO_BOILERPLATE_RE.sub("", collapsed)

    @staticmethod
    def _has_tech_context(text: str, start: int, end: int, window: int = 80) -> bool:
        snippet = text[max(0, start - window) : min(len(text), end + window)]
        return _TECH_CONTEXT_RE.search(snippet) is not None

    def extract_from_description(self, description: str | None) -> tuple[list[str], list[str]]:
        """Extract canonical skills from job description; returns (skills, ambiguous_excluded)."""
        if not description or not description.strip():
            return [], []

        cleaned_text = self._strip_boilerplate(description)
        found: dict[str, str] = {}
        ambiguous_excluded: list[str] = []

        if self._unambiguous_re is not None:
            for m in self._unambiguous_re.finditer(cleaned_text):
                matched_key = m.group(0).lower()
                canonical = self._lower_alias_to_canonical.get(matched_key)
                if canonical:
                    found.setdefault(canonical.lower(), canonical)

        # Context-guarded ambiguous terms
        # 1. Go (case-sensitive 'Go', not 'go' or 'Go-to-market', requires tech context)
        if "go" not in found:
            go_matched = False
            go_saw_candidate = False
            for m in _GO_CANDIDATE_RE.finditer(cleaned_text):
                go_saw_candidate = True
                ctx_slice = cleaned_text[max(0, m.start() - 10) : min(len(cleaned_text), m.end() + 20)]
                if _GO_FALSE_RE.search(ctx_slice):
                    continue
                if self._has_tech_context(cleaned_text, m.start(), m.end()):
                    found["go"] = "Go"
                    go_matched = True
                    break
            if go_saw_candidate and not go_matched:
                ambiguous_excluded.append("Go")

        # 2. R (requires explicit RStudio / R programming / Python+R pairing)
        if "r" not in found:
            if _R_STRONG_RE.search(cleaned_text):
                found["r"] = "R"
            elif _R_CANDIDATE_RE.search(cleaned_text):
                ambiguous_excluded.append("R")

        # 3. C (requires C/C++, C programming, ANSI C, etc.)
        if "c" not in found:
            if _C_STRONG_RE.search(cleaned_text):
                found["c"] = "C"
            elif _C_CANDIDATE_RE.search(cleaned_text):
                ambiguous_excluded.append("C")

        # 4. Spring -> Spring Boot (only when Java/Spring ecosystem context present)
        if "spring boot" not in found:
            spring_matched = False
            spring_saw = False
            for m in _SPRING_CANDIDATE_RE.finditer(cleaned_text):
                spring_saw = True
                ctx_slice = cleaned_text[m.start() : min(len(cleaned_text), m.end() + 25)]
                if _SPRING_FALSE_RE.search(ctx_slice):
                    continue
                snippet = cleaned_text[max(0, m.start() - 100) : min(len(cleaned_text), m.end() + 100)]
                if _SPRING_JAVA_RE.search(snippet):
                    found["spring boot"] = "Spring Boot"
                    spring_matched = True
                    break
            if spring_saw and not spring_matched:
                ambiguous_excluded.append("Spring")

        # 5. Excel (requires Microsoft Excel / MS Excel / tool-list context, not "excel at")
        if "excel" not in found:
            if _EXCEL_STRONG_RE.search(cleaned_text):
                found["excel"] = "Excel"
            elif _EXCEL_CANDIDATE_RE.search(cleaned_text):
                ambiguous_excluded.append("Excel")

        # 6. Uppercase CAD (never match lowercase prose "cad")
        if "cad" not in found and _CAD_CANDIDATE_RE.search(cleaned_text):
            found["cad"] = "CAD"

        return list(found.values()), ambiguous_excluded


_DEFAULT_EXTRACTOR = TaxonomySkillExtractor()


def extract_skills(
    explicit_skills: list[str] | None = None,
    description: str | None = None,
    *,
    supplement_from_description: bool = True,
    extractor: TaxonomySkillExtractor | None = None,
) -> SkillExtractionResult:
    """Combine canonical explicit tag classification with taxonomy-matched description extraction."""
    ext = extractor or _DEFAULT_EXTRACTOR
    classified = classify_skill_tags(explicit_skills)

    skill_sources: dict[str, str] = {}
    ordered_skills: list[str] = []

    for canon in classified.technical_skills:
        key = canon.lower()
        if key not in skill_sources:
            skill_sources[key] = "explicit_tag"
            ordered_skills.append(canon)

    is_fallback = len(classified.technical_skills) == 0
    should_extract_desc = bool(description) and (
        supplement_from_description or is_fallback
    )
    ambiguous_excluded: list[str] = []
    used_description_fallback = False
    used_supplementation = False
    if should_extract_desc:
        desc_skills, ambiguous_excluded = ext.extract_from_description(description)
        added_from_desc = 0
        for canon in desc_skills:
            key = canon.lower()
            if key in skill_sources:
                skill_sources[key] = "both"
            else:
                skill_sources[key] = "description"
                ordered_skills.append(canon)
                added_from_desc += 1
        if added_from_desc > 0:
            if is_fallback:
                used_description_fallback = True
            else:
                used_supplementation = True

    matches = [
        SkillExtractionMatch(
            canonical_name=canon,
            source=skill_sources[canon.lower()],
            confidence=1.0 if skill_sources[canon.lower()] in {"explicit_tag", "both"} else 0.85,
        )
        for canon in ordered_skills
    ]
    return SkillExtractionResult(
        skills=ordered_skills,
        matches=matches,
        classified_explicit=classified,
        ambiguous_excluded=ambiguous_excluded,
        used_description_fallback=used_description_fallback,
        used_supplementation=used_supplementation,
    )
