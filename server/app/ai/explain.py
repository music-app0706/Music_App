"""The short "why this song" sentence under each track (#55).

It's built only from the facts the engine recorded for the pick
(Track.evidence) and the user's own mood words, so it can't say anything
that isn't true. A template, not Gemini: it's instant, free, and can't
make things up.

    Similar to Burial, and fits “late night”
    Tagged shoegaze and dream pop

The numbers behind a pick (match rank, listeners, matched genres) are
shown by the page in its own line under this one (#103), so they aren't
repeated here.
"""

from app.engine.schemas import Track


def join_words(words: list[str]) -> str:
    """["a"] -> "a", ["a", "b"] -> "a and b", ["a", "b", "c"] -> "a, b and c"."""
    if len(words) <= 1:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def explain(track: Track, mood: str | None = None) -> str:
    """The sentence shown under a track. Falls back to the engine's own
    reason for tracks without evidence (playlists saved before #96)."""
    evidence = track.evidence
    if evidence is None:
        return track.reason

    if evidence.similar_to:
        sentence = f"Similar to {evidence.similar_to}"
    elif evidence.genres:
        # Found by genre, not by an artist (#93).
        sentence = f"Tagged {join_words(evidence.genres)}"
    else:
        sentence = track.reason

    if evidence.mood_match and mood:
        sentence += f", and fits “{mood}”"
    return sentence
