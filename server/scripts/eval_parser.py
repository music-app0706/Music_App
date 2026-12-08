import json
import math
from pathlib import Path

from app.ai.parser import parse_request
from app.ai.schemas import ParsedRequest

ANSWER_KEY_PATH = (
    Path(__file__).parent.parent / "tests" / "data" / "parser_prompts.json"
)


def normalize(items: list[str]) -> set[str]:
    return {item.strip().lower() for item in items}


def check_exact(field: str, expected: list[str], got: list[str]) -> str | None:
    clean_expected = normalize(expected)
    clean_got = normalize(got)

    if clean_expected == clean_got:
        return None

    return f"{field}: expected {expected}, got {got}"


def check_overlap(field: str, expected: list[str], got: list[str]) -> str | None:
    if not expected and not got:
        return None

    clean_expected = normalize(expected)
    clean_got = normalize(got)

    if clean_expected & clean_got:
        return None

    return f"{field}: expected one of {expected}, got {got}"


def check_presence(
    field: str, expected: str | list[str] | None, got: str | list[str] | None
) -> str | None:
    if bool(expected) == bool(got):
        return None

    return (
        f"{field}: expected {'something' if expected else 'nothing'}, "
        f"got {got if got else 'nothing'}"
    )


def check_year(field: str, expected: int | None, got: int | None) -> str | None:
    if expected is None and got is None:
        return None
    if expected is None or got is None:
        return f"{field}: expected {expected}, got {got}"
    if abs(expected - got) <= 1:
        return None
    return f"{field}: expected {expected} (±1), got {got}"


def check_value(field: str, expected: str | None, got: str | None) -> str | None:
    if expected == got:
        return None
    return f"{field}: expected {expected}, got {got}"


CHECKS = [
    ("tags", check_exact),
    ("exclude_tags", check_exact),
    ("mood", check_presence),
    ("mood_tags", check_overlap),
    ("year_min", check_year),
    ("year_max", check_year),
    ("popularity", check_value),
    ("seed_artists", check_exact),
    ("unsupported", check_presence),
]


def score_entry(entry: dict, parsed: ParsedRequest | None) -> list[str]:
    if parsed is None:
        return ["parse failed (parse_request returned None)"]
    fails = []
    for field, check in CHECKS:
        failure = check(field, entry["expected"][field], getattr(parsed, field))
        if failure is not None:
            fails.append(failure)
    return fails


def main() -> None:
    entries = json.loads(ANSWER_KEY_PATH.read_text())
    results = {}
    for entry in entries:
        category = entry["category"]

        if category not in results:
            results[category] = {"passed": 0, "total": 0}
        results[category]["total"] += 1
        parsed = parse_request(entry["prompt"])
        failures = score_entry(entry, parsed)
        passed = not failures
        print(
            f"{entry['id']}. [{category}] '{entry['prompt']}': {'PASS' if passed else 'FAIL'}"
        )
        if passed:
            results[category]["passed"] += 1
        else:
            for fail in failures:
                print(f"    {fail}")
    print()
    total_count = 0
    passed_count = 0
    for category, counts in results.items():
        total_count += counts["total"]
        passed_count += counts["passed"]
        print(f"{category} {counts['passed']}/{counts['total']}")
    percentage = passed_count / total_count * 100
    print(f"TOTAL {passed_count}/{total_count} ({percentage:.1f}%)")
    required = math.ceil(80 * total_count / 100)
    print(
        f"GATE: {'PASS' if passed_count >= required else 'FAIL'} (need {required}/{total_count})"
    )


if __name__ == "__main__":
    main()
