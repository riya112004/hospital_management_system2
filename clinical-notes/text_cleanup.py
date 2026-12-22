"""Clean up recognized text without changing what was said."""

from __future__ import annotations

# A phrase said this many times in a row is treated as a decoding loop.
MIN_LOOP_REPEATS = 3
MAX_PHRASE_WORDS = 4


def collapse_repeats(text: str) -> str:
    """Collapse runaway repeats ("तो तो तो तो ...") of the same 1-4 word phrase
    into a single occurrence. A phrase repeated twice is left alone, because
    people do say things twice."""
    words = text.split()
    for size in range(1, MAX_PHRASE_WORDS + 1):
        kept: list[str] = []
        i = 0
        while i < len(words):
            phrase = words[i : i + size]
            end = i + size
            repeats = 1
            while words[end : end + size] == phrase:
                repeats += 1
                end += size
            if repeats >= MIN_LOOP_REPEATS:
                kept.extend(phrase)
                i = end
            else:
                kept.append(words[i])
                i += 1
        words = kept
    return " ".join(words)
