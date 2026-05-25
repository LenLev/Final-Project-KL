"""Ядро объектно-ориентированного матчера компаний.

Этот модуль отвечает за загрузку алиасов, стратегии сопоставления и дефолтный
singleton, используемый обратносуместимыми функциями уровня модуля.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from importlib import resources
from pathlib import Path
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from rapidfuzz import fuzz, process

from .errors import InvalidAliasMapError
from .models import AliasMap
from .normalization import normalize_company_name, normalize_homoglyphs, transliterate_text

LOGGER = logging.getLogger(__name__)
DEFAULT_THRESHOLD = 85
DEFAULT_CACHE_SIZE = 4096
DEFAULT_DATASET_RESOURCE = "data/default_aliases.json"


@dataclass(frozen=True, slots=True)
class ResolutionOutcome:
    """Внутренний объект результата для одного прохода классификации."""

    canonical_name: str | None
    matched_via_fuzzy: bool
    normalized_input: str


class CompanyMatcher:
    """Сопоставляет названия компаний с внутренним индексом алиасов."""

    def __init__(
        self,
        datasource: Mapping[str, Sequence[str]] | str | Path | None = None,
        *,
        alias_map: AliasMap | None = None,
    ) -> None:
        if alias_map is not None:
            self._alias_map = alias_map
        else:
            alias_groups = self._load_alias_groups(datasource)
            self._alias_map = self._build_alias_map(alias_groups)

        self.suggested_aliases: dict[str, list[str]] = {}
        self.unknown_companies: set[str] = set()
        self._normalized_terms = self._alias_map.search_terms
        self._term_to_canonical = self._alias_map.normalized_to_canonical
        self._resolve_cached = lru_cache(maxsize=DEFAULT_CACHE_SIZE)(self._classify_uncached)

    @classmethod
    def from_alias_map(cls, alias_map: AliasMap) -> "CompanyMatcher":
        """Создает матчер на основе заранее построенной карты алиасов."""

        return cls(alias_map=alias_map)

    @property
    def alias_map(self) -> AliasMap:
        """Возвращает неизменяемый индекс алиасов."""

        return self._alias_map

    @staticmethod
    def _load_alias_groups(
        datasource: Mapping[str, Sequence[str]] | str | Path | None,
    ) -> Mapping[str, Sequence[str]]:
        if datasource is None:
            package_resource = resources.files(__package__).joinpath(DEFAULT_DATASET_RESOURCE)
            payload = json.loads(package_resource.read_text(encoding="utf-8"))
            return CompanyMatcher._normalize_payload(payload)

        if isinstance(datasource, Mapping):
            return datasource

        path = Path(datasource)
        if not path.exists():
            raise FileNotFoundError(f"Datasource file not found: {path}")

        if path.suffix.lower() != ".json":
            raise InvalidAliasMapError("Only JSON datasource files are supported")

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise InvalidAliasMapError(f"Invalid JSON datasource: {path}") from exc

        return CompanyMatcher._normalize_payload(payload)

    @staticmethod
    def _normalize_payload(payload: Any) -> Mapping[str, Sequence[str]]:
        if not isinstance(payload, dict):
            raise InvalidAliasMapError("JSON datasource must contain an object mapping canonical names to aliases")

        normalized_payload: dict[str, Sequence[str]] = {}
        for canonical_name, aliases in payload.items():
            if isinstance(aliases, str):
                normalized_payload[str(canonical_name)] = (aliases,)
            elif isinstance(aliases, Sequence):
                normalized_payload[str(canonical_name)] = tuple(str(alias) for alias in aliases)
            else:
                raise InvalidAliasMapError("Each alias group must be a sequence of strings")

        return normalized_payload

    @staticmethod
    def _name_variants(name: str) -> tuple[str, ...]:
        variants = (
            normalize_company_name(name),
            normalize_company_name(normalize_homoglyphs(name)),
            normalize_company_name(transliterate_text(name)),
            normalize_company_name(transliterate_text(normalize_homoglyphs(name))),
        )
        return tuple(dict.fromkeys(variant for variant in variants if variant))

    @staticmethod
    def _query_fragments(name: str, max_window_size: int = 4) -> tuple[str, ...]:
        fragments: list[str] = []
        seen: set[str] = set()

        for variant in CompanyMatcher._name_variants(name):
            tokens = variant.split()
            if not tokens:
                continue

            for start in range(len(tokens)):
                for end in range(start + 1, min(len(tokens), start + max_window_size) + 1):
                    fragment = " ".join(tokens[start:end])
                    if fragment not in seen:
                        seen.add(fragment)
                        fragments.append(fragment)

        return tuple(fragments)

    @classmethod
    def _alias_variants(cls, alias: str) -> tuple[str, ...]:
        return cls._name_variants(alias)

    @classmethod
    def _build_alias_map(
        cls,
        alias_groups: Mapping[str, Sequence[str]],
    ) -> AliasMap:
        normalized_to_canonical: dict[str, str] = {}
        canonical_to_aliases: dict[str, tuple[str, ...]] = {}
        search_terms: list[str] = []

        if not alias_groups:
            LOGGER.debug("Built empty alias map")
            return AliasMap(
                normalized_to_canonical=normalized_to_canonical,
                canonical_to_aliases=canonical_to_aliases,
                search_terms=(),
            )

        for canonical_name, aliases in alias_groups.items():
            if not canonical_name or not str(canonical_name).strip():
                raise InvalidAliasMapError("canonical names must be non-empty strings")

            alias_terms: list[str] = []
            all_aliases = [canonical_name, *aliases]
            for alias in all_aliases:
                for variant in cls._alias_variants(alias):
                    normalized_to_canonical[variant] = canonical_name
                    alias_terms.append(variant)
                    search_terms.append(variant)

            canonical_to_aliases[canonical_name] = tuple(dict.fromkeys(alias_terms))

        deduplicated_search_terms = tuple(dict.fromkeys(search_terms))
        LOGGER.debug("Built alias map with %d search terms", len(deduplicated_search_terms))

        return AliasMap(
            normalized_to_canonical=normalized_to_canonical,
            canonical_to_aliases=canonical_to_aliases,
            search_terms=deduplicated_search_terms,
        )

    @staticmethod
    def _is_strict_entity_extension(query: str, candidate: str) -> bool:
        if query == candidate:
            return False

        compact_query = query.replace(" ", "")
        compact_candidate = candidate.replace(" ", "")
        if compact_query == compact_candidate:
            return False

        shorter, longer = sorted((compact_query, compact_candidate), key=len)
        if len(longer) - len(shorter) < 3:
            return False

        if longer.startswith(shorter):
            return True

        query_tokens = query.split()
        candidate_tokens = candidate.split()
        if len(query_tokens) == 1 and len(candidate_tokens) == 1:
            return shorter in longer or longer in shorter

        return set(query_tokens).issubset(candidate_tokens) or set(candidate_tokens).issubset(query_tokens)

    def exact_match(self, name: str) -> str | None:
        """Разрешает название через точный поиск по нормализованной форме."""

        for candidate in self._name_variants(name):
            canonical = self._term_to_canonical.get(candidate)
            if canonical is not None:
                LOGGER.debug("Exact match '%s' -> '%s'", name, canonical)
                return canonical
        return None

    def fuzzy_match(self, name: str, threshold: int = DEFAULT_THRESHOLD) -> str | None:
        """Разрешает название через нечеткое сопоставление token-sort.

        Кандидат должен пройти порог и не попасть в жесткую путаницу между
        материнской и дочерней сущностью, когда одна компания является лишь
        расширением другой.
        """

        if not self._normalized_terms:
            return None

        query_variants = self._name_variants(name)
        query_fragments = self._query_fragments(name)
        if not query_variants and not query_fragments:
            return None

        best_canonical: str | None = None
        best_score = -1.0

        for query in (*query_variants, *query_fragments):
            match = process.extractOne(query, self._normalized_terms, scorer=fuzz.token_sort_ratio)
            if match is None:
                continue

            matched_term, score, _ = match
            canonical = self._term_to_canonical.get(matched_term)
            if canonical is None:
                continue

            required_threshold = threshold
            if self._is_strict_entity_extension(query, matched_term):
                required_threshold = max(required_threshold, 97)

            if score >= required_threshold and score > best_score:
                best_canonical = canonical
                best_score = score

        if best_canonical is not None:
            LOGGER.debug("Fuzzy match '%s' -> '%s' with score %.2f", name, best_canonical, best_score)

        return best_canonical

    def _resolve_uncached(self, name: str, threshold: int) -> str | None:
        outcome = self._classify_uncached(name, threshold)
        return outcome.canonical_name

    def _classify_uncached(self, name: str, threshold: int) -> ResolutionOutcome:
        normalized_input = normalize_company_name(name)

        canonical = self.exact_match(name)
        if canonical is not None:
            return ResolutionOutcome(canonical_name=canonical, matched_via_fuzzy=False, normalized_input=normalized_input)

        canonical = self.fuzzy_match(name, threshold=threshold)
        if canonical is not None:
            return ResolutionOutcome(canonical_name=canonical, matched_via_fuzzy=True, normalized_input=normalized_input)

        return ResolutionOutcome(canonical_name=None, matched_via_fuzzy=False, normalized_input=normalized_input)

    def _track_resolution(self, name: str, outcome: ResolutionOutcome) -> None:
        if outcome.canonical_name is not None and outcome.matched_via_fuzzy:
            suggested = self.suggested_aliases.setdefault(outcome.canonical_name, [])
            if name not in suggested:
                suggested.append(name)
            return

        if outcome.canonical_name is None and outcome.normalized_input:
            self.unknown_companies.add(outcome.normalized_input)

    def resolve(self, name: str, threshold: int = DEFAULT_THRESHOLD) -> str | None:
        """Разрешает название компании к каноническому тегу."""

        outcome = self._resolve_cached(name, threshold)
        self._track_resolution(name, outcome)
        return outcome.canonical_name

    def get_suggested_aliases(self) -> dict[str, list[str]]:
        """Возвращает копию предложенных алиасов, найденных через fuzzy-поиск."""

        return {canonical_name: list(raw_names) for canonical_name, raw_names in self.suggested_aliases.items()}

    def get_unknown_companies(self) -> set[str]:
        """Возвращает копию ненайденных нормализованных названий компаний."""

        return set(self.unknown_companies)


DEFAULT_MATCHER = CompanyMatcher()


def _coerce_matcher(matcher: CompanyMatcher | AliasMap | None) -> CompanyMatcher:
    if matcher is None:
        return DEFAULT_MATCHER
    if isinstance(matcher, CompanyMatcher):
        return matcher
    if isinstance(matcher, AliasMap):
        return CompanyMatcher.from_alias_map(matcher)
    raise TypeError("matcher must be a CompanyMatcher, AliasMap, or None")


def build_alias_map(alias_groups: Mapping[str, Sequence[str]] | None = None) -> AliasMap:
    """Строит карту алиасов по тем же правилам, что и экземпляр матчера."""

    if alias_groups is None:
        alias_groups = CompanyMatcher._load_alias_groups(None)

    return CompanyMatcher._build_alias_map(alias_groups)


def exact_match(name: str, matcher: CompanyMatcher | AliasMap | None = None) -> str | None:
    """Обратносуместимая обертка для точного сопоставления."""

    active_matcher = _coerce_matcher(matcher)
    return active_matcher.exact_match(name)


def fuzzy_match(
    name: str,
    matcher: CompanyMatcher | AliasMap | None = None,
    threshold: int = DEFAULT_THRESHOLD,
) -> str | None:
    """Обратносуместимая обертка для нечеткого сопоставления."""

    if isinstance(matcher, int) and threshold == DEFAULT_THRESHOLD:
        threshold = matcher
        matcher = None

    active_matcher = _coerce_matcher(matcher)
    return active_matcher.fuzzy_match(name, threshold=threshold)


def resolve_company(
    name: str,
    threshold: int = DEFAULT_THRESHOLD,
    matcher: CompanyMatcher | AliasMap | None = None,
) -> str | None:
    """Разрешает название через дефолтный singleton или переданный матчер.

    Второй позиционный аргумент оставлен гибким ради обратной совместимости:
    вызывающий код может передать либо явный порог, либо заранее собранный
    матчер.
    """

    if isinstance(threshold, (CompanyMatcher, AliasMap)) and matcher is None:
        matcher = threshold
        threshold = DEFAULT_THRESHOLD

    active_matcher = _coerce_matcher(matcher)
    return active_matcher.resolve(name, threshold=threshold)
