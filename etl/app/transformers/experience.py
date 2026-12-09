"""Thin bridge loading the canonical experience classifier from backend without duplication."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

_VALID_EXPERIENCE_LEVELS = frozenset(
    {"fresher", "internship", "junior", "mid", "senior", "not_specified"}
)
_VALID_CLASSIFICATION_STATUSES = frozenset({"confirmed", "ambiguous", "not_specified"})


def _load_backend_classifier_module() -> ModuleType:
    classifier_path = (
        Path(__file__).resolve().parents[3]
        / "backend"
        / "app"
        / "services"
        / "experience_classifier.py"
    )
    if not classifier_path.is_file():
        raise FileNotFoundError(
            f"Canonical experience classifier not found at {classifier_path}"
        )

    module_name = "_shared_backend_experience_classifier"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing

    spec = importlib.util.spec_from_file_location(module_name, classifier_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to create module spec for {classifier_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_MOD = _load_backend_classifier_module()

CLASSIFIER_VERSION: str = _MOD.CLASSIFIER_VERSION
ExperienceClassification = _MOD.ExperienceClassification


def classify_experience(title: str | None, description: str | None) -> Any:
    """Delegate experience classification to the canonical backend classifier."""
    result = _MOD.classify_experience(title, description)
    validate_experience_classification(result)
    return result


def validate_experience_classification(result: Any) -> None:
    """Ensure classifier output satisfies PostgreSQL Migration 004 CHECK constraints."""
    if result.experience_level not in _VALID_EXPERIENCE_LEVELS:
        raise ValueError(f"Invalid experience_level: {result.experience_level!r}")
    if result.classification_status not in _VALID_CLASSIFICATION_STATUSES:
        raise ValueError(
            f"Invalid classification_status: {result.classification_status!r}"
        )
    if not result.classifier_version or not str(result.classifier_version).strip():
        raise ValueError("classifier_version must be non-empty")
    y_min = result.required_years_min
    y_max = result.required_years_max
    if y_min is not None and y_min < 0:
        raise ValueError(f"required_years_min must be >= 0, got {y_min!r}")
    if y_max is not None and y_max < 0:
        raise ValueError(f"required_years_max must be >= 0, got {y_max!r}")
    if y_min is not None and y_max is not None and y_max < y_min:
        raise ValueError(f"required_years_max ({y_max}) < required_years_min ({y_min})")
