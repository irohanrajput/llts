from dataclasses import dataclass, field


@dataclass(frozen=True)
class Term:
    """One lexicon row: a number next to `term_norm` is an `entity_type`."""

    term_norm: str
    entity_type: str
    polarity: str  # positive | guard


@dataclass(frozen=True)
class EntityMatch:
    type: str
    canonical_key: str  # the identity: "4521", "line:2"
    display_name: str
    span_start: int
    span_end: int


@dataclass(frozen=True)
class UnresolvedRef:
    """Something id-shaped that we refused to guess at."""

    text: str
    cluster_key: str  # groups identical mysteries so one tap resolves all of them
    reason: str  # bare_number | unknown_cue | type_conflict
    span_start: int
    span_end: int


@dataclass(frozen=True)
class ParseResult:
    matches: list[EntityMatch] = field(default_factory=list)
    unresolved: list[UnresolvedRef] = field(default_factory=list)
