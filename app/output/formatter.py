"""
Output formatter — converts DiagramResponse to the requested format.

Supported output_format values: "text" | "markdown" | "json"
"""

from __future__ import annotations

import json

from app.agent.models import DiagramResponse


def format_response(response: DiagramResponse, output_format: str) -> str | dict:
    """Return the diagram in the requested format."""
    if output_format == "json":
        return response.model_dump(mode="json")
    if output_format == "markdown":
        return _to_markdown(response)
    return response.diagram  # plain text (default)


def _to_markdown(r: DiagramResponse) -> str:
    mode_label = r.mode.value.title()
    lines = [
        f"# {r.job_name} — {mode_label} Flow Diagram",
        "",
        r.diagram,
        "",
        "---",
        f"**Model:** `{r.model_used}`  |  "
        f"**Input hash:** `{r.input_hash[:12]}...`  |  "
        f"**Tokens:** {r.input_tokens} in / {r.output_tokens} out",
    ]
    if r.cache_read_tokens:
        lines[-1] += f"  |  **Cache hit:** {r.cache_read_tokens} tokens"
    return "\n".join(lines)
