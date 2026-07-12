"""The parser.

It does not look for numbers. It looks for (cue, number) pairs — because the same
digits mean four different things depending on the word next to them:

    "paid ₹2,550"        → amount     (guard)
    "order 2,550 recd"   → order:2550 (entity)
    "2,550 pcs"          → quantity   (guard)
    "down for 2 hours"   → duration   (guard)

Rules, in order:
  1. GUARD WINS      any adjacent guard term and the number is claimed. Not an entity.
  2. ONE TYPE        exactly one entity type adjacent → that entity.
  3. CONFLICT        two different entity types adjacent → we do NOT guess. Unresolved.
  4. NOTHING         id-shaped number with no cue → unresolved, so the gap is visible.

Fuzzy matching applies to the CUE only (a closed set of ~50 words, where a typo is
recoverable). NEVER to the identifier (an open set, where one character means a
different real order).
"""

import re

from app.domains.entities.parser.types import EntityMatch, ParseResult, Term, UnresolvedRef

# numbers may carry thousands separators; words may carry a trailing dot ("rs.")
TOKEN_RE = re.compile(r"(?P<num>\d[\d,]*\d|\d)|(?P<word>[A-Za-z]+\.?)|(?P<sym>/-|₹|#)")

# cues usually precede the number ("order 4521"), and the few that follow it are
# almost all guards ("20 pcs"). An asymmetric window is what keeps "paid 5000 for
# order 4521" from making 5000 an order.
LEFT_WINDOW = 2
RIGHT_WINDOW = 1

MIN_ID_DIGITS = 3  # below this a bare number is noise, not an identifier
MIN_FUZZY_LEN = 4  # "so"/"po" must match exactly; only longer cues get fuzzed


class _Token:
    __slots__ = ("text", "norm", "is_num", "start", "end")

    def __init__(self, text: str, is_num: bool, start: int, end: int):
        self.text = text
        self.norm = text.lower()
        self.is_num = is_num
        self.start = start
        self.end = end


def _tokenize(text: str) -> list[_Token]:
    tokens = []
    for m in TOKEN_RE.finditer(text):
        tokens.append(_Token(m.group(), m.lastgroup == "num", m.start(), m.end()))
    return tokens


def _edit_distance_le_1(a: str, b: str) -> bool:
    """True if a and b are within one insert/delete/substitute."""
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if a == b:
        return True

    if la == lb:  # one substitution allowed
        return sum(x != y for x, y in zip(a, b)) == 1

    # one insertion: walk the shorter against the longer, allowing a single skip
    short, long = (a, b) if la < lb else (b, a)
    i = j = 0
    skipped = False
    while i < len(short) and j < len(long):
        if short[i] == long[j]:
            i += 1
            j += 1
        elif skipped:
            return False
        else:
            skipped = True
            j += 1
    return True


def _find_term(token: _Token, lexicon: dict[str, Term]) -> Term | None:
    if token.is_num:
        return None

    exact = lexicon.get(token.norm)
    if exact is not None:
        return exact

    # a typo in the cue is safe to fix; a typo in the id never is
    if len(token.norm) >= MIN_FUZZY_LEN:
        for term in lexicon.values():
            if len(term.term_norm) >= MIN_FUZZY_LEN and _edit_distance_le_1(
                token.norm, term.term_norm
            ):
                return term
    return None


def _neighbours(tokens: list[_Token], i: int) -> list[tuple[_Token, int, bool]]:
    """Tokens near tokens[i] as (token, distance, is_prefix). Left side first."""
    out = []
    for d in range(1, LEFT_WINDOW + 1):
        if i - d >= 0:
            out.append((tokens[i - d], d, True))
    for d in range(1, RIGHT_WINDOW + 1):
        if i + d < len(tokens):
            out.append((tokens[i + d], d, False))
    return out


def _canonical_key(entity_type: str, cue_norm: str, number: str) -> str:
    number = number.replace(",", "")
    if entity_type == "machine":
        # a machine is identified by which one: "line 2" and "press 2" are different
        return f"{cue_norm}:{number}"
    return number


