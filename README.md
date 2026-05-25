# Company Name Matcher

Инструмент на Python для нормализации и сопоставления названий компаний с каноническими тегами, готовый к использованию в продакшене.

## Архитектура

Код разбит на небольшие модули, чтобы каждая зона ответственности могла развиваться независимо:

- `company_matcher.normalization` отвечает за очистку текста, транслитерацию и исправление хомоглифов.
- `company_matcher.matcher` содержит класс `CompanyMatcher`, загрузку алиасов, точное сопоставление, fuzzy-поиск и кешированный resolve.
- `company_matcher.resolver` предоставляет высокоуровневый API для прикладного кода.
- `company_matcher.models` хранит неизменяемые структуры данных.
- `company_matcher.errors` содержит явные исключения для некорректного ввода и битых данных алиасов.

Такая схема специально сделана простой для расширения в сторону эмбеддингов или векторного поиска. В будущей версии `CompanyMatcher.resolve()` сможет маршрутизировать запрос между точными алиасами, fuzzy-правилами и семантическим/векторным поиском без изменения мест вызова.

## Пайплайн обработки

1. Нормализация
2. Транслитерация
3. Точное сопоставление по алиасам
4. Нечеткое сопоставление с помощью `rapidfuzz` и порога `>= 85`

## Пример

```python
from company_matcher import CompanyMatcher

matcher = CompanyMatcher()

print(matcher.resolve("ПАО Газпром"))
print(matcher.resolve("Gazprom"))
print(matcher.resolve("PJSC Gazprom"))
print(matcher.resolve("GAZPROM"))
print(matcher.resolve("газпром"))
```

The constructor loads a bundled default datasource automatically, so the base UX is just `CompanyMatcher()`.

Если нужны названия, которых нет в встроенном sample-датасете, передайте свой `dict` или JSON-файл в `CompanyMatcher(datasource=...)`.

Матчер также хранит легкую обратную связь в памяти: `get_suggested_aliases()` возвращает сырые строки, найденные через fuzzy-поиск, сгруппированные по каноническому бренду, а `get_unknown_companies()` возвращает нормализованные ненайденные названия для будущего расширения datasource.

Ожидаемый вывод:

```text
Газпром
Газпром
Газпром
Газпром
Газпром
```

## Запуск тестов

```bash
pip install -r requirements.txt
pytest
```
