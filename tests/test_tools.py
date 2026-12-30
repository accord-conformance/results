import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tools")]

from build_site import Site, pct  # noqa: E402
from collect import collect, summary  # noqa: E402
from common import Release, area_of, corpus_lag, load_submissions, version_of  # noqa: E402
from synthetic import submission  # noqa: E402
from validate import check, expected_name  # noqa: E402


def release(tag, day):
    return Release(version_of(tag), tag, tag[-1] * 40, datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=day))


# 8.5.2 is a maintenance release on the older branch, on the same day as 8.6.1.
RELEASES = sorted([release("php-8.5.1", 0), release("php-8.6.0", 10), release("php-8.5.2", 40), release("php-8.6.1", 40)])
NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
AT = "2026-03-01T00:00:00Z"


class Collect(unittest.TestCase):
    def test_adds_only_runs_with_new_refs(self):
        def run(at, harness="a" * 40, tag="php-8.6.1"):
            data = submission("example-a", at, next(r for r in RELEASES if r.tag == tag), .5)
            data["harness"]["commit"] = harness
            path = Path(tmp) / "run/accord-example-a/results.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
            return collect(Path(tmp) / "run", root)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "submissions"
            added = run("2026-03-01T00:00:00Z", tag="php-8.6.0")
            self.assertIsNone(added[0][1])
            self.assertTrue(summary(added).endswith("| – |"))
            self.assertEqual(run("2026-03-02T00:00:00Z", tag="php-8.6.0"), [])
            self.assertEqual(len(run("2026-03-03T00:00:00Z")), 1)
            self.assertEqual(run("2026-03-02T00:00:00Z", harness="b" * 40), [], "older than the latest")
            added = run("2026-03-04T00:00:00Z", harness="b" * 40)
            self.assertEqual(added[0][1].started_at, "2026-03-03T00:00:00Z")
            names = [p.relative_to(root).as_posix() for p in sorted(root.rglob("*.json"))]
            self.assertEqual(names, [f"example-a/2026030{d}T000000Z.json" for d in (1, 3, 4)])


    def test_scores_use_the_new_zend_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            for engine in ("example-a", "zend"):
                data = submission(engine, AT, RELEASES[-1], .5)
                data["results"] = [dict(data["results"][0], verdict="normative", status="skip")]
                path = Path(tmp) / f"run/accord-{engine}/results.json"
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(data))
            added = collect(Path(tmp) / "run", Path(tmp) / "submissions")
            self.assertEqual([new.score for new, _ in added], [(0, 0), (0, 0)])


class Validate(unittest.TestCase):
    def run_check(self, change=lambda d: None, tag="php-8.6.1", name=None):
        data = submission("example-a", AT, next(r for r in RELEASES if r.tag == tag), .5)
        change(data)
        name = name or "example-a/20260301T000000Z.json"
        return check(Path("/s") / name, data, RELEASES, Path("/s"), NOW)

    def assertRejected(self, text, **kw):
        errors, _ = self.run_check(**kw)
        self.assertTrue(any(text in e for e in errors), errors)

    def test_valid(self):
        self.assertEqual(self.run_check(), ([], []))

    def test_older_release_warns(self):
        errors, warnings = self.run_check(tag="php-8.5.2")
        self.assertEqual(errors, [])
        self.assertIn("php-8.6.1 was the newest", warnings[0])

    def test_rejections(self):
        def php(**kw):
            return lambda d: d["corpus"]["php-src"].update(kw)
        fail = lambda d: next(r for r in d["results"] if r["status"] == "fail")  # noqa: E731
        self.assertRejected("must be named", name="example-b/20260301T000000Z.json")
        self.assertRejected("is commit", change=php(commit="a" * 40))
        self.assertRejected("not a php-src release", change=php(tag="php-8.6.9"))
        self.assertRejected("not released yet", change=php(resolved_at="2026-01-20T00:00:00Z"))
        self.assertRejected("after started_at", change=php(resolved_at="2026-03-02T00:00:00Z"))
        self.assertRejected("invalid time", change=php(resolved_at="2026-02-30T00:00:00Z"))
        self.assertRejected("sorted", change=lambda d: d["results"].reverse())
        self.assertRejected("sorted", change=lambda d: d["results"].insert(0, d["results"][0]))
        self.assertRejected("8 KiB", change=lambda d: fail(d).update(diff="é" * 5000))
        self.assertRejected("'diff' is a required", change=lambda d: fail(d).pop("diff"))
        self.assertRejected("future", change=lambda d: d.update(started_at="2027-01-01T00:00:00Z"))
        self.assertRejected("does not match", change=lambda d: d["engine"].update(name="../x"))


