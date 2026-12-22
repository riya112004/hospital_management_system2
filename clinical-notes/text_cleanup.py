"""Clean up recognized text without changing what was said."""

from __future__ import annotations

# A phrase said this many times in a row is treated as a decoding loop.
MIN_LOOP_REPEATS = 3
# Long enough to catch a whole repeated sentence, not only short phrases.
MAX_PHRASE_WORDS = 30
# Punctuation ignored when comparing words, so "है?" matches "है".
_PUNCTUATION = "?!.,।॥;:\"'“”‘’-–—…"
_SENTENCE_ENDS = ("?", "!", ".", "।", "॥")
# Left behind when the token limit cuts a character in half.
_BROKEN_CHAR = "\ufffd"


def _key(word: str) -> str:
    return word.strip(_PUNCTUATION)


def _same(a: list[str], b: list[str]) -> bool:
    return len(a) == len(b) and all(_key(x) == _key(y) for x, y in zip(a, b))


def _partial_copy_length(words: list[str], start: int, phrase: list[str]) -> int:
    """Length of a cut-off copy of `phrase` at `start`: the token limit stops
    a loop in the middle of its last repeat. Only a copy of at least half
    the phrase (and two words) counts, so a new sentence that merely starts
    with the same word is kept."""
    length = 0
    while (
        length < len(phrase)
        and start + length < len(words)
        and _key(words[start + length]) == _key(phrase[length])
    ):
        length += 1
    if length >= 2 and length * 2 >= len(phrase):
        return length
    return 0


def _repeats(words: list[str], start: int, size: int) -> int:
    """How many times the phrase at `start` repeats back to back."""
    phrase = words[start : start + size]
    end = start + size
    count = 1
    while _same(words[end : end + size], phrase):
        count += 1
        end += size
    return count


def _better_start_later(words: list[str], start: int, size: int) -> bool:
    """A loop can be read from several starting words: "है? आपको ... पीना"
    repeats exactly like "आपको ... पीना है।". Keep the reading whose last
    word ends a sentence, so the kept copy is a whole sentence."""
    if words[start + size - 1].endswith(_SENTENCE_ENDS):
        return False
    for shift in range(1, size):
        if _repeats(words, start + shift, size) < MIN_LOOP_REPEATS:
            return False
        if words[start + shift + size - 1].endswith(_SENTENCE_ENDS):
            return True
    return False


def collapse_repeats(text: str) -> str:
    """Collapse runaway repeats of the same phrase or sentence into a single
    occurrence ("तो तो तो ...", or a whole sentence said 9 times by the
    model). A phrase repeated twice is left alone, because people do say
    things twice."""
    words = [word for word in text.replace(_BROKEN_CHAR, " ").split() if word]
    for size in range(1, MAX_PHRASE_WORDS + 1):
        if len(words) < size * MIN_LOOP_REPEATS:
            break
        kept: list[str] = []
        i = 0
        while i < len(words):
            phrase = words[i : i + size]
            repeats = _repeats(words, i, size)
            if repeats >= MIN_LOOP_REPEATS and _better_start_later(words, i, size):
                repeats = 1
            if repeats >= MIN_LOOP_REPEATS:
                end = i + size * repeats
                kept.extend(phrase)
                i = end + _partial_copy_length(words, end, phrase)
            else:
                kept.append(words[i])
                i += 1
        words = kept
    return " ".join(words)
