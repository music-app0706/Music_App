"""What the user already listens to, from their pasted songs or their
ListenBrainz username: up to 5 artists to build from, and every artist they know.
"""

import re
from collections import Counter
from typing import NamedTuple

import httpx

from app.sources.listenbrainz import METADATA_PER_CALL, artist_names, lookup_songs, user_top_artists

SEEDS_PER_SOURCE = 5
# "Artist - Title", with a hyphen, en dash or em dash between spaces
SEPARATOR = re.compile(r"\s+[-–—]\s+")


class Taste(NamedTuple):
    seeds: dict[str, str]  # name -> MBID, the strongest first
    known: set[str]  # MBIDs of every artist they already know


def split_song(line: str) -> tuple[str, str] | None:
    parts = SEPARATOR.split(line.strip(), maxsplit=1)
    return (parts[0], parts[1]) if len(parts) == 2 else None


def from_songs(lines: list[str]) -> Taste:
    """The seeds lead the most pasted songs, and on a tie the one pasted first
    wins. Featured artists don't count towards seeds, but they are known."""
    songs = [song for song in map(split_song, lines) if song]
    credits = []
    for start in range(0, len(songs), METADATA_PER_CALL):
        try:
            credits += lookup_songs(songs[start:start + METADATA_PER_CALL])
        except httpx.HTTPError:
            continue
    leads = Counter(artists[0] for artists in credits)
    top = [mbid for mbid, _ in leads.most_common(SEEDS_PER_SOURCE)]
    try:
        names = artist_names(top)
    except httpx.HTTPError:
        names = {}
    seeds = {names[mbid]: mbid for mbid in top if mbid in names}
    return Taste(seeds, {mbid for artists in credits for mbid in artists})


def from_user(username: str) -> Taste | None:
    """The seeds are their 5 most played artists, and their top 100 are known.
    None means ListenBrainz has no such user. Stats that aren't ready yet, or
    a failed call, give an empty Taste."""
    try:
        artists = user_top_artists(username)
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 404:
            return None
        artists = []
    except httpx.HTTPError:
        artists = []
    found = [(artist["artist_name"], artist["artist_mbid"]) for artist in artists if artist.get("artist_mbid")]
    return Taste(dict(found[:SEEDS_PER_SOURCE]), {mbid for _, mbid in found})
