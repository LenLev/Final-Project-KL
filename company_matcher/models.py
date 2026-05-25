"""Модели данных для хранения нормализованных алиасов."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True, slots=True)
class AliasMap:
    """Неизменяемая структура поиска, используемая точным и нечетким сопоставлением."""

    normalized_to_canonical: Mapping[str, str]
    canonical_to_aliases: Mapping[str, tuple[str, ...]]
    search_terms: tuple[str, ...]
