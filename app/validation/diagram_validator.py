"""
Structural validator for generated diagrams.

Checks (hard failures that trigger a retry):
  1. Output is wrapped in a fenced code block (```).
  2. Box count within allowed range [4–20].
  3. Arrow connectors = box_count - 1.
  4. First box signals purpose; last box signals output.
  5. Every box has 2–5 bullet items.
  6. FUNCTIONAL diagrams contain no SAS keywords/syntax.

Deliberately NOT checked (cosmetic, not correctness):
  - Content line width  ← SAS paths/identifiers naturally exceed 25 chars;
                          the visual renderer wraps them; raw ASCII is still
                          readable. Enforcing this causes spurious retries.
"""

from __future__ import annotations

import re

from app.agent.models import DiagramMode

# ── Boundary header keywords (first / last box only) ─────────────────────────

_FUNCTIONAL_FIRST_KEYWORDS = ["REQUIREMENT", "OBJECTIVE", "PURPOSE", "BUSINESS", "GOAL"]
_FUNCTIONAL_LAST_KEYWORDS  = ["OUTPUT", "REPORT", "DELIVERY", "RESULT", "FEED", "GENERATION"]
_TECHNICAL_FIRST_KEYWORDS  = ["TRIGGER", "JOB", "SCHEDULE", "INIT", "START"]
_TECHNICAL_LAST_KEYWORDS   = ["OUTPUT", "LOAD", "EXPORT", "DELIVER", "WRITE", "FILE"]

# SAS terms forbidden in FUNCTIONAL diagrams
_FUNCTIONAL_FORBIDDEN = re.compile(
    r"\b(DATA\s+STEP|PROC\s+\w+|LIBNAME|%macro|%mend|%include"
    r"|PROC\s+SQL|PROC\s+MEANS|PROC\s+SORT|PROC\s+FREQ"
    r"|PROC\s+REPORT|PROC\s+EXPORT|PROC\s+IMPORT|PROC\s+FORMAT"
    r"|SET\s+\w+\.\w+|MERGE\s+\w+\.\w+|RETAIN\b|ARRAY\b"
    r"|INLIB\.|OUTLIB\.|WORK\.|REFLIB\.|SASHELP\."
    r"|&\w+|%\w+\()",
    re.IGNORECASE,
)

_BOX_BORDER_PATTERN    = re.compile(r"^\+--+\+\s*$", re.MULTILINE)
_ARROW_PATTERN         = re.compile(r"\n[ \t]*\|[ \t]*\n[ \t]*v[ \t]*\n")
_PROVENANCE_COMMENT_RE = re.compile(r"<!--\s*prompt:[^>]+-->", re.IGNORECASE)

_MIN_BOXES   = 4
_MAX_BOXES   = 20
_MIN_BULLETS = 2
_MAX_BULLETS = 5


class DiagramValidationError(Exception):
    """Raised when a generated diagram fails structural checks."""


def validate_diagram(diagram: str, mode: DiagramMode) -> None:
    """Raise DiagramValidationError with actionable feedback if invalid."""
    if mode == DiagramMode.BOTH:
        _validate_both(diagram)
    elif mode == DiagramMode.FUNCTIONAL:
        _validate_single(diagram, "FUNCTIONAL")
    else:
        _validate_single(diagram, "TECHNICAL")


# ── Internal helpers ──────────────────────────────────────────────────────────

def _strip_provenance(text: str) -> str:
    return _PROVENANCE_COMMENT_RE.sub("", text)


