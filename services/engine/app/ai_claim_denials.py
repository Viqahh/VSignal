"""The denial policy shared by every AI claim-validation surface.

Deciding whether a negation actually denies a matched phrase is a
property of negation, not of any one surface's prohibited vocabulary.
Each surface keeps its own phrase list and its own contract; they share
only this mechanism, through `find_affirmative_match`, which takes the
caller's patterns as an argument.

It lives outside both `app.explanations` and `app.chart_review` because
those packages are deliberately independent of each other — an
architecture contract enforced by
`tests/test_ai_provider_boundaries.py`. A duplicate copy per package is
what this replaces: two copies drifted, and only one of them was ever
fixed.

The policy itself, unchanged: a negation denies a match only when it
reaches it through a closed set of bridge words. Anything else between
them - a conjunction, a verb outside the set, punctuation, a second
clause - leaves the claim affirmative and it is rejected. Proximity is
not scope, and an unrecognised construction fails closed.
"""

from __future__ import annotations

import re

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

#: Bridge verbs recorded in live output that the shared set above omits,
#: so a real denial could not reach its own claim: "does not include
#: news", "does not represent a probability", "does not reflect
#: historical performance". Each only lets an existing negation reach
#: further; none creates one.
#:
#: Scoped to the **bare-noun** callers only (`bare_noun_patterns=True`,
#: today `app.cross_asset.explanation` alone) and deliberately NOT added
#: to `_DENIAL_BRIDGE_WORDS`. The shared affirmative-phrase surfaces
#: (`app.explanations.claims`, `app.chart_review.claims`) keep the
#: narrower set they were accepted with, because widening a bridge there
#: widens what passes for a *multiword guarantee*: "this does not include
#: guaranteed profit" must stay rejected, since this policy reads shapes
#: and cannot tell that reading from one asserting the guarantee.
_BARE_NOUN_EXTRA_BRIDGE_WORDS = frozenset(
    (
        "include includes including represent represents"
        " reflect reflects consider considers considered"
        " evaluate evaluates assess assesses express expresses expressed"
        " track tracks tracked contain contains estimate estimates"
        " report reports"
    ).split()
)

#: The bridge set for a bare-noun surface: the shared one plus the verbs
#: above. Nothing is removed, so every denial the shared set recognises is
#: still recognised here.
_BARE_NOUN_BRIDGE_WORDS = _DENIAL_BRIDGE_WORDS | _BARE_NOUN_EXTRA_BRIDGE_WORDS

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

#: Where the clause holding a matched term ends. A subject-position denial
#: is a property of that clause only, so the search never reads past a
#: comma, semicolon, colon, dash or sentence terminator — "No news; the
#: win rate is high" must stay affirmative about the win rate.
_CLAUSE_END = re.compile(r"[,;:.!?\n\u2013\u2014-]")


#: What a negated predicate may deny for the denial to be recognised: the
#: **factual absence** of the term - that it is not provided, not
#: tracked, not calculated, not available. This is the only
#: subject-position shape that denies a bare topic noun instead of
#: asserting something about it. A negated *value or quality*
#: ("confidence is not low", "win rate is not poor") is an unsupported
#: assessment of the very thing this surface has no basis for, so it is
#: not here and is rejected. Adding a word here widens what passes, so
#: the set is closed deliberately and an unlisted predicate fails closed.
_ABSENCE_WORDS = frozenset(
    (
        "available applicable provided supplied tracked calculated computed"
        " evaluated estimated measured produced reported considered included"
        " expressed assessed disclosed derived claimed implied established"
        " known determined quantified published recorded predicted forecast"
        " forecasted verified validated given observed collected generated"
        " offered shown indicated stated modelled modeled exist exists"
        # Indonesian equivalents, matching the Indonesian claim vocabulary.
        " tersedia disediakan dihitung dilacak diukur diklaim diketahui"
    ).split()
)

#: The only words that may stand between a negation and its absence
#: predicate - articles, copulas and light adverbs ("is not yet tracked",
#: "is not currently available"). Anything else ends the search and fails
#: closed, so "is not something we publish" is not recognised.
_ABSENCE_SKIP_WORDS = frozenset(
    (
        "a an the any be been being is are was were it this that our"
        " yet currently directly explicitly actually ever independently"
        " akan sedang ini itu secara"
    ).split()
)

#: A contrast re-asserts what the clause before it denied - "win rate is
#: not tracked but is high" denies nothing. A subject-position denial is
#: therefore refused when its sentence also carries one of these, because
#: this policy reads shapes, not meaning, and cannot judge what the
#: contrasting clause asserts.
_CONTRAST_WORDS = frozenset(
    {"but", "although", "though", "however", "whereas", "while", "tetapi", "namun"}
)

