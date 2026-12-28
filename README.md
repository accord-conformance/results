# Accord results

Results of running one PHP test corpus against many PHP engines, collected by the
Accord conformance harness. The dashboard is published from this repository
with GitHub Pages:

- **Current** shows each engine's latest submission, by test area.
- **History** shows how each engine's score and its distance from the newest
  php-src release change over time.

There are no submissions yet. The harness is still in development.

## Submitting a run

Open a pull request that adds one file:

    submissions/<engine>/<started_at>.json     e.g. 20261207T000000Z.json

The format is in [`schema/result.schema.json`](schema/result.schema.json). CI rejects:

- a file that does not match the schema, or whose name does not match its contents;
- results that are not sorted by test ID, or that repeat a test;
- a php-src tag that is not a stable release, or whose commit is wrong;
- any change to, or removal of, a published submission. Submissions are append-only.

A run on an older php-src release gets a warning, and the dashboard shows the gap.

## How the numbers are made

- **Score**: tests with status `pass`, out of all tests whose verdict is
  `normative`, `disputed` or `unclassified`. Skipped, unsupported and
  missing-capability tests stay in the total and are broken down next to the score.
- `zend-artifact` and `implementation-defined` tests are shown separately and not scored.
- **Behind newest release**: how many stable php-src releases have a higher version
  than the one tested, and the days between the two release dates.
- Engines are listed alphabetically. Accord publishes data and does not rank engines.

## Working on this repository

Python 3.12 or newer. Only validation needs a package: `pip install jsonschema==4.26.0`.

    python -m unittest discover -s tests
    python tools/validate.py
    python tools/build_site.py --repo-url https://github.com/accord-conformance/results

To preview the dashboard with made-up data:

    python tests/synthetic.py /tmp/synthetic
    python tools/build_site.py --submissions /tmp/synthetic --notice "Synthetic data" \
      --repo-url https://example.org -o /tmp/preview