def _validate_single(diagram: str, mode_str: str) -> None:
    errors: list[str] = []
    diagram = _strip_provenance(diagram)

    # 1. Fenced code block
    if diagram.count("```") < 2:
        errors.append("Output must be wrapped in a fenced code block (```...```).")

    content = _extract_fenced(diagram)

    # 2. Box count in range
    border_count = len(_BOX_BORDER_PATTERN.findall(content))
    box_count    = border_count // 2
    if not (_MIN_BOXES <= box_count <= _MAX_BOXES):
        errors.append(
            f"Box count {box_count} is outside the allowed range "
            f"[{_MIN_BOXES}–{_MAX_BOXES}]. Each box must use +--...--+ borders."
        )

    # 3. Arrow connectors = box_count - 1
    expected_arrows = max(box_count - 1, 0)
    arrow_count     = len(_ARROW_PATTERN.findall(content))
    if arrow_count < expected_arrows:
        errors.append(
            f"Expected {expected_arrows} arrow connectors for {box_count} boxes, "
            f"found {arrow_count}."
        )

    # 4. Boundary box header check
    _check_boundary_headers(content, mode_str, errors)

    # 5. Per-box bullet count
    errors.extend(_validate_box_bullets(content))

    # 6. No SAS syntax in FUNCTIONAL output
    if mode_str == "FUNCTIONAL":
        hit = _FUNCTIONAL_FORBIDDEN.search(content)
        if hit:
            errors.append(
                f"FUNCTIONAL diagram must not contain SAS syntax. "
                f"Found: '{hit.group()[:40]}'. "
                "Translate to plain business language."
            )

    if errors:
        raise DiagramValidationError(
            f"[{mode_str} diagram] " + " | ".join(errors)
        )


def _validate_both(diagram: str) -> None:
    errors: list[str] = []

    if "## FUNCTIONAL FLOW DIAGRAM" not in diagram:
        errors.append("Missing '## FUNCTIONAL FLOW DIAGRAM' header.")
    if "## TECHNICAL FLOW DIAGRAM" not in diagram:
        errors.append("Missing '## TECHNICAL FLOW DIAGRAM' header.")

    fence_count = diagram.count("```")
    if fence_count < 4:
        errors.append(
            f"BOTH mode requires 2 fenced code blocks (4 fence markers), "
            f"found {fence_count // 2} block(s)."
        )

    if errors:
        raise DiagramValidationError("[BOTH mode] " + " | ".join(errors))

    parts     = re.split(r"##\s+(?:FUNCTIONAL|TECHNICAL)\s+FLOW\s+DIAGRAM", diagram)
    func_part = parts[1] if len(parts) > 1 else ""
    tech_part = parts[2] if len(parts) > 2 else ""

    if func_part:
        _validate_single(func_part, "FUNCTIONAL")
    if tech_part:
        _validate_single(tech_part, "TECHNICAL")


def _check_boundary_headers(content: str, mode_str: str, errors: list[str]) -> None:
    segments      = _BOX_BORDER_PATTERN.split(content)
    box_interiors = [s for i, s in enumerate(segments) if i % 2 == 1]
    if len(box_interiors) < 2:
        return

    first_box = box_interiors[0].upper()
    last_box  = box_interiors[-1].upper()

    first_kw = _FUNCTIONAL_FIRST_KEYWORDS if mode_str == "FUNCTIONAL" else _TECHNICAL_FIRST_KEYWORDS
    last_kw  = _FUNCTIONAL_LAST_KEYWORDS  if mode_str == "FUNCTIONAL" else _TECHNICAL_LAST_KEYWORDS

    if not any(kw in first_box for kw in first_kw):
        errors.append(
            f"First box should describe the job purpose/trigger "
            f"(expected one of: {', '.join(first_kw)})."
        )
    if not any(kw in last_box for kw in last_kw):
        errors.append(
            f"Last box should describe outputs/delivery "
            f"(expected one of: {', '.join(last_kw)})."
        )


def _validate_box_bullets(content: str) -> list[str]:
    errors        = []
    segments      = _BOX_BORDER_PATTERN.split(content)
    box_interiors = [s for i, s in enumerate(segments) if i % 2 == 1]

    for idx, interior in enumerate(box_interiors, start=1):
        bullet_lines = [
            ln for ln in interior.splitlines()
            if re.match(r"^\|\s*-\s+", ln)
        ]
        count = len(bullet_lines)
        if count < _MIN_BULLETS:
            errors.append(
                f"Box {idx} has {count} bullet item(s); minimum is {_MIN_BULLETS}."
            )
        elif count > _MAX_BULLETS:
            errors.append(
                f"Box {idx} has {count} bullet items; maximum is {_MAX_BULLETS}."
            )
    return errors


def _extract_fenced(text: str) -> str:
    match = re.search(r"```[^\n]*\n(.*?)```", text, re.DOTALL)
    return match.group(1) if match else text
