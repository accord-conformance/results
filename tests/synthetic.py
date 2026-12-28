"""Synthetic submissions for tests and previews. Never commit its output to submissions/.

Usage: synthetic.py <dir>
"""
import json
import random
import sys
from pathlib import Path

AREAS = ["Zend/tests", "Zend/tests/closures", "Zend/tests/generators", "Zend/tests/traits", "ext/date/tests",
         "ext/json/tests", "ext/standard/tests/array", "ext/standard/tests/strings", "tests/lang"]


def submission(engine, started_at, release, rate, seed=0):
    rng = random.Random(f"{engine}{seed}")
    results = []
    for area in AREAS:
        for i in range(20):
            roll = rng.random()
            status = "pass" if roll < rate else rng.choice(["fail", "fail", "skip", "missing-capability", "crash"])
            r = {"test": f"php-src:{area}/t{i:03}.phpt", "status": status,
                 "verdict": rng.choices(["unclassified", "normative", "zend-artifact", "implementation-defined"],
                                        [6, 3, 1, 1])[0], "duration_ms": 10}
            if status == "fail":
                r.update(diff="-expected\n+actual\n", exit_code=0)
            results.append(r)
    results.sort(key=lambda r: r["test"])
    return {"harness": {"version": "0.0.0", "commit": "0" * 40},
            "engine": {"name": engine, "version": "synthetic", "digest": "sha256:" + "0" * 64},
            "corpus": {"php-src": {"tag": release.tag, "commit": release.commit, "resolved_at": started_at}},
            "started_at": started_at, "results": results}


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    from common import fetch_releases
    from validate import expected_name
    tags = {r.tag: r for r in fetch_releases()}
    runs = [("example-a", "2026-10-05", "php-8.5.10", .52), ("example-a", "2026-11-02", "php-8.5.10", .61),
            ("example-a", "2026-11-25", "php-8.6.0", .74), ("example-a", "2026-12-20", "php-8.6.1", .88),
            ("example-b", "2026-10-20", "php-8.5.10", .93), ("example-b", "2026-12-18", "php-8.5.12", .95),
            ("example-c", "2026-12-20", "php-8.6.1", 1)]
    for n, (engine, day, tag, rate) in enumerate(runs):
        data = submission(engine, f"{day}T03:00:00Z", tags[tag], rate, n)
        out = Path(sys.argv[1]) / expected_name(data)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=1) + "\n")
