"""Утилиты для нормализации текста.

Пайплайн намеренно разбит на небольшие части, чтобы позже проект можно было
расширить языковым определением, эмбеддингами или правилами под разные рынки.
"""

from __future__ import annotations

import logging
import re

from unidecode import unidecode

from .errors import InvalidCompanyNameError

LOGGER = logging.getLogger(__name__)

LEGAL_FORMS: frozenset[str] = frozenset(
    {
        "ооо",
        "пao",
        "пао",
        "оао",
        "ао",
        "нко",
        "фгуп",
        "гк",
        "ooo",
        "pao",
        "ao",
        "oao",
        "llc",
        "inc",
        "ag",
        "gmbh",
        "plc",
        "ltd",
        "corp",
        "pjsc",
    }
)
WRAPPER_PATTERN = re.compile(r'[«»“”"\'`\[\]\(\){}]')
SEPARATOR_PATTERN = re.compile(r"[-_&+/\\]+")
MULTISPACE_PATTERN = re.compile(r"\s+")

HOMOGLYPH_TRANSLATION = str.maketrans(
    {
        "A": "А",
        "a": "а",
        "C": "С",
        "c": "с",
        "E": "Е",
        "e": "е",
        "O": "О",
        "o": "о",
        "P": "Р",
        "p": "р",
    }
)


def transliterate_text(text: str) -> str:
    """Транслитерирует кириллицу и другие письменности в ASCII-совместимый вид."""

    return unidecode(text)


def normalize_homoglyphs(text: str) -> str:
    """Заменяет небольшой набор латинских хомоглифов на кириллические аналоги."""

    return text.translate(HOMOGLYPH_TRANSLATION)


def _strip_edge_legal_forms(tokens: list[str], strip_suffix: bool) -> list[str]:
    start = 0
    end = len(tokens)

    while start < end and tokens[start] in LEGAL_FORMS:
        start += 1

    if strip_suffix:
        while end > start and tokens[end - 1] in LEGAL_FORMS:
            end -= 1

    return tokens[start:end]


def _has_wrappers(text: str) -> bool:
    return bool(WRAPPER_PATTERN.search(text))


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    current_token: list[str] = []

    for character in text:
        if character.isalnum():
            current_token.append(character)
            continue

        if current_token:
            tokens.append("".join(current_token))
            current_token = []

    if current_token:
        tokens.append("".join(current_token))

    return tokens


def normalize_company_name(company_name: str) -> str:
    """Нормализует название компании для последующего сопоставления.

    Шаги:
    - приводим к нижнему регистру
    - удаляем ОПФ
    - убираем спецсимволы
    - схлопываем лишние пробелы
    """

    if company_name is None or not str(company_name).strip():
        raise InvalidCompanyNameError("company_name must be a non-empty string")

    normalized = company_name.strip().lower().replace("\xa0", " ")
    normalized = WRAPPER_PATTERN.sub(" ", normalized)
    normalized = SEPARATOR_PATTERN.sub(" ", normalized)
    normalized = normalized.replace("№", " ")
    normalized = normalized.replace(".", " ").replace(",", " ").replace(";", " ")
    normalized = normalized.replace(":", " ")
    normalized = normalized.replace("!", " ").replace("?", " ")
    normalized = normalized.replace("+", " ")
    normalized = normalized.replace("\u2014", " ").replace("\u2013", " ")

    tokens = _tokenize(normalized)
    filtered_tokens = _strip_edge_legal_forms(tokens, strip_suffix=not _has_wrappers(company_name))
    collapsed = " ".join(filtered_tokens)
    result = MULTISPACE_PATTERN.sub(" ", collapsed).strip()

    LOGGER.debug("Normalized company name '%s' -> '%s'", company_name, result)
    return result
