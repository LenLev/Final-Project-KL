"""Инструментарий для нормализации и сопоставления названий компаний."""

from .matcher import CompanyMatcher, build_alias_map, exact_match, fuzzy_match, resolve_company
from .normalization import normalize_company_name, normalize_homoglyphs, transliterate_text

__all__ = [
    "CompanyMatcher",
    "build_alias_map",
    "exact_match",
    "fuzzy_match",
    "normalize_company_name",
    "normalize_homoglyphs",
    "resolve_company",
    "transliterate_text",
]
