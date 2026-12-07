from app.engine import genres as g


def test_list_has_musicbrainz_genres():
    assert len(g.GENRES) > 2000
    assert {"post-rock", "hip hop", "r&b", "k-pop", "song of sana’a"} <= g.GENRES


def test_genre_matches_itself():
    assert g.matches("ambient", "ambient")


def test_broad_genre_matches_its_subgenres():
    assert g.matches("post-rock", "rock")
    assert g.matches("indie rock", "rock")
    assert g.matches("east coast hip hop", "hip hop")


def test_subgenre_does_not_match_a_broader_tag():
    assert not g.matches("rock", "post-rock")


def test_only_whole_words_match():
    assert not g.matches("metalcore", "metal")


def test_capitals_do_not_matter():
    assert g.matches("Post-Rock", "post-rock")


def test_main_genres_ignore_stray_votes():
    votes = {"future garage": 15, "dubstep": 14, "ambient": 7, "electronic": 6, "2-step": 4, "pop": 1}
    assert g.main_genres(votes) == {"future garage", "dubstep", "ambient", "electronic"}


def test_equal_votes_all_count():
    assert g.main_genres({"folk": 1, "indie folk": 1}) == {"folk", "indie folk"}


def test_no_votes_means_no_genres():
    assert g.main_genres({}) == set()


def test_song_uses_its_own_genre_tags():
    song = {"tags": [{"tag": "dubstep", "genre_mbid": "x"}, {"tag": "britannique"}]}
    assert g.song_genres(song, {"ambient"}) == {"dubstep"}


def test_song_ignores_stray_votes_too():
    song = {
        "tags": [
            {"tag": "dubstep", "count": 4, "genre_mbid": "a"},
            {"tag": "ambient techno", "count": 1, "genre_mbid": "b"},
        ]
    }
    assert g.song_genres(song, {"ambient"}) == {"dubstep"}


def test_untagged_song_uses_its_artists_genres():
    assert g.song_genres({"tags": None}, {"ambient"}) == {"ambient"}
    assert g.song_genres({}, {"ambient"}) == {"ambient"}


def test_everything_allowed_without_filters():
    assert g.allowed({"country"}, wanted=[], excluded=[])


def test_wanted_genre_has_to_match():
    assert g.allowed({"post-rock"}, wanted=["rock"], excluded=[])
    assert not g.allowed({"country"}, wanted=["rock"], excluded=[])


def test_excluded_genre_wins():
    assert not g.allowed({"country rock"}, wanted=["rock"], excluded=["country"])


def test_no_genres_only_passes_when_nothing_is_wanted():
    assert g.allowed(set(), wanted=[], excluded=["country"])
    assert not g.allowed(set(), wanted=["rock"], excluded=[])
