"""
Regex-based SAS code metadata extractor.

Parses LIBNAME assignments, PROC names, macro definitions/calls,
input/output dataset references, and logical step sections from
raw SAS source code. No execution — pure static analysis.
"""

from __future__ import annotations

import re

from app.agent.models import ParsedSASMetadata

# ── Compiled patterns ─────────────────────────────────────────────────────────

_RE_LIBNAME = re.compile(
    r"^\s*LIBNAME\s+(\w+)\s+['\"]?([^;'\"]+)['\"]?\s*;",
    re.IGNORECASE | re.MULTILINE,
)
_RE_PROC = re.compile(
    r"^\s*PROC\s+(\w+)\b",
    re.IGNORECASE | re.MULTILINE,
)
_RE_DATA_STEP = re.compile(
    r"^\s*DATA\s+(\w[\w.]*)\s*;",
    re.IGNORECASE | re.MULTILINE,
)
_RE_MACRO_DEF = re.compile(
    r"^\s*%MACRO\s+(\w+)\b",
    re.IGNORECASE | re.MULTILINE,
)
_RE_MACRO_CALL = re.compile(
    r"%(\w+)\s*(?:\(|;)",
    re.IGNORECASE,
)
_RE_INPUT = re.compile(
    r"(?:SET|MERGE|FROM)\s+([\w.]+(?:\s+[\w.]+)*)\s*[;(\n]",
    re.IGNORECASE,
)
_RE_OUTPUT = re.compile(
    r"(?:OUTPUT\s+(?:OUT\s*=\s*)?([\w.]+)"
    r"|INTO\s+([\w.]+)"
    r"|CREATE\s+TABLE\s+([\w.]+)"
    r"|PROC\s+EXPORT\s+[^;]*?DATA\s*=\s*([\w.]+))",
    re.IGNORECASE,
)
# Logical section markers: comment headers like /* ── Step N: ... */
_RE_SECTION_COMMENT = re.compile(
    r"/\*\s*[-─=*]+\s*(?:step\s*\d+|phase\s*\d+|section\s*\d+|part\s*\d+|stage\s*\d+|\d+\.)[^\n]*\*/",
    re.IGNORECASE,
)


def parse_sas_metadata(source: str) -> ParsedSASMetadata:
    """Return structured metadata extracted from SAS source code."""
    libnames = [
        f"{m.group(1).upper()}: {m.group(2).strip()}"
        for m in _RE_LIBNAME.finditer(source)
    ]

    proc_names = list({m.group(1).upper() for m in _RE_PROC.finditer(source)})

    macro_defs  = {m.group(1).upper() for m in _RE_MACRO_DEF.finditer(source)}
    macro_calls = {m.group(1).upper() for m in _RE_MACRO_CALL.finditer(source)}
    _sas_builtins = {
        "IF", "DO", "END", "PUT", "LET", "GLOBAL", "LOCAL",
        "INCLUDE", "MEND", "MACRO", "SYSFUNC", "EVAL",
    }
    macro_names = sorted((macro_defs | macro_calls) - _sas_builtins)

    input_tables: list[str] = []
    for m in _RE_INPUT.finditer(source):
        tables = m.group(1).split()
        input_tables.extend(t.upper() for t in tables if "." in t or t.upper() == t)

    output_tables: list[str] = []
    for m in _RE_OUTPUT.finditer(source):
        for i in range(1, 5):
            val = m.group(i)
            if val:
                output_tables.append(val.upper())

    has_sql    = bool(re.search(r"PROC\s+SQL\b", source, re.IGNORECASE))
    has_macros = bool(macro_defs or macro_calls - _sas_builtins)

    complexity = _estimate_complexity(source, proc_names, macro_names, has_sql)

    # Count raw logical steps so the orchestrator can hint the LLM on box count
    proc_step_count = len(list(_RE_PROC.finditer(source)))
    data_step_count = len(list(_RE_DATA_STEP.finditer(source)))
    section_comment_count = len(_RE_SECTION_COMMENT.findall(source))
    suggested_boxes = _suggest_box_count(
        source, proc_step_count, data_step_count,
        section_comment_count, len(macro_names),
    )

    return ParsedSASMetadata(
        libnames=libnames[:10],
        proc_names=proc_names[:15],
        macro_names=macro_names[:15],
        input_tables=list(dict.fromkeys(input_tables))[:10],
        output_tables=list(dict.fromkeys(output_tables))[:10],
        has_sql=has_sql,
        has_macros=has_macros,
        estimated_complexity=complexity,
        suggested_boxes=suggested_boxes,
        proc_step_count=proc_step_count,
        data_step_count=data_step_count,
    )


def _estimate_complexity(
    source: str,
    proc_names: list[str],
    macro_names: list[str],
    has_sql: bool,
) -> str:
    score = 0
    score += len(proc_names)
    score += len(macro_names) * 2
    score += 3 if has_sql else 0
    score += len(source) // 2000       # +1 per 2 KB
    if "MERGE" in source.upper():
        score += 2
    if re.search(r"ARRAY\s+\w+", source, re.IGNORECASE):
        score += 2
    if score <= 4:
        return "low"
    if score <= 12:
        return "medium"
    return "high"


def _suggest_box_count(
    source: str,
    proc_steps: int,
    data_steps: int,
    section_comments: int,
    macro_count: int,
) -> int:
    """
    Estimate how many diagram boxes a SAS program should produce.

    Priority order:
      1. Explicit section comments (/* Step N: ... */) — most reliable
      2. Total distinct PROC + DATA step groups
      3. Line count as a fallback

    Clamped to [4, 20].
    """
    if section_comments >= 4:
        # Author has already divided the code into sections
        return min(max(section_comments, 4), 20)

    # Each PROC and each DATA step that writes a permanent (lib.) dataset
    # counts as a logical unit; group runs of the same PROC type
    raw_steps = proc_steps + data_steps + macro_count

    line_count = source.count("\n") + 1

    if line_count < 150:
        boxes = max(4, min(raw_steps, 6))
    elif line_count < 500:
        boxes = max(5, min(raw_steps, 8))
    elif line_count < 1500:
        boxes = max(6, min(raw_steps, 12))
    elif line_count < 4000:
        boxes = max(8, min(raw_steps, 16))
    else:
        boxes = max(10, min(raw_steps, 20))

    return boxes
