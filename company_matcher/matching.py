"""Совместимые обертки для объектно-ориентированного ядра матчера."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .matcher import DEFAULT_THRESHOLD, CompanyMatcher, build_alias_map, exact_match, fuzzy_match

__all__ = [
    "CompanyMatcher",
    "DEFAULT_THRESHOLD",
    "build_alias_map",
    "exact_match",
    "fuzzy_match",
]
