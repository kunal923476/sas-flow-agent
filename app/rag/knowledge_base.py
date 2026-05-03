"""
In-process knowledge base loader.

Loads JSON knowledge files once at import time and exposes
typed accessors. No ML embeddings — keyword-match retrieval only.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

_KB_DIR = Path(__file__).parent.parent.parent / "knowledge"


def _load(filename: str) -> dict:
    path = _KB_DIR / filename
    if not path.exists():
        logger.warning("Knowledge file not found: %s", path)
        return {}
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def get_libname_mappings() -> dict:
    return _load("libname_mappings.json")


@lru_cache(maxsize=1)
def get_business_glossary() -> dict:
    return _load("business_glossary.json")


@lru_cache(maxsize=1)
def get_regulatory_templates() -> dict:
    return _load("regulatory_templates.json")


def lookup_libname(alias: str) -> str | None:
    """Return description for a LIBNAME alias, or None if unknown."""
    aliases = get_libname_mappings().get("standard_aliases", {})
    return aliases.get(alias.upper())


def lookup_term(term: str) -> str | None:
    """Return definition for a business/regulatory term, or None."""
    glossary = get_business_glossary()
    terms = glossary.get("terms", {})
    frameworks = glossary.get("regulatory_frameworks", {})
    return terms.get(term) or frameworks.get(term)


def get_template(name: str) -> dict | None:
    """Return a regulatory template dict by name, or None."""
    templates = get_regulatory_templates().get("templates", {})
    return templates.get(name)


def find_matching_templates(text: str) -> list[tuple[str, dict]]:
    """Return (name, template) pairs whose key terms appear in text."""
    lower = text.lower()
    result = []
    for name, tmpl in get_regulatory_templates().get("templates", {}).items():
        keywords = name.lower().replace("_", " ").split()
        if any(kw in lower for kw in keywords):
            result.append((name, tmpl))
    return result