class Numbers(unittest.TestCase):
    def test_lag(self):
        self.assertEqual(corpus_lag(RELEASES, "php-8.6.1", NOW), (0, 0))
        self.assertEqual(corpus_lag(RELEASES, "php-8.5.1", NOW), (3, 40))
        self.assertEqual(corpus_lag(RELEASES, "php-8.5.1", RELEASES[0].date + timedelta(days=11)), (1, 10))

    def test_area(self):
        for test, area in {"php-src:Zend/tests/add_001.phpt": "Zend/tests",
                           "php-src:Zend/tests/closures/x/a.phpt": "Zend/tests/closures",
                           "php-src:ext/standard/tests/array/a.phpt": "ext/standard",
                           "community:filter/a.phpt": "community/filter"}.items():
            self.assertEqual(area_of(test), area)

    def test_pct_never_rounds_up_to_100(self):
        self.assertEqual(pct(9999, 10000), "99.9%")


class Pages(unittest.TestCase):
    def site(self, *subs):
        with tempfile.TemporaryDirectory() as tmp:
            for d in subs:
                p = Path(tmp) / expected_name(d)
                p.parent.mkdir(exist_ok=True)
                p.write_text(json.dumps(d))
            return Site(load_submissions(tmp), RELEASES, NOW, "https://example.test/r", 1234)

    def test_empty(self):
        for page in (self.site().index(), self.site().history()):
            self.assertIn("No results have been submitted yet", page)

    def test_guide(self):
        old = submission("example-a", AT, RELEASES[0], 1)
        new = submission("example-b", AT, RELEASES[-1], 1)
        page = self.site(old, new).index()
        self.assertIn("1 of 2 engines have run its tests", page)
        self.assertIn("older release: example-a.", " ".join(page.split()))
        for page, text in ((self.site(new).index(), "Every engine’s latest run"), (self.site().index(), "no runs to compare")):
            self.assertIn(text, page)
            self.assertIn("1,234 test files", page)
            for anchor in ("read", "fresh", "join"):
                self.assertIn(f'href="#{anchor}"', page)
                self.assertIn(f'id="{anchor}"', page)
            self.assertIn("template=propose-engine.yml", page)

    def test_tests_that_zend_does_not_run_are_not_scored(self):
        def run(engine, at, *statuses, tag=RELEASES[-1]):
            d = submission(engine, at, tag, 1)
            verdicts = ["normative"] * 5 + ["zend-artifact"]
            d["results"] = [dict(r, verdict=v, status=s) for r, v, s in zip(d["results"], verdicts, statuses)]
            return d
        later = "2026-03-02T00:00:00Z"
        site = self.site(
            run("zend", AT, "skip", "skip", "skip", "skip", "skip", "skip"),
            run("zend", later, "pass", "skip", "missing-capability", "xfail", "unsupported", "skip"),
            run("example-a", AT, "skip", "pass", "fail", "pass", "pass", "pass"),
            run("example-b", AT, "skip", "pass", "fail", "pass", "pass", "pass", tag=RELEASES[0]))
        scores = {(s.engine, s.started_at): (s.score, s.left_out) for s in site.subs}
        self.assertEqual(scores, {
            ("zend", AT): ((0, 2), 3), ("zend", later): ((1, 2), 3),
            ("example-a", AT): ((1, 2), 3),
            ("example-b", AT): ((3, 5), 0)})  # No Zend run on that release.
        self.assertIn("Not run by Zend, not scored", site.index())

    def test_score_and_escaping(self):
        d = submission("example-a", AT, RELEASES[-1], 1)
        verdicts = ["normative", "disputed", "unclassified", "zend-artifact"]
        statuses = ["pass", "fail", "skip", "pass"]
        d["results"] = [dict(r, verdict=v, status=s) for r, v, s in zip(d["results"], verdicts, statuses)]
        d["engine"]["version"] = "<script>alert(1)</script>"
        site = self.site(d)
        self.assertEqual(site.current[0].score, (1, 3))
        for page in (site.index(), site.history()):
            self.assertIn("33.3%", page)
            self.assertNotIn("<script", page)
            self.assertIn("raw/main/submissions/example-a/20260301T000000Z.json", page)


if __name__ == "__main__":
    unittest.main()
