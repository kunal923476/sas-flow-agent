from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class DiagramMode(str, Enum):
    FUNCTIONAL = "FUNCTIONAL"
    TECHNICAL = "TECHNICAL"
    BOTH = "BOTH"


class SourceType(str, Enum):
    SAS_CODE = "SAS_CODE"
    BRD = "BRD"
    DESCRIPTION = "DESCRIPTION"


class DiagramRequest(BaseModel):
    mode: DiagramMode
    job_name: str = Field(..., min_length=1, max_length=200)
    source_type: SourceType
    source_content: str = Field(..., min_length=1, max_length=500_000)
    domain_context: str | None = Field(None, max_length=2000)
    use_bulk_model: bool = False
    use_complex_model: bool = False
    output_format: str = Field("text", pattern="^(text|json|markdown)$")

    @field_validator("source_content")
    @classmethod
    def strip_source(cls, v: str) -> str:
        return v.strip()


class DiagramResponse(BaseModel):
    job_name: str
    mode: DiagramMode
    diagram: str
    model_used: str
    input_hash: str
    validation_passed: bool
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class BatchDiagramRequest(BaseModel):
    requests: list[DiagramRequest] = Field(..., min_length=1, max_length=100)


class BatchDiagramResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    results: list[DiagramResponse | dict[str, str]]


class ParsedSASMetadata(BaseModel):
    libnames: list[str] = Field(default_factory=list)
    proc_names: list[str] = Field(default_factory=list)
    macro_names: list[str] = Field(default_factory=list)
    input_tables: list[str] = Field(default_factory=list)
    output_tables: list[str] = Field(default_factory=list)
    has_sql: bool = False
    has_macros: bool = False
    estimated_complexity: str = "low"
    suggested_boxes: int = 6
    proc_step_count: int = 0
    data_step_count: int = 0