#: Where the sentence holding a matched term ends. The contrast check
#: reads the whole sentence, not just the clause, because a contrast is
#: expressed in a *following* clause.
_SENTENCE_END = re.compile(r"[.!?\n]")


def _denies_absence(words: list[str]) -> bool:
    """True when the words following a negation deny that the term is
    available at all, rather than asserting a value or quality for it."""
    for word in words[:_MAX_DENIAL_BRIDGE_WORDS]:
        if word in _ABSENCE_WORDS:
            return True
        if word in _ABSENCE_SKIP_WORDS:
            continue
        return False
    return False


def _asserts_contrast(after: str) -> bool:
    sentence = _SENTENCE_END.split(after, 1)[0]
    return any(word in _CONTRAST_WORDS for word in _WORD.findall(sentence.lower()))


def _is_subject_denied(
    after: str, vocabulary: frozenset[str], bridge_words: frozenset[str]
) -> bool:
    """True when the clause continuing after a matched term denies that
    the term exists at all: "win rate is not tracked", "confidence is not
    available", "accuracy and historical performance are not evaluated".

    Needed only where the prohibited patterns are **bare topic nouns**
    rather than affirmative phrases (`app.cross_asset.explanation`). A
    bare noun is routinely denied by what follows it, and a lookback-only
    policy cannot see that, so genuine disclaimers the prompt itself asks
    for failed closed.

    Three conditions, all required. The negation must be reached inside
    the same clause, through bridge words, claim vocabulary and at most
    `_MAX_CHAINED_FREE_WORDS` other words - the same allowances the
    backward direction already makes - so an affirmative predicate ("the
    win rate is high") is rejected. What the negation denies must be the
    term's **factual absence** (`_ABSENCE_WORDS`), never a value or
    quality: "confidence is not low" asserts a confidence assessment as
    surely as "confidence is high" does, and both are rejected. And the
    sentence must carry no contrast (`_CONTRAST_WORDS`), which would
    re-assert what the denial appeared to withdraw.
    """
    clause = _CLAUSE_END.split(after, 1)[0]
    words = _WORD.findall(clause.lower())
    free_words = 0
    for index, word in enumerate(words[:_MAX_DENIAL_BRIDGE_WORDS]):
        if word in _NEGATION_WORDS:
            return _denies_absence(words[index + 1 :]) and not _asserts_contrast(after)
        if word in bridge_words or word in _DENIAL_CHAIN_WORDS:
            continue
        if word in vocabulary:
            continue
        free_words += 1
        if free_words > _MAX_CHAINED_FREE_WORDS:
            return False
    return False


def _claim_vocabulary(patterns: tuple[re.Pattern[str], ...]) -> frozenset[str]:
    """Words appearing in the prohibited phrases themselves, so a denial
    chained over two of them stays one denial."""
    return frozenset(w for p in patterns for w in _WORD.findall(p.pattern.lower()))


def _is_denied(
    before: str, after: str, vocabulary: frozenset[str], bridge_words: frozenset[str]
) -> bool:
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
        elif word not in bridge_words and not (crossed_chain and word in vocabulary):
            free_words += 1
            if not crossed_chain or free_words > _MAX_CHAINED_FREE_WORDS:
                return False
        before = before[: match.start(1)]
    return False


def find_affirmative_match(
    text: str,
    patterns: tuple[re.Pattern[str], ...],
    *,
    bare_noun_patterns: bool = False,
) -> str | None:
    """First pattern that matches `text` *affirmatively* — a match the
    denial policy recognises as denied is skipped.

    Shared so that a surface with its own prohibited vocabulary gets the
    same denial handling rather than a second, subtly different copy of
    it.

    `bare_noun_patterns` declares that `patterns` are **bare topic
    nouns** rather than affirmative phrases (today
    `app.cross_asset.explanation` alone). A bare noun is as often denied
    by what follows it as by what precedes it, and it cannot be asserted
    by a denial verb standing in front of it, so that surface alone gets
    two widenings:

    * the backward policy bridges `_BARE_NOUN_EXTRA_BRIDGE_WORDS` as
      well ("does not include news");
    * a denial expressed *after* the match is recognised
      (`_is_subject_denied`: "win rate is not tracked").

    Both are off by default, so an affirmative-phrase surface keeps
    exactly the behaviour it was accepted with: "guaranteed profit" is
    neither denied by its own predicate nor reachable through the extra
    verbs.
    """
    bridge_words = _BARE_NOUN_BRIDGE_WORDS if bare_noun_patterns else _DENIAL_BRIDGE_WORDS
    vocabulary = _claim_vocabulary(patterns)
    for pattern in patterns:
        for match in pattern.finditer(text):
            before, after = text[: match.start()], text[match.end() :]
            if _is_denied(before, after, vocabulary, bridge_words):
                continue
            if bare_noun_patterns and _is_subject_denied(after, vocabulary, bridge_words):
                continue
            return pattern.pattern
    return None
