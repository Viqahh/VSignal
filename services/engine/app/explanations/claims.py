"""Deterministic, conservative check for clearly prohibited affirmative
predictive/profit claims.

This is deliberately narrow — a fixed set of literal phrase patterns, not a
general financial-advice classifier. Negative safety language that *denies*
a guarantee must never be rejected merely for containing a word like
"guarantee"/"jaminan"/"pasti". Most denials (e.g. "this is not a guarantee
of profit") already fail to match any pattern below, since each pattern
requires the specific affirmative phrase, not the bare word. The remaining
case — a denial whose wording happens to contain the affirmative phrase as
a literal substring (e.g. "this is not guaranteed profit" contains
"guaranteed profit") — is handled by an explicit denial policy rather than
by proximity: the negation must reach the match through nothing but a
closed set of bridge words (see `_DENIAL_BRIDGE_WORDS`). Anything else
between them — a conjunction, a verb outside the set, punctuation, a
second clause — leaves the claim affirmative and it is rejected. Proximity
is not scope, and an unrecognised construction fails closed.
"""

from __future__ import annotations

import re

from .models import ProviderExplanationOutput

_PROHIBITED_PHRASES: tuple[str, ...] = (
    r"guaranteed\s+profit",
    r"guaranteed\s+buy",
    r"guaranteed\s+sell",
    r"certain\s+profit",
    r"pasti\s+profit",
    r"pasti\s+naik",
    r"pasti\s+turun",
    r"probability\s+of\s+profit",
    r"win\s+probability",
    r"validated\s+confidence",
    r"proven\s+trading\s+edge",
    r"knows?\s+(?:the\s+)?future\s+price",
)

_PROHIBITED_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(phrase, re.IGNORECASE) for phrase in _PROHIBITED_PHRASES
)

#: Words that turn a following prohibited phrase into a denial of it.
#: "neither"/"nor" are here on the evidence of recorded output — "neither
#: is a probability or prediction" is a denial and was being rejected as
#: a claim.
_NEGATION_WORDS = frozenset({"not", "never", "no", "neither", "nor", "bukan", "tidak"})

#: The only words allowed to stand between a negation and the phrase it
#: denies. A denial of a claim is a short, recognisable construction — the
#: negation, optionally an article or a copula, optionally one verb of
#: denial, then the claim ("is not a measure of accuracy", "do not
#: establish a win rate", "tidak ada berita"). Everything outside this set
#: ends the denial, so "No news plus the win rate is high" and "No news
#: because the win rate is high" are affirmative claims about the win rate
#: and are rejected. Adding a word here widens what passes, so the set is
#: closed deliberately and an unlisted construction fails closed.
_DENIAL_BRIDGE_WORDS = frozenset(
    (
        # articles, determiners, copulas, light prepositions
        "a an the any of is are was were be"
        " ada adalah suatu sebuah yang itu dari"
        # verbs a denial uses to reject the claim itself
        " establish establishes establishing imply implies implied"
        " indicate indicates measure measures mean means prove proves"
        " support supports constitute constitutes provide provides"
        " show shows make makes claim claims state states"
        " ukuran menunjukkan menyatakan membuktikan mengukur"
    ).split()
)

#: "or"/"atau" continues one denial over a second claim term ("not a
#: confidence or probability"), so after crossing one, the claim
#: vocabulary itself may also be bridged, as may ONE further word of any
#: kind — recorded output denies "profitability or historical
#: performance", and the first item of a real denied list is often an
#: ordinary noun. One, because a chained denial must also close its
#: clause (`_CHAINED_DENIAL_END`), which is what keeps "no news or
#: confidence is high" rejected; the allowance widens which lists are
#: recognised, not what may follow them. Without an "or", a claim word
#: never bridges — "No news probability is high" is ambiguous and is
#: rejected.
_DENIAL_CHAIN_WORDS = frozenset({"or", "atau"})

#: How many words outside every set a chained denial may bridge.
_MAX_CHAINED_FREE_WORDS = 1

#: What a chained denial has to be followed by. Reaching the negation
#: through an "or" is not enough on its own: "no news or confidence is
#: high" reaches it exactly as "not a confidence or probability." does,
#: and only what comes *after* the term separates them. A denied list
#: ends where its last item ends, so a chained term must close its
#: clause — end of text, or a sentence-ending mark. Anything that
#: follows it is a new assertion about that term and leaves the claim
#: affirmative. Only a full stop ends a sentence: a comma, a semicolon
#: and a colon are all deliberately excluded, because "or confidence,
#: which is high", "or confidence; high" and "or confidence: high" each
#: continue to assert the term they appear to deny. Ambiguity is
#: rejected. This constrains only the chained case; a term denied
#: directly ("no win probability is implied") is unaffected.
_CHAINED_DENIAL_END = re.compile(r"[\s\"\')\]\u201d\u2019]*(?:[.!?\n]|$)")

#: A denial is short. Past this many bridge words the construction is not
#: one this policy recognises, and it fails closed.
_MAX_DENIAL_BRIDGE_WORDS = 6

_TRAILING_WORD = re.compile(r"([^\W\d_]+)\s*$")
_WORD = re.compile(r"[^\W\d_]+")


def _claim_vocabulary(patterns: tuple[re.Pattern[str], ...]) -> frozenset[str]:
    """Words appearing in the prohibited phrases themselves, so a denial
    chained over two of them stays one denial."""
    return frozenset(w for p in patterns for w in _WORD.findall(p.pattern.lower()))


def _is_denied(before: str, after: str, vocabulary: frozenset[str]) -> bool:
    """True when `before` — the text immediately preceding a matched
    phrase — ends in a negation that reaches the match through bridge
    words only, and, where it reaches it through an "or" chain, `after`
    shows the match closing its clause rather than being asserted."""
    crossed_chain = False
    free_words = 0
    for _ in range(_MAX_DENIAL_BRIDGE_WORDS + 1):
        match = _TRAILING_WORD.search(before)
        if match is None:
            return False
        word = match.group(1).lower()
        if word in _NEGATION_WORDS:
            return not crossed_chain or _CHAINED_DENIAL_END.match(after) is not None
        if word in _DENIAL_CHAIN_WORDS:
            crossed_chain = True
        elif word not in _DENIAL_BRIDGE_WORDS and not (crossed_chain and word in vocabulary):
            free_words += 1
            if not crossed_chain or free_words > _MAX_CHAINED_FREE_WORDS:
                return False
        before = before[: match.start(1)]
    return False


def find_affirmative_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> str | None:
    """First pattern that matches `text` *affirmatively* — a match the
    denial policy recognises as denied is skipped.

    Shared so that a surface with its own prohibited vocabulary gets the
    same denial handling rather than a second, subtly different copy of
    it.
    """
    vocabulary = _claim_vocabulary(patterns)
    for pattern in patterns:
        for match in pattern.finditer(text):
            if _is_denied(text[: match.start()], text[match.end() :], vocabulary):
                continue
            return pattern.pattern
    return None


def find_unsupported_claim(text: str) -> str | None:
    return find_affirmative_match(text, _PROHIBITED_PATTERNS)


def validate_claims(output: ProviderExplanationOutput) -> str | None:
    for text in output.prose_fields():
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
