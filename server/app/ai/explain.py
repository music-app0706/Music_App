"""The short "why this song" line under each track (#55).

It's built only from the facts the engine recorded for the pick
(Track.evidence) and the user's own mood words, so it can't say anything
that isn't true. A template, not Gemini: it's instant, free, and can't
make things up.

    Similar to Burial (its 3rd closest match) · matches ambient · fits "late night" · 6,270 listeners
    Tagged shoegaze · 45 listeners
"""

from app.engine.schemas import Track

SEPARATOR = " · "


def ordinal(n: int) -> str:
    """1 -> "1st", 2 -> "2nd", 11 -> "11th", 23 -> "23rd"."""
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def join_words(words: list[str]) -> str:
    """["a"] -> "a", ["a", "b"] -> "a and b", ["a", "b", "c"] -> "a, b and c"."""
    if len(words) <= 1:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def explain(track: Track, mood: str | None = None) -> str:
    """The line shown under a track. Falls back to the engine's own reason
    for tracks without evidence (playlists saved before #96)."""
    evidence = track.evidence
    if evidence is None:
        return track.reason

    parts = []
    if evidence.similar_to:
        if evidence.match_rank == 1:
            parts.append(f"Similar to {evidence.similar_to} (its closest match)")
        elif evidence.match_rank:
            rank = ordinal(evidence.match_rank)
            parts.append(f"Similar to {evidence.similar_to} (its {rank} closest match)")
        else:
            parts.append(f"Similar to {evidence.similar_to}")
        if evidence.genres:
            parts.append(f"matches {join_words(evidence.genres)}")
    elif evidence.genres:
        # Found by genre, not by an artist (#93).
        parts.append(f"Tagged {join_words(evidence.genres)}")

    if evidence.mood_match and mood:
        parts.append(f"fits “{mood}”")

    if evidence.listeners is not None:
        noun = "listener" if evidence.listeners == 1 else "listeners"
        parts.append(f"{evidence.listeners:,} {noun}")

    if not parts:
        return track.reason
    text = SEPARATOR.join(parts)
    return text[0].upper() + text[1:]
