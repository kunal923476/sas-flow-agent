"""
Keyword-based RAG context builder.

Constructs an ADDITIONAL_CONTEXT string injected into the user
message so Claude has domain-specific knowledge without ML deps.
"""

from __future__ import annotations

import logging

from app.agent.models import DiagramRequest, ParsedSASMetadata
from app.rag.knowledge_base import (
    find_matching_templates,
    get_business_glossary,
    get_libname_mappings,
    lookup_libname,
)

logger = logging.getLogger(__name__)

_MAX_GLOSSARY_TERMS = 8
_MAX_TEMPLATE_LINES = 12


def build_rag_context(
    request: DiagramRequest,
    sas_meta: ParsedSASMetadata | None,
) -> str:
    """Return a formatted context block or empty string."""
    sections: list[str] = []

    # 1. LIBNAME alias descriptions
    if sas_meta and sas_meta.libnames:
        lib_lines = _resolve_libnames(sas_meta.libnames)
        if lib_lines:
            sections.append("LIBRARY MAPPINGS:\n" + "\n".join(lib_lines))

    # 2. Domain glossary terms present in the source
    glossary_section = _match_glossary_terms(request.source_content, request.domain_context)
    if glossary_section:
        sections.append(glossary_section)

    # 3. Matching regulatory templates
    template_section = _match_regulatory_templates(request.source_content, request.job_name)
    if template_section:
        sections.append(template_section)

    return "\n\n".join(sections)


def _resolve_libnames(raw_libnames: list[str]) -> list[str]:
    """
    raw_libnames are "ALIAS: /path" strings from the SAS parser.
    Enrich the alias portion with a description from the KB.
    """
    lines: list[str] = []
    for entry in raw_libnames:
        alias = entry.split(":")[0].strip()
        description = lookup_libname(alias)
        if description:
            lines.append(f"  {entry}  →  {description}")
        else:
            lines.append(f"  {entry}")
    return lines


def _match_glossary_terms(source: str, domain_context: str | None) -> str:
    lower = source.lower()
    if domain_context:
        lower += " " + domain_context.lower()

    glossary = get_business_glossary()
    matched: list[str] = []

    for term, definition in {**glossary.get("terms", {}),
                               **glossary.get("regulatory_frameworks", {})}.items():
        if term.lower() in lower:
            matched.append(f"  {term}: {definition}")
        if len(matched) >= _MAX_GLOSSARY_TERMS:
            break

    if not matched:
        return ""
    return "DOMAIN GLOSSARY (terms detected in source):\n" + "\n".join(matched)


def _match_regulatory_templates(source: str, job_name: str) -> str:
    combined = source + " " + job_name
    matches = find_matching_templates(combined)
    if not matches:
        return ""

    lines: list[str] = ["REGULATORY CONTEXT:"]
    for name, tmpl in matches[:2]:  # cap at 2 templates to avoid bloat
        lines.append(f"  Template: {name} — {tmpl.get('description', '')}")
        inputs = ", ".join(tmpl.get("typical_inputs", [])[:3])
        outputs = ", ".join(tmpl.get("typical_outputs", [])[:3])
        if inputs:
            lines.append(f"    Typical inputs : {inputs}")
        if outputs:
            lines.append(f"    Typical outputs: {outputs}")
        lines.append(f"    Frequency      : {tmpl.get('submission_frequency', 'N/A')}")
        if len(lines) > _MAX_TEMPLATE_LINES:
            break

    return "\n".join(lines)
