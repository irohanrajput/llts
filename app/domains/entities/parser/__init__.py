"""Deterministic entity parser. Pure: str in, spans out. No DB, no framework."""

from app.domains.entities.parser.parser import parse
from app.domains.entities.parser.types import EntityMatch, ParseResult, Term, UnresolvedRef

__all__ = ["EntityMatch", "ParseResult", "Term", "UnresolvedRef", "parse"]
