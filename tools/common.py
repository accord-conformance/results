"""Shared by validate.py and build_site.py. Standard library only."""
import json
import re
import subprocess
import tempfile
from collections import Counter, namedtuple
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUBMISSIONS = ROOT / "submissions"
PHP_SRC = "https://github.com/php/php-src"
SCORED = ("normative", "disputed", "unclassified")
EXCLUDED = ("zend-artifact", "implementation-defined")
# Tests with these statuses on the reference engine are not scored for any engine. "unsupported" is not
# here: there it is Accord that cannot run the test.
REFERENCE = "zend"
NOT_RUN = ("skip", "missing-capability", "xfail")

Release = namedtuple("Release", "version tag commit date")


def parse_time(text):
    return datetime.fromisoformat(text)


def version_of(tag):
    return tuple(int(n) for n in tag.removeprefix("php-").split("."))


def fetch_releases():
    """Stable php-src 8.x+ releases, oldest version first, read from the git tags."""
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            return subprocess.run(["git", "-C", tmp, *args], check=True, text=True, stdout=subprocess.PIPE).stdout
        git("init", "-q")
        refs = [f"refs/tags/php-{major}.*:refs/tags/php-{major}.*" for major in (8, 9)]
        git("fetch", "-q", "--depth=1", "--filter=tree:0", PHP_SRC, *refs)
        out = git("for-each-ref", "refs/tags",
                  "--format=%(refname:short)|%(objectname)|%(*objectname)|%(creatordate:iso-strict)")
    releases = []
    for line in out.splitlines():
        tag, obj, peeled, date = line.split("|")
        if re.fullmatch(r"php-\d+\.\d+\.\d+", tag):
            releases.append(Release(version_of(tag), tag, peeled or obj, parse_time(date)))
    if not releases:
        raise SystemExit("no php-src releases found")
    return sorted(releases)


def count_tests(tag):
    """Number of .phpt files in a php-src release."""
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            return subprocess.run(["git", "-C", tmp, *args], check=True, text=True, stdout=subprocess.PIPE).stdout
        git("init", "-q")
        git("fetch", "-q", "--depth=1", "--filter=blob:none", PHP_SRC, f"refs/tags/{tag}")
        return sum(name.endswith(".phpt") for name in git("ls-tree", "-r", "--name-only", "FETCH_HEAD").splitlines())


def newest_release(releases, at):
    known = [r for r in releases if r.date <= at]
    return max(known) if known else None


def corpus_lag(releases, tag, at):
    """(releases, days) that `tag` was behind the newest php-src release at time `at`."""
    version = version_of(tag)
    known = [r for r in releases if r.date <= at]
    own = next((r for r in releases if r.version == version), None)
    newer = [r for r in known if r.version > version]
    if own is None or not newer:
        return 0, 0
    return len(newer), max(0, (max(newer).date - own.date).days)


def area_of(test):
    source, path = test.split(":", 1)
    parts = path.split("/")[:-1]
    if source == "community":
        return "/".join(["community", *parts[:1]])
    if parts[:2] == ["Zend", "tests"]:
        return "/".join(parts[:3])
    return "/".join(parts[:2]) or "(top level)"


class Submission:
    """The counts and refs of one result file. The per-test data is not kept."""

    def __init__(self, path, data, root=SUBMISSIONS, left_out=frozenset()):
        self.path = f"submissions/{Path(path).relative_to(root).as_posix()}"
        self.engine = data["engine"]["name"]
        self.version = data["engine"]["version"]
        self.digest = data["engine"]["digest"]
        self.harness = data["harness"]
        self.php_src = data["corpus"]["php-src"]
        self.community = data["corpus"].get("community")
        self.started_at = data["started_at"]
        self.time = parse_time(self.started_at)
        self.verdicts, self.statuses, self.areas, self.left_out = {}, Counter(), {}, 0
        for r in data["results"]:
            if r["verdict"] in SCORED and r["test"] in left_out:
                self.left_out += 1
                continue
            passed = r["status"] == "pass"
            add(self.verdicts, r["verdict"], passed)
            if r["verdict"] in SCORED:
                self.statuses[r["status"]] += 1
                add(self.areas, area_of(r["test"]), passed)

    @property
    def score(self):
        counts = [self.verdicts.get(v, (0, 0)) for v in SCORED]
        return sum(c[0] for c in counts), sum(c[1] for c in counts)


def add(table, key, passed):
    p, t = table.get(key, (0, 0))
    table[key] = (p + passed, t + 1)


def not_run_by_reference(root=SUBMISSIONS):
    """For each php-src tag, the tests that the newest run of the reference engine on it did not run.

    The newest run counts for older runs too, so that scores on one release can be compared."""
    tests = {}
    for path in sorted((Path(root) / REFERENCE).glob("*.json")):  # The names are times.
        data = json.loads(path.read_text())
        tests[data["corpus"]["php-src"]["tag"]] = {r["test"] for r in data["results"] if r["status"] in NOT_RUN}
    return tests


def load_submissions(root=SUBMISSIONS):
    left_out, subs = not_run_by_reference(root), []
    for path in sorted(Path(root).glob("*/*.json")):
        data = json.loads(path.read_text())
        subs.append(Submission(path, data, root, left_out.get(data["corpus"]["php-src"]["tag"], frozenset())))
    return sorted(subs, key=lambda s: (s.engine, s.time))
