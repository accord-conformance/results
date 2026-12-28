"""Check submissions. Usage: validate.py [file ...]   (default: all of them)"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator

from common import ROOT, SUBMISSIONS, fetch_releases, newest_release, parse_time

SCHEMA = json.loads((ROOT / "schema/result.schema.json").read_text())
MAX_DIFF = 8 * 1024


def expected_name(data):
    stamp = data["started_at"].replace("-", "").replace(":", "")
    return f"{data['engine']['name']}/{stamp}.json"


def check(path, data, releases, root=SUBMISSIONS, now=None):
    """Returns (errors, warnings)."""
    errors = [f"{e.json_path}: {e.message[:200]}" for e in Draft202012Validator(SCHEMA).iter_errors(data)]
    if errors:
        return errors[:20], []
    try:
        started = parse_time(data["started_at"])
        resolved = parse_time(data["corpus"]["php-src"]["resolved_at"])
    except ValueError as e:
        return [f"invalid time: {e}"], []
    warnings = []

    name = Path(path).relative_to(root).as_posix()
    if name != expected_name(data):
        errors.append(f"file must be named submissions/{expected_name(data)}")
    if started > (now or datetime.now(timezone.utc)):
        errors.append("started_at is in the future")
    if resolved > started:
        errors.append("corpus.php-src.resolved_at is after started_at")

    tests = [r["test"] for r in data["results"]]
    if any(a >= b for a, b in zip(tests, tests[1:])):
        errors.append("results must be sorted by test ID, without duplicates")
    for r in data["results"]:
        if len(r.get("diff", "").encode()) > MAX_DIFF:
            errors.append(f"{r['test']}: diff is over 8 KiB")

    src = data["corpus"]["php-src"]
    release = next((r for r in releases if r.tag == src["tag"]), None)
    if release is None:
        errors.append(f"{src['tag']} is not a php-src release")
    else:
        if release.commit != src["commit"]:
            errors.append(f"{src['tag']} is commit {release.commit}, not {src['commit']}")
        if release.date > resolved:
            errors.append(f"{src['tag']} was not released yet at resolved_at")
        newest = newest_release(releases, resolved)
        if newest and newest.version > release.version:
            # Not an error: SPEC §7 lets a run fall back to the newest release the runner supports.
            warnings.append(f"ran on {src['tag']} when {newest.tag} was the newest release")
    return errors, warnings


def main(args):
    paths = [Path(a).resolve() for a in args] or sorted(
        p for p in SUBMISSIONS.rglob("*") if p.is_file() and p.name != ".gitkeep")
    if not paths:
        print("No submissions yet.")
        return 0
    releases = fetch_releases()
    failed = False
    for path in paths:
        shown = path.relative_to(ROOT)
        try:
            errors, warnings = check(path, json.loads(path.read_text()), releases)
        except ValueError as e:
            errors, warnings = [f"not valid JSON: {e}"], []
        for level, messages in (("error", errors), ("warning", warnings)):
            for m in messages:
                print(f"::{level} file={shown}::{m}".replace("\n", " "))
        failed |= bool(errors)
        print(f"{'FAIL' if errors else 'ok'}  {shown}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
