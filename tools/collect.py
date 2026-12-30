"""Add the results of an Accord nightly run to submissions/. Usage: collect.py <directory>

The directory holds the run's artifacts, accord-<engine>/results.json. Prints a summary in Markdown,
or nothing when there is nothing to add."""
import json
import shutil
import sys
from pathlib import Path

from build_site import pct
from common import SUBMISSIONS, Submission, load_submissions
from validate import expected_name


def refs(sub):
    """What decides a run's results. The harness commit also fixes the commit of the engine."""
    return sub.harness["commit"], sub.php_src["commit"]


def collect(source, root=SUBMISSIONS):
    """Copies each result file, unless the engine's latest submission has the same refs.
    Returns pairs of the new and the previous submission."""
    latest = {s.engine: s for s in load_submissions(root)}
    added = []
    for path in sorted(Path(source).glob("accord-*/results.json")):
        data = json.loads(path.read_text())
        target = Path(root) / expected_name(data)
        new = Submission(target, data, root)
        old = latest.get(new.engine)
        if old and (refs(old) == refs(new) or old.time >= new.time):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        added.append((new, old))
    # The new run of the reference engine can change every score, so count again with all files in place.
    scored = {s.path: s for s in load_submissions(root)} if added else {}
    return [(scored[new.path], old and scored[old.path]) for new, old in added]


def summary(added):
    lines = ["| Engine | php-src | Passed | Score | Previous score |", "|---|---|--:|--:|--:|"]
    for new, old in added:
        passed, total = new.score
        lines.append(f"| {new.engine} | {new.php_src['tag']} | {passed:,} of {total:,} | {pct(passed, total)} "
                     f"| {pct(*old.score) if old else '–'} |")
    return "\n".join(lines)


if __name__ == "__main__":
    result = collect(sys.argv[1])
    if result:
        print(summary(result))
