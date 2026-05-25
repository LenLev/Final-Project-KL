"""Высокоуровневый API разрешения.

Публичная функция resolve специально сделана тонкой и передает работу
дефолтному singleton-матчеру под капотом.
"""

from __future__ import annotations

from .matcher import CompanyMatcher, DEFAULT_MATCHER, DEFAULT_THRESHOLD, resolve_company

__all__ = ["CompanyMatcher", "DEFAULT_MATCHER", "DEFAULT_THRESHOLD", "resolve_company"]
