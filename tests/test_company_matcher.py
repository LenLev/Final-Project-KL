from __future__ import annotations

import pytest
from company_matcher import (
    build_alias_map,
    exact_match,
    fuzzy_match,
    normalize_company_name,
    resolve_company,
)


@pytest.fixture
def alias_map():
    return build_alias_map()


# =====================================================================
# 1. ТЕСТЫ НА НОРМАЛИЗАЦИЮ НАЗВАНИЙ (normalize_company_name)
# =====================================================================

def test_normalize_handles_diverse_legal_forms() -> None:
    """Проверка удаления редких, устаревших и иностранных ОПФ."""
    assert normalize_company_name("ФГУП «Почта России»") == "почта россии"
    assert normalize_company_name("ГК Ростех") == "ростех"
    assert normalize_company_name("Apple Inc.") == "apple"
    assert normalize_company_name("Siemens AG") == "siemens"
    assert normalize_company_name("Volkswagen GmbH") == "volkswagen"
    assert normalize_company_name("НКО «Яндекс.Деньги»") == "яндекс деньги"


def test_normalize_handles_tricky_punctuation_and_whitespace() -> None:
    """Проверка очистки от неразрывных пробелов, знаков №, &, +, _ и спецсимволов."""
    assert normalize_company_name("ООО «М.Видео-Эльдорадо»") == "м видео эльдорадо"
    assert normalize_company_name("Marks & Spencer") == "marks spencer"
    assert normalize_company_name("H&M Hennes & Mauritz") == "h m hennes mauritz"
    assert normalize_company_name("Завод №9") == "завод 9"
    assert normalize_company_name("ПАО\xa0Северсталь") == "северсталь"  # \xa0 - non-breaking space
    assert normalize_company_name("Wildberries_Official") == "wildberries official"
    assert normalize_company_name("1+1 Медиа") == "1 1 медиа"


def test_normalize_strips_nested_quotes_and_brackets() -> None:
    """Сложная вложенность кавычек разного типа, которая часто встречается в договорах."""
    assert normalize_company_name('ООО "Компания "Базовый Элемент"') == "компания базовый элемент"
    assert normalize_company_name("АО «ТД „Перекресток“»") == "тд перекресток"
    assert normalize_company_name("[[ Группа компаний 'ПИК' ]]") == "группа компаний пик"


# =====================================================================
# 2. ТЕСТЫ НА СТРОГОЕ СОВПАДЕНИЕ (exact_match)
# =====================================================================

def test_exact_match_with_complex_brands(alias_map) -> None:
    """Точное совпадение с учетом аббревиатур и исторических переименований."""
    # Предполагаем, что в alias_map зашиты синонимы для крупных компаний
    assert exact_match("РЖД", alias_map) == "Российские железные дороги"
    assert exact_match("ОАО Российские Железные Дороги", alias_map) == "Российские железные дороги"
    
    assert exact_match("Т-Банк", alias_map) == "Т-Банк"
    assert exact_match("Тинькофф Банк", alias_map) == "Т-Банк"
    assert exact_match("АО ТКС БАНК", alias_map) == "Т-Банк"


def test_exact_match_different_word_orders(alias_map) -> None:
    """Точное совпадение не должно зависеть от порядка слов в ОПФ, если это заложено в нормализацию."""
    assert exact_match("Альфа-Банк АО", alias_map) == "Альфа-Банк"
    assert exact_match("АО Альфа-Банк", alias_map) == "Альфа-Банк"


# =====================================================================
# 3. ТЕСТЫ НА НЕЧЕТКОЕ СОВПАДЕНИЕ (fuzzy_match)
# =====================================================================

def test_fuzzy_match_handles_homoglyphs(alias_map) -> None:
    """Замена русской 'С' на английскую 'C', русской 'О' на английскую 'O' (мимикрия под бренд)."""
    # Буква 'С' в "Сбер" написана латиницей: "Cber"
    assert fuzzy_match("Cбербанк", alias_map, threshold=80) == "Сбербанк"
    # Буква 'О' в "Rostelecom" написана кириллицей
    assert fuzzy_match("Rоstelecom", alias_map, threshold=80) == "Ростелеком"


