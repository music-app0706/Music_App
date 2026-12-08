from app.sources.http import get, post
from app.config import settings
from urllib.parse import quote

BASE = "https://api.listenbrainz.org/1"
LABS_BASE = "https://labs.api.listenbrainz.org"
SIMILAR_ALGORITHM = "session_based_days_7500_session_300_contribution_5_threshold_10_limit_100_filter_True_skip_30"
# /metadata/ calls take at most 50 artists or songs: 100 gives a 502, and the
# song lookup turns down more than 50
METADATA_PER_CALL = 50
RADIO_SONGS = 100

def _auth() -> dict:
    token = settings.listenbrainz_token
    return {"Authorization": f"Token {token}"} if token else {}

def user_top_artists(username: str) -> list[dict]:
    formatted_name = quote(username, safe="")
    data = get(f"{BASE}/stats/user/{formatted_name}/artists", {"range": "all_time", "count": 100}, headers=_auth())
    if not data:
        return []
    return data["payload"].get("artists", [])

def similar_artists(mbid: str) -> list[dict]:
    data = get(f"{LABS_BASE}/similar-artists/json", {"artist_mbids": mbid, "algorithm": SIMILAR_ALGORITHM}, headers=_auth())
    if not data:
        return []
    return data

def artist_popularity(mbids: list[str]) -> dict:
    if not mbids:
        return {}
    data = post(f"{BASE}/popularity/artist", {"artist_mbids": mbids}, headers=_auth())
    if not data:
        return {}
    artists = {artist["artist_mbid"]: artist["total_user_count"] for artist in data}
    return artists

def artist_top_recordings(mbid: str) -> list[dict]:
    formatted_id = quote(mbid, safe="")
    data = get(f"{BASE}/popularity/top-recordings-for-artist/{formatted_id}", headers=_auth())
    if not data:
        return []
    return data

def artist_tags(mbids: list[str]) -> dict[str, dict[str, int]]:
    if not mbids:
        return {}
    data = get(f"{BASE}/metadata/artist/", {"artist_mbids": ",".join(mbids), "inc": "tag"}, headers=_auth())
    if not data:
        return {}
    return {
        artist["artist_mbid"]: {
            tag["tag"]: tag["count"]
            for tag in (artist.get("tag") or {}).get("artist") or []
            if tag.get("genre_mbid")
        }
        for artist in data
    }

def artist_names(mbids: list[str]) -> dict[str, str]:
    if not mbids:
        return {}
    data = get(f"{BASE}/metadata/artist/", {"artist_mbids": ",".join(mbids)}, headers=_auth())
    if not data:
        return {}
    return {artist["artist_mbid"]: artist["name"] for artist in data if artist.get("name")}

def tag_radio(tags: list[str]) -> list[dict]:
    if not tags:
        return []
    params = {"tag": tags, "operator": "or", "pop_begin": 0, "pop_end": 100, "count": RADIO_SONGS}
    data = get(f"{BASE}/lb-radio/tags", params, headers=_auth())
    if not data:
        return []
    return data

def recording_artists(mbids: list[str]) -> dict[str, str]:
    if not mbids:
        return {}
    data = get(f"{BASE}/metadata/recording/", {"recording_mbids": ",".join(mbids), "inc": "artist"}, headers=_auth())
    if not data:
        return {}
    artists = {}
    for mbid, recording in data.items():
        credits = (recording.get("artist") or {}).get("artists") or []
        if credits:
            artists[mbid] = credits[0]["artist_mbid"]
    return artists

def lookup_songs(songs: list[tuple[str, str]]) -> list[list[str]]:
    # The credited artists of each (artist, title) ListenBrainz could match, in credit order
    if not songs:
        return []
    body = {"recordings": [{"artist_name": artist, "recording_name": title} for artist, title in songs]}
    data = post(f"{BASE}/metadata/lookup/", body, headers=_auth())
    if not data:
        return []
    return [match["artist_mbids"] for match in data if match.get("artist_mbids")]