def _display_name(entity_type: str, cue_norm: str, number: str) -> str:
    number = number.replace(",", "")
    if entity_type == "order":
        return f"Order #{number}"
    if entity_type == "invoice":
        return f"Invoice {number}"
    return f"{cue_norm.title()} {number}"  # "Line 2"


def parse(text: str, lexicon: list[Term]) -> ParseResult:
    """Find entity references in `text`. Runs on ingest AND on the lookup query —
    the same function on both sides is what makes them agree."""
    terms = {t.term_norm: t for t in lexicon}
    tokens = _tokenize(text)

    matches: list[EntityMatch] = []
    unresolved: list[UnresolvedRef] = []

    for i, token in enumerate(tokens):
        if not token.is_num:
            continue

        found: list[tuple[int, bool, Term, _Token]] = []  # (distance, is_prefix, term, token)
        nearest_unknown_word: _Token | None = None

        for neighbour, distance, is_prefix in _neighbours(tokens, i):
            term = _find_term(neighbour, terms)
            if term is None:
                # only a word BEFORE the number can be a mistaken cue — "4521 ka kya hua"
                # must not cluster on "ka"
                if (
                    is_prefix
                    and not neighbour.is_num
                    and len(neighbour.norm) >= 3
                    and nearest_unknown_word is None
                ):
                    nearest_unknown_word = neighbour
                continue
            found.append((distance, is_prefix, term, neighbour))

        if found:
            # the NEAREST term owns the number. "20 pcs, line 2" — pcs belongs to 20,
            # so it must not reach past `line` and swallow the 2.
            nearest = min(d for d, _, _, _ in found)
            at_nearest = [f for f in found if f[0] == nearest]

            # a guard at the nearest distance settles it: not an entity, full stop
            if any(term.polarity == "guard" for _, _, term, _ in at_nearest):
                continue

            # a cue binds to the number on its right: in "order 4521 invoice 8892",
            # `order` owns 4521 and `invoice` owns 8892
            prefixed = [f for f in at_nearest if f[1]]
            chosen = prefixed or at_nearest
            types = {term.entity_type for _, _, term, _ in chosen}

            if len(types) == 1:
                _, _, term, cue = chosen[0]
                matches.append(
                    EntityMatch(
                        type=term.entity_type,
                        canonical_key=_canonical_key(term.entity_type, cue.norm, token.text),
                        display_name=_display_name(term.entity_type, cue.norm, token.text),
                        span_start=min(cue.start, token.start),
                        span_end=max(cue.end, token.end),
                    )
                )
                continue
        else:
            types = set()

        digits = token.text.replace(",", "")
        if len(digits) < MIN_ID_DIGITS:
            continue  # too short to be an identifier; not worth asking a human about

        if len(types) > 1:
            # rule 3: "order 4521 invoice" is genuinely ambiguous. Never guess —
            # a false merge is invisible and permanent, a false split is fixable.
            unresolved.append(
                UnresolvedRef(
                    text=text[token.start : token.end],
                    cluster_key=digits,
                    reason="type_conflict",
                    span_start=token.start,
                    span_end=token.end,
                )
            )
        elif nearest_unknown_word is not None:
            # a word we don't know, sitting where a cue would be. One tap teaches it,
            # and the backfill re-links every message that used it.
            start = min(nearest_unknown_word.start, token.start)
            end = max(nearest_unknown_word.end, token.end)
            unresolved.append(
                UnresolvedRef(
                    text=text[start:end],
                    cluster_key=nearest_unknown_word.norm,
                    reason="unknown_cue",
                    span_start=start,
                    span_end=end,
                )
            )
        else:
            unresolved.append(
                UnresolvedRef(
                    text=text[token.start : token.end],
                    cluster_key=digits,
                    reason="bare_number",
                    span_start=token.start,
                    span_end=token.end,
                )
            )

    return ParseResult(matches=matches, unresolved=unresolved)
