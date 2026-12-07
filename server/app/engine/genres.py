import re
from pathlib import Path

# MusicBrainz's genre list, from https://musicbrainz.org/ws/2/genre/all?fmt=txt
GENRES = frozenset(Path(__file__).with_name("genres.txt").read_text(encoding="utf-8").splitlines())


def _words(genre: str) -> frozenset[str]:
    return frozenset(re.split(r"[\s-]+", genre.casefold().strip())) - {""}


def matches(tag: str, genre: str) -> bool:
    """True when every word of the genre is in the tag: "rock" matches
    "post-rock" and "indie rock", but "metal" doesn't match "metalcore"."""
    return _words(genre) <= _words(tag)


def matches_any(tags: set[str], genres: list[str]) -> bool:
    return any(matches(tag, genre) for tag in tags for genre in genres)


def main_genres(votes: dict[str, int]) -> set[str]:
    """An artist's genres with at least a third of the votes of their top
    one, so a single stray vote doesn't count."""
    if not votes:
        return set()
    top = max(votes.values())
    return {genre for genre, count in votes.items() if count * 3 >= top}


def song_genres(recording: dict, artist_genres: set[str]) -> set[str]:
    """The song's main genres (the same rule as artists), or its artist's
    genres when it has no genre tags."""
    votes = {
        tag["tag"]: tag.get("count", 1)
        for tag in recording.get("tags") or []
        if tag.get("genre_mbid")
    }
    return main_genres(votes) or artist_genres


def allowed(genres: set[str], wanted: list[str], excluded: list[str]) -> bool:
    """False if any genre is excluded. With wanted genres, one has to match."""
    if matches_any(genres, excluded):
        return False
    return not wanted or matches_any(genres, wanted)
