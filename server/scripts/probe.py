import json
from collections import Counter
from pathlib import Path

import httpx

from app.engine.resolve import resolve_artist
from app.sources import http as http_client
from app.sources.listenbrainz import similar_artists, artist_popularity, artist_top_recordings

PROFILES_FILE = Path(__file__).resolve().parent / "profiles.json"
SIMILAR_PER_SEED = 50
TRACKS_PER_ARTIST = 2
TARGET_TRACKS = 25
NICHE_CUTOFFS = [10_000, 50_000, 100_000]
PROFILE_LIMIT = None

http_client.MIN_INTERVAL = 1.5
http_client.MAX_RETRIES = 5


def resolve_seeds(names):
    matched = {}
    unmatched = []
    errors = []
    for name in names:
        try:
            mbid = resolve_artist(name)
        except httpx.HTTPError as e:
            print(f"  error resolving {name}: {e}")
            errors.append(name)
            continue
        if mbid:
            matched[name] = mbid
        else:
            unmatched.append(name)
    return matched, unmatched, errors


def find_candidates(seed_mbids):
    candidates = set()
    for mbid in seed_mbids:
        try:
            similar = similar_artists(mbid)
        except httpx.HTTPError as e:
            print(f"  error getting similar artists for {mbid}: {e}")
            continue
        for artist in similar[:SIMILAR_PER_SEED]:
            candidates.add(artist["artist_mbid"])
    return candidates - seed_mbids


def get_popularity(candidates):
    popularity = {}
    try:
        popularity = artist_popularity(list(candidates))
    except httpx.HTTPError as e:
        print(f"  error getting popularity: {e}")
    return popularity


def pick_tracks(candidates, popularity):
    tracks = []
    ordered = sorted(candidates, key=lambda mbid: popularity.get(mbid, float("inf")))
    for mbid in ordered:
        try:
            recordings = artist_top_recordings(mbid)
        except httpx.HTTPError as e:
            print(f"  error getting tracks for {mbid}: {e}")
            continue
        verified = [r for r in recordings if r.get("recording_mbid")]
        tracks.extend(verified[:TRACKS_PER_ARTIST])
        if len(tracks) >= TARGET_TRACKS:
            break
    return tracks[:TARGET_TRACKS]


def count_niche(tracks, popularity):
    counts = {cutoff: 0 for cutoff in NICHE_CUTOFFS}
    for track in tracks:
        users = None
        for mbid in track.get("artist_mbids", []):
            if mbid in popularity:
                users = popularity[mbid]
                break
        if users is None:
            continue
        for cutoff in NICHE_CUTOFFS:
            if users < cutoff:
                counts[cutoff] += 1
    return counts


def count_tags(tracks):
    with_tags = 0
    genres = Counter()
    for track in tracks:
        tags = track.get("tags") or []
        if tags:
            with_tags += 1
        for tag in tags:
            if tag.get("genre_mbid"):
                genres[tag["tag"]] += 1
    return with_tags, genres


def run_profile(profile):
    names = profile["artists"]
    matched, unmatched, errors = resolve_seeds(names)
    seed_mbids = set(matched.values())
    candidates = find_candidates(seed_mbids)
    popularity = get_popularity(candidates)
    tracks = pick_tracks(candidates, popularity)
    niche = count_niche(tracks, popularity)
    with_tags, genres = count_tags(tracks)

    attempted = len(names) - len(errors)
    top_cutoff = NICHE_CUTOFFS[-1]
    print(
        f"{profile['name']:<14} resolved {len(matched)}/{attempted}   "
        f"candidates {len(candidates):<4} tracks {len(tracks):<3} "
        f"niche<{top_cutoff // 1000}k {niche[top_cutoff]}/{len(tracks)}   "
        f"tagged {with_tags}/{len(tracks)}"
    )
    if unmatched:
        print(f"  unmatched: {unmatched}")
    if errors:
        print(f"  errors (not counted): {errors}")

    return {
        "resolved": len(matched),
        "attempted": attempted,
        "tracks": len(tracks),
        "niche": niche,
        "with_tags": with_tags,
        "genres": genres,
    }


def pct(part, whole):
    return 100 * part / whole if whole else 0


def status(value, proceed, narrow):
    if value >= proceed:
        return "PASS"
    if value >= narrow:
        return "NARROW"
    return "FAIL"


def main():
    profiles = json.loads(PROFILES_FILE.read_text())[:PROFILE_LIMIT]

    resolved = attempted = full_profiles = total_tracks = tagged = 0
    niche_totals = {cutoff: 0 for cutoff in NICHE_CUTOFFS}
    all_genres = Counter()

    for profile in profiles:
        result = run_profile(profile)
        resolved += result["resolved"]
        attempted += result["attempted"]
        total_tracks += result["tracks"]
        tagged += result["with_tags"]
        all_genres += result["genres"]
        if result["tracks"] >= TARGET_TRACKS:
            full_profiles += 1
        for cutoff in NICHE_CUTOFFS:
            niche_totals[cutoff] += result["niche"][cutoff]

    resolved_pct = pct(resolved, attempted)
    print()
    print(f"Seeds resolved:     {resolved}/{attempted} = {resolved_pct:.0f}%   "
          f"{status(resolved_pct, 90, 75)} (90%+)")
    print(f"Profiles with 25+:  {full_profiles}/{len(profiles)}   "
          f"{status(full_profiles, 12, 8)} (12+ of 15)")
    for cutoff in NICHE_CUTOFFS:
        niche_pct = pct(niche_totals[cutoff], total_tracks)
        print(f"Niche <{cutoff // 1000}k:        {niche_totals[cutoff]}/{total_tracks} = "
              f"{niche_pct:.0f}%   {status(niche_pct, 30, 15)} (30%+)")
    print(f"Tracks with tags:   {tagged}/{total_tracks} = {pct(tagged, total_tracks):.0f}%")
    print()
    print("Top 40 genres:")
    for name, count in all_genres.most_common(40):
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()