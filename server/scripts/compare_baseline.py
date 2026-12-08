import argparse
import json
import math
from pathlib import Path
from statistics import median

from app.ai.schemas import ParsedRequest
from app.engine import playlist as engine
from app.engine.schemas import Track

PROFILES_FILE = Path(__file__).resolve().parent / "profiles.json"
NICHE_CUTOFF = 100_000
NEEDED, OUT_OF = 12, 15


def popular_order(candidates: dict[str, dict], listeners: dict[str, int]) -> list[str]:
    return sorted(candidates, key=lambda mbid: listeners.get(mbid, -1), reverse=True)


def summarize(tracks: list[Track], listeners: dict[str, int], candidates: dict[str, dict]) -> dict:
    counts = [listeners[t.artist_mbid] for t in tracks if t.artist_mbid in listeners]
    ranks = [candidates[t.artist_mbid]["rank"] for t in tracks if t.artist_mbid in candidates]
    return {
        "tracks": len(tracks),
        "median_listeners": median(counts) if counts else None,
        "under_cutoff": sum(c < NICHE_CUTOFF for c in counts) / len(counts) if counts else 0.0,
        "match_rank": median(ranks) if ranks else None,
    }


def lower(result: dict, field: str, or_equal: bool = False) -> bool:
    ours, theirs = result["engine"][field], result["baseline"][field]
    if ours is None or theirs is None:
        return False
    return ours <= theirs if or_equal else ours < theirs


def verdict(results: list[dict]) -> dict:
    needed = math.ceil(len(results) * NEEDED / OUT_OF)
    full = sum(r["engine"]["tracks"] >= engine.TARGET_TRACKS for r in results)
    more_niche = sum(lower(r, "median_listeners") for r in results)
    as_close = sum(lower(r, "match_rank", or_equal=True) for r in results)
    return {
        "full": full,
        "more_niche": more_niche,
        "as_close": as_close,
        "needed": needed,
        "passes": min(full, more_niche, as_close) >= needed,
    }


def compare_profile(names: list[str], niche: float) -> dict:
    seeds, _ = engine.resolve_seeds(names)
    candidates = engine.find_candidates(seeds)
    listeners = engine.get_popularity(list(candidates))
    ours = engine.build_playlist(ParsedRequest(seed_artists=names), niche=niche).tracks
    baseline = engine.pick_tracks(popular_order(candidates, listeners), candidates)
    return {
        "resolved": len(seeds),
        "engine": summarize(ours, listeners, candidates),
        "baseline": summarize(baseline, listeners, candidates),
    }


def number(n: float | None) -> str:
    return "-" if n is None else f"{round(n):,}"


def percent(share: float) -> str:
    return f"{share:.0%}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare the engine with a most-popular-first baseline.")
    parser.add_argument("--niche", type=float, default=0.5)
    parser.add_argument("--limit", type=int, help="only run the first N profiles")
    args = parser.parse_args()

    profiles = json.loads(PROFILES_FILE.read_text())[: args.limit]
    print(f"niche={args.niche}, each column is us/baseline\n")
    print(f"{'profile':<14} {'seeds':>5}  {'tracks':<9} {'median listeners':<21} {f'under {NICHE_CUTOFF // 1000}k':<11} {'match rank'}")

    results = []
    for profile in profiles:
        result = compare_profile(profile["artists"], args.niche)
        results.append(result)
        us, base = result["engine"], result["baseline"]
        print(
            f"{profile['name']:<14} {result['resolved']:>3}/{len(profile['artists'])}  "
            f"{us['tracks']:>2}/{base['tracks']:<6} "
            f"{number(us['median_listeners']):>9}/{number(base['median_listeners']):<11} "
            f"{percent(us['under_cutoff']):>4}/{percent(base['under_cutoff']):<6} "
            f"{number(us['match_rank']):>3}/{number(base['match_rank'])}"
        )

    summary = verdict(results)
    checks = [
        (f"Profiles with {engine.TARGET_TRACKS} tracks", summary["full"]),
        ("More niche than baseline", summary["more_niche"]),
        ("Matches as close as baseline", summary["as_close"]),
    ]
    print()
    for label, count in checks:
        print(f"{label + ':':<30}{count}/{len(results)} (need {summary['needed']})")
    print("PASS" if summary["passes"] else "FAIL")


if __name__ == "__main__":
    main()
