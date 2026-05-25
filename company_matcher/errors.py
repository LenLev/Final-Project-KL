"""Пользовательские исключения для матчера компаний."""


class CompanyMatcherError(Exception):
    """Базовый класс ошибок матчера."""


class InvalidCompanyNameError(CompanyMatcherError, ValueError):
    """Выбрасывается, когда входное название компании пустое или некорректное."""


class InvalidAliasMapError(CompanyMatcherError, ValueError):
    """Выбрасывается, когда данные алиасов имеют неверный формат."""
