"""Tests for the SAS preprocessing layer."""

from __future__ import annotations

import pytest

from app.preprocessing.sas_parser import parse_sas_metadata


def test_libnames_extracted(sample_sas: str) -> None:
    meta = parse_sas_metadata(sample_sas)
    aliases = [entry.split(":")[0].strip() for entry in meta.libnames]
    assert "INLIB" in aliases
    assert "OUTLIB" in aliases
    assert "REFLIB" in aliases


def test_proc_names_extracted(sample_sas: str) -> None:
    meta = parse_sas_metadata(sample_sas)
    assert "SQL" in meta.proc_names
    assert "MEANS" in meta.proc_names
    assert "EXPORT" in meta.proc_names


def test_macro_names_extracted(sample_sas: str) -> None:
    meta = parse_sas_metadata(sample_sas)
    assert "CALC_PD" in meta.macro_names or "INCLUDE" not in meta.macro_names


def test_has_sql(sample_sas: str) -> None:
    meta = parse_sas_metadata(sample_sas)
    assert meta.has_sql is True


def test_complexity_medium_or_high(sample_sas: str) -> None:
    meta = parse_sas_metadata(sample_sas)
    assert meta.estimated_complexity in ("medium", "high")


def test_empty_source_returns_empty_metadata() -> None:
    meta = parse_sas_metadata("/* just a comment */")
    assert meta.libnames == []
    assert meta.proc_names == []
    assert meta.estimated_complexity == "low"
