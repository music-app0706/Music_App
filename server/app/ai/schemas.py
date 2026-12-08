import re
from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.engine.genres import GENRES, matches

CURRENT_YEAR = date.today().year
MAX_UNSUPPORTED = 5
# A word that isn't a genre itself is only kept when at least this many
# genres use it: "indie" (4) is a family, "love" (only "zouk love") isn't.
MIN_GENRES_FOR_A_WORD = 3


def _squash(name: str) -> str:
    """Spelling without case, spaces or hyphens: "Lo Fi" and "lo-fi" -> "lofi"."""
    return re.sub(r"[\s-]+", "", name.casefold())


# Sorted, so when two genres squash the same ("hyper techno", "hypertechno")
# the same one wins on every run.
_BY_SPELLING: dict[str, str] = {}
for _genre in sorted(GENRES):
    _BY_SPELLING.setdefault(_squash(_genre), _genre)


def known_genre(name: str) -> str | None:
    """MusicBrainz's name for a genre, or None if the engine can't use it.

    - Spelling differences are fixed: "lofi" -> "lo-fi", "hip-hop" -> "hip hop".
    - A trailing "music" is dropped when the rest is a genre:
      "electronic music" -> "electronic". ("christmas music" is a genre itself.)
    - A word several real genres are built from is kept, because the engine
      matches whole words: "indie" matches "indie rock", "indie pop" and
      "indie folk". A word only one or two genres use ("love") is None.
    - Anything else ("sad girl") is None. Filtering by it would leave nothing.
    """
    name = " ".join(name.casefold().split())
    if not name or name == "music":
        return None
    exact = _BY_SPELLING.get(_squash(name))
    if exact:
        return exact
    if name.endswith(" music"):
        return known_genre(name.removesuffix(" music"))
    if sum(matches(genre, name) for genre in GENRES) >= MIN_GENRES_FOR_A_WORD:
        return name
    return None


def _split_known(names: list[str]) -> tuple[list[str], list[str]]:
    """(MusicBrainz names of the usable genres, the names that weren't usable)."""
    known, unknown = [], []
    for name in names:
        if not name.strip():
            continue
        genre = known_genre(name)
        if genre is None:
            unknown.append(name.strip())
        elif genre not in known:
            known.append(genre)
    return known, unknown


class ParsedRequest(BaseModel):
    tags: list[str] = Field(default_factory=list, max_length=5)

    exclude_tags: list[str] = Field(default_factory=list, max_length=5)

    mood: str | None = Field(default=None, max_length=50)

    mood_tags: list[str] = Field(default_factory=list, max_length=3)

    # TODO: validate year min is not greater than year max
    year_min: int | None = Field(default=None, ge=1900, le=CURRENT_YEAR)

    year_max: int | None = Field(default=None, ge=1900, le=CURRENT_YEAR)

    # "niche" for "underground", "nothing too famous"; "popular" for "hits".
    # The endpoint moves the niche slider toward that end.
    popularity: Literal["niche", "popular"] | None = None

    seed_artists: list[str] = Field(default_factory=list, max_length=5)

    unsupported: list[str] = Field(default_factory=list, max_length=MAX_UNSUPPORTED)

    @model_validator(mode="after")
    def only_usable_genres(self) -> Self:
        """Keep only genres the engine can filter by (see known_genre).

        A genre the user asked for or ruled out that can't be used goes in
        unsupported, so the page can say it was left out. mood_tags are
        Gemini's own picks, so unusable ones are dropped quietly.
        """
        self.tags, unknown_tags = _split_known(self.tags)
        self.exclude_tags, unknown_excluded = _split_known(self.exclude_tags)
        mood_tags, _ = _split_known(self.mood_tags)
        self.mood_tags = [genre for genre in mood_tags if genre not in self.tags]

        for name in unknown_tags + unknown_excluded:
            note = f'"{name}" as a genre'
            if note not in self.unsupported and len(self.unsupported) < MAX_UNSUPPORTED:
                self.unsupported.append(note)
        return self
