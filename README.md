# Accord results

Results of running one PHP test corpus against many PHP engines, collected by the
Accord conformance harness. The dashboard is published from this repository
with GitHub Pages:

- **Home** explains the project and shows each engine's latest submission, by test area.
- **History** shows how each engine's score and its distance from the newest
  php-src release change over time.

Site: https://accord-conformance.github.io/results/

The results come from the nightly run of [the harness](https://github.com/accord-conformance/accord).

## Adding your engine

Any PHP engine can take part if its source is public under an OSI-approved licence and
its build is reproducible. There is no minimum score.

To join, [propose your engine](../../issues/new?template=propose-engine.yml), or open a pull request
in the harness that adds it. Its results then arrive here with the next nightly run.

## How results arrive

Every day, the [`Collect`](.github/workflows/collect.yml) workflow downloads the results of Accord's latest
nightly run. For each engine whose latest submission used another version of Accord or of php-src, it adds the
new file to a pull request. Merging it publishes the results. A new version of an engine is also a new version
of Accord, because Accord records which version of each engine it runs.

The workflow needs the setting "Allow GitHub Actions to create and approve pull requests",
under Settings > Actions > General, in the organization and in this repository.

## Are the tests up to date with PHP?

This repository keeps no copy of the tests. Each run takes them from the newest php-src
release the harness supports and records the tag and commit, which CI checks against php-src.
The site is rebuilt daily and compares each engine's latest run with the newest release.
The home page shows when it last looked. GitHub turns off scheduled workflows in a public
repository after 60 days without activity; if that happens, enable the Pages workflow
again in the Actions tab.

## Submission format

For harness output only. A submission is a pull request that adds one file:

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
- **Not run by Zend**: tests that Zend skips, whose extension Zend lacks, or that php-src expects
  to fail (`skip`, `missing-capability` and `xfail`). They are not scored for any engine. The newest
  Zend run on a php-src release decides this for all runs on that release, so older scores can
  change when Zend runs more tests. Without a Zend run on that release, every test counts.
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