def test_fuzzy_match_distinguishes_subsidiaries(alias_map) -> None:
    """Критично важный тест: нечеткий поиск НЕ должен путать материнскую компанию и дочернюю."""
    # "Газпромбанк" и "Газпром" очень похожи по расстоянию Левенштейна,
    # но это разные юридические и физические лица. Порог должен быть достаточно строгим.
    assert fuzzy_match("Газпром", alias_map, threshold=90) == "Газпром"
    assert fuzzy_match("Газпромбанк", alias_map, threshold=95) == "Газпромбанк"
    
    # "Яндекс" не должен превращаться в "Яндекс Такси" при высоком пороге
    assert fuzzy_match("Яндекс Маркет", alias_map, threshold=90) == "Яндекс.Маркет"
    assert fuzzy_match("Яндекс", alias_map, threshold=90) == "Яндекс"


def test_fuzzy_match_with_heavy_typos(alias_map) -> None:
    """Опечатки, пропуски букв и фонетические ошибки (как слышится, так и пишется)."""
    assert fuzzy_match("Вайлдбериз", alias_map) == "Wildberries"
    assert fuzzy_match("Вайлдберриз", alias_map) == "Wildberries"
    assert fuzzy_match("Райфайзен", alias_map) == "Райффайзенбанк"
    assert fuzzy_match("Магнит Косметикс", alias_map) == "Магнит Косметик"


# =====================================================================
# 4. КОМПЛЕКСНЫЕ ТЕСТЫ (resolve_company)
# =====================================================================

def test_resolve_company_real_world_messy_inputs(alias_map) -> None:
    """Проверка боевых кейсов, скопированных из реальных платежек и договоров."""
    # Кейс 1: Полное наименование со всеми реквизитами внутри одной строки (грязные данные)
    dirty_string_1 = 'АКЦИОНЕРНОЕ ОБЩЕСТВО "НАУЧНО-ПРОИЗВОДСТВЕННАЯ КОРПОРАЦИЯ "УРАЛВАГОНЗАВОД" ИМЕНИ Д.Ф. КОЧЕШКОВА"'
    assert resolve_company(dirty_string_1, alias_map) == "Уралвагонзавод"

    # Кейс 2: Название содержит в себе ОПФ как часть бренда (сложно для парсинга)
    # Например, компания называется ООО "Три ООО"
    dirty_string_2 = 'ООО "Три ООО"'
    assert resolve_company(dirty_string_2, alias_map) == "Три ООО"

    # Кейс 3: Слишком много мусорных слов, но ключевое слово присутствует
    dirty_string_3 = "Оплачено через филиал ПАО Сбербанк России г. Москва по счету"
    assert resolve_company(dirty_string_3, alias_map) == "Сбербанк"


def test_resolve_company_avoids_false_positives(alias_map) -> None:
    """Тест на ложноположительные срабатывания (False Positives)."""
    # Названия слишком короткие или состоят только из шума, они не должны мапиться на известные бренды
    assert resolve_company("АО ООО", alias_map) is None
    assert resolve_company("Компания", alias_map) is None
    assert resolve_company("Инвестиции", alias_map) is None
    assert resolve_company("ПАО ГАЗ", alias_map) == "ГАЗ"  # Не должно превратиться в "Газпром"


def test_resolve_tracks_fuzzy_suggestions_and_unknowns() -> None:
    matcher = __import__("company_matcher").CompanyMatcher()

    assert matcher.resolve("Газпроммм") == "Газпром"
    assert matcher.resolve("Газпроммм") == "Газпром"
    assert matcher.get_suggested_aliases() == {"Газпром": ["Газпроммм"]}

    assert matcher.resolve("Неизвестная Компания ХХХ") is None
    assert matcher.resolve("Неизвестная Компания ХХХ") is None
    assert matcher.get_unknown_companies() == {"неизвестная компания ххх"}