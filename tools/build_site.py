"""Build the dashboard: index.html (guide and current matrix) and history.html."""
import argparse
import math
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from common import EXCLUDED, PHP_SRC, SUBMISSIONS, corpus_lag, count_tests, fetch_releases, load_submissions, newest_release

HARNESS = "https://github.com/accord-conformance/accord"

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#191919);--ink:light-dark(#191919,#efefef);
--soft:light-dark(#5c5c5c,#a8a8a8);--line:light-dark(#dedede,#3a3a3a);--data:light-dark(#257de0,#338ced)}
*{box-sizing:border-box}
body{margin:0 auto;max-width:1240px;padding:24px max(16px,3vw) 64px;background:var(--bg);color:var(--ink);
font:16px/1.5 system-ui,sans-serif}
nav{display:flex;flex-wrap:wrap;gap:4px 24px;align-items:baseline;border-bottom:1px solid var(--line);padding-bottom:12px}
nav strong{font-size:20px;margin-right:auto}
a{color:inherit;text-underline-offset:3px}a:hover{color:var(--data)}a:focus-visible{outline:2px solid var(--data);outline-offset:2px}
nav a[aria-current]{font-weight:650;text-decoration:none}
h1{font-size:32px;line-height:1.15;margin:32px 0 8px}h2{font-size:21px;margin:40px 0 8px}h3{font-size:16px;margin:0}
p{max-width:70ch;margin:8px 0}ul,ol{max-width:70ch;margin:8px 0;padding-left:22px}li{margin:6px 0}b{font-weight:650}.soft,caption{color:var(--soft)}
.notice{border:1px solid var(--ink);padding:10px 14px;max-width:none;font-weight:650}
.scroll{overflow-x:auto;margin-top:12px}
table{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:15px}
th,td{padding:7px 14px 7px 0;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap;vertical-align:top}
th:first-child,td:first-child{text-align:left}th{font-weight:650}tbody th{font-weight:400}
thead th{white-space:normal;vertical-align:bottom}.summary td:last-child{white-space:normal;min-width:300px}
footer{margin-top:40px}
.left th,.left td{text-align:left}
td small{color:var(--soft);font-size:13px;margin-left:6px}
code{font-size:13px}
.charts{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:28px 32px;margin-top:16px}
svg{display:block;width:100%;height:auto;max-width:420px;overflow:visible}svg text{font:12px system-ui,sans-serif;fill:var(--soft)}
svg .end{fill:var(--ink);font-weight:650}
.grid{stroke:var(--line)}.mark{fill:none;stroke:var(--data);stroke-width:2;stroke-linejoin:round}
.dot{fill:var(--data);stroke:var(--bg);stroke-width:2}
"""


def pct(passed, total):
    # Rounded down, so that only a complete pass reads as 100%.
    return f"{math.floor(1000 * passed / total) / 10:.1f}%" if total else "–"


def lag_text(lag):
    n, days = lag
    if not n:
        return "none"
    return f"{n} release{'s' * (n != 1)}, {days} day{'s' * (days != 1)}"


def table(head, rows, cls=""):
    """Cells are HTML; callers escape. The first cell of each row is its header."""
    h = "".join(f'<th scope="col">{c}</th>' for c in head)
    b = "".join(f'<tr><th scope="row">{r[0]}</th>' + "".join(f"<td>{c}</td>" for c in r[1:]) + "</tr>\n" for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>\n{b}</tbody></table></div>'


class Site:
    def __init__(self, subs, releases, now, repo_url, test_count, notice=""):
        self.test_count = test_count
        self.subs, self.releases, self.now = subs, releases, now
        self.repo_url, self.notice = repo_url.rstrip("/"), notice
        self.engines = {}
        for s in subs:
            self.engines.setdefault(s.engine, []).append(s)
        self.current = [runs[-1] for runs in self.engines.values()]

    def link(self, sub, text):
        return f'<a href="{escape(self.repo_url)}/raw/main/{escape(sub.path)}">{text}</a>'

    def page(self, here, title, body):
        nav = "".join(
            f'<a href="{href}"{" aria-current=page" if href == here else ""}>{name}</a>'
            for href, name in (("index.html", "Home"), ("history.html", "History")))
        notice = f'<p class="notice">{escape(self.notice)}</p>' if self.notice else ""
        newest = newest_release(self.releases, self.now)
        return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title} – Accord</title><style>{CSS}</style></head><body>
<nav><strong>Accord results</strong>{nav}<a href="{escape(self.repo_url)}">Data</a></nav>
{notice}<main><h1>{title}</h1>
{body}</main>
<footer class="soft"><p>Newest php-src release: {newest.tag}. Built {self.now:%Y-%m-%d %H:%M} UTC.
Engines are listed alphabetically. Accord publishes data and does not rank engines.</p></footer>
</body></html>
"""

    def empty(self):
        return ("<p>No results have been submitted yet. When the first engine run is merged, "
                "this page shows it.</p>")

    def refs(self, subs):
        rows = [[escape(s.engine), self.link(s, s.started_at), escape(s.version), f"<code>{s.digest[:19]}…</code>",
                 f'{s.php_src["tag"]} <code>{s.php_src["commit"][:12]}</code>',
                 f"<code>{s.community[:12]}</code>" if s.community else "not run",
                 f'{escape(s.harness["version"])} <code>{s.harness["commit"][:12]}</code>'] for s in subs]
        return ("<h2>Recorded refs</h2><p>What each run used. Commits and digests are shortened here; "
                "the linked JSON has them in full.</p>"
                + table(["Engine", "Run", "Engine version", "Engine digest", "php-src", "Community tests", "Harness"],
                        rows, "left"))

    def index(self):
        if not self.current:
            return self.page("index.html", "PHP engines, one set of tests", self.guide(self.empty(), ""))
        summary = []
        for s in self.current:
            p, t = s.score
            other = " · ".join(f"{n:,} {k}" for k, n in sorted(s.statuses.items()) if k != "pass")
            un = s.verdicts.get("unclassified", (0, 0))[1]
            summary.append([escape(s.engine), self.link(s, pct(p, t)), f"{p:,} of {t:,}",
                            s.php_src["tag"], lag_text(corpus_lag(self.releases, s.php_src["tag"], self.now)), f"{un:,}",
                            f"{s.left_out:,}", *("{:,} of {:,}".format(*s.verdicts.get(v, (0, 0))) for v in EXCLUDED),
                            other or "none"])
        areas = sorted({a for s in self.current for a in s.areas})
        matrix = []
        for a in areas:
            row = [escape(a)]
            for s in self.current:
                p, t = s.areas.get(a, (0, 0))
                row.append(self.link(s, pct(p, t)) + f"<small>{p:,}/{t:,}</small>" if t else "–")
            matrix.append(row)
        latest = ("<p>The latest submission of each engine.</p>"
                  + table(["Engine", "Score", "Passed", "php-src", "Behind newest release", "Scored but unclassified",
                           "Not run by Zend, not scored", "Zend artifact, not scored", "Implementation-defined, not scored",
                           "Scored tests not passed"], summary, "summary"))
        detail = ("<h2>By area</h2><p>Scored tests only. Each cell links to the run’s full JSON.</p>"
                  + table(["Area", *(escape(s.engine) for s in self.current)], matrix)
                  + self.refs(self.current))
        return self.page("index.html", "PHP engines, one set of tests", self.guide(latest, detail))

    def guide(self, latest, detail):
        """The home page: results first, then how to read, trust and join them."""
        return f"""<p>Accord runs PHP’s own test suite against different PHP engines and publishes what passes. Every engine
gets the same tests and the same rules, including Zend, the engine behind php.net’s PHP.</p>
<p>New here? <a href="#read">How to read the results</a> · <a href="#fresh">Are the tests up to date?</a> ·
<a href="#join">Add your engine</a></p>
<h2 id="results">Current results</h2>
{latest}
<h2 id="read">How to read the results</h2>
<ul>
<li><b>Score</b> is the share of scored tests that pass. A test that an engine skips but Zend runs
stays in that engine’s total, so no other engine raises its score by skipping tests.</li>
<li><b>Tests that Zend itself does not run are not scored</b>, for any engine. Most need Windows or a 32-bit system,
some need another version of a library, and a few are marked in PHP as expected to fail.</li>
<li><b>Some tests are shown but not scored.</b> They check Zend’s internals, such as exact memory use, or behaviour PHP
leaves open. Tests nobody has classified yet are scored and also counted separately.</li>
<li><b>Behind newest release</b> says how old the tests in a run are. Compare two engines only when they ran the same
php-src release.</li>
<li><b>Every score links to its data</b>: each test, its outcome, and the difference from the expected output when it
failed.</li>
<li><b><a href="history.html">History</a></b> shows how each engine changes over time.</li>
</ul>
<h2 id="fresh">Are the tests up to date with PHP?</h2>
{self.freshness()}
<h2 id="join">Add your engine</h2>
<p>Any PHP engine can take part if its source is public under an OSI-approved licence and others can reproduce its build.
It does not need to pass a minimum number of tests.</p>
<p><b>Today:</b> <a href="{escape(self.repo_url)}/issues/new?template=propose-engine.yml">propose your engine</a> on GitHub.
The tool that runs the tests is <a href="{HARNESS}">public</a>, and this is how an engine joins:</p>
<ol>
<li>You add a short file that says where to get your engine and how to start it. Your team owns that file.</li>
<li>Every night, Accord builds your engine and runs every test on the newest php-src release.</li>
<li>You list the failures you already know about, so that only new ones raise an alarm.</li>
<li>Your results appear on this page. A later run adds to your history when your engine, the tests or Accord
changed.</li>
</ol>
{detail}"""

    def freshness(self):
        newest = newest_release(self.releases, self.now)
        behind = [s for s in self.current if corpus_lag(self.releases, s.php_src["tag"], self.now)[0]]
        if not self.current:
            state = "There are no runs to compare with it yet."
        elif behind:
            state = (f"{len(self.current) - len(behind)} of {len(self.current)} engines have run its tests. Still on an older "
                     f"release: {', '.join(escape(s.engine) for s in behind)}.")
        else:
            state = "Every engine’s latest run used its tests."
        return f"""<p>The newest PHP release is <a href="{PHP_SRC}/tree/{newest.tag}"><b>{newest.tag}</b></a>, tagged
{newest.date:%Y-%m-%d}, with {self.test_count:,} test files. {state}</p>
<p>Accord keeps no copy of the tests. Each run takes them from the newest php-src release the tool supports and records the
exact commit. Submissions are rejected if that commit does not match the official release.</p>
<p>This page looks for new PHP releases once a day. It last looked on {self.now:%Y-%m-%d at %H:%M} UTC. If that is more than
two days ago, the daily check has stopped and the comparison above may be out of date.</p>"""

    def chart(self, name, points, top, unit):
        """One engine, one measure. All charts of a measure share both scales."""
        x0, x1, y0, y1 = 40, 300, 130, 14
        start, end = min(s.time for s in self.subs), max(s.time for s in self.subs)
        span = (end - start).total_seconds() or 1
        xy = [(x0 + (x1 - x0) * (t - start).total_seconds() / span, y0 - (y0 - y1) * v / top, label)
              for t, v, label in points]
        grid = "".join(f'<line class="grid" x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}"/>'
                       f'<text x="{x0 - 6}" y="{y + 4:.1f}" text-anchor="end">{v:g}{unit}</text>'
                       for v in (0, top / 2, top) for y in [y0 - (y0 - y1) * v / top])
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in xy)
        dots = "".join(f'<g><title>{escape(l)}</title><circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="transparent"/>'
                       f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="4"/></g>' for x, y, l in xy)
        ends = f'<text x="{x0}" y="150">{start:%Y-%m-%d}</text>'
        if end.date() != start.date():
            ends += f'<text x="{x1}" y="150" text-anchor="end">{end:%Y-%m-%d}</text>'
        x, y, _ = xy[-1]
        value = f'<text class="end" x="{x + 9:.1f}" y="{y + 4:.1f}">{points[-1][1]:g}{unit}</text>'
        return (f'<div><h3>{escape(name)}</h3><svg viewBox="0 0 345 156" role="img" aria-label="{escape(name)}, '
                f'values in the table below">{grid}<polyline class="mark" points="{line}"/>{dots}{value}{ends}</svg></div>')

    def history(self):
        if not self.subs:
            return self.page("history.html", "History", self.empty())
        scores, lags, rows = {}, {}, []
        for name, runs in self.engines.items():
            for s in runs:
                p, t = s.score
                lag = corpus_lag(self.releases, s.php_src["tag"], s.time)
                when = f"{s.time:%Y-%m-%d}"
                scores.setdefault(name, []).append(
                    (s.time, math.floor(1000 * p / t) / 10 if t else 0, f"{when}: {pct(p, t)}, {p:,} of {t:,}"))
                lags.setdefault(name, []).append((s.time, lag[0], f"{when}: {s.php_src['tag']}, behind: {lag_text(lag)}"))
                rows.append((s.time, name, [escape(name), self.link(s, s.started_at), pct(p, t), f"{p:,} of {t:,}",
                                            s.php_src["tag"], lag_text(lag)]))
        most = max(v for pts in lags.values() for _, v, _ in pts)
        top = max(2, most + most % 2)
        body = ("<p>Every submission so far. Each one ran the newest php-src tests its runner supported at that time, "
                "so the set of tests changes between runs.</p><h2>Score</h2><div class=charts>"
                + "".join(self.chart(n, p, 100, "%") for n, p in scores.items())
                + "</div><h2>Releases behind php-src</h2><p>Counted when the run started.</p><div class=charts>"
                + "".join(self.chart(n, p, top, "") for n, p in lags.items())
                + "</div><h2>All submissions</h2>"
                + table(["Engine", "Run", "Score", "Passed", "php-src", "Behind newest release"],
                        [r[2] for r in sorted(rows, key=lambda r: (r[0], r[1]), reverse=True)])
                + self.refs(self.subs))
        return self.page("history.html", "History", body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=Path("_site"))
    ap.add_argument("--submissions", type=Path, default=SUBMISSIONS)
    ap.add_argument("--repo-url", required=True)
    ap.add_argument("--notice", default="", help="banner for previews, such as 'Synthetic data'")
    args = ap.parse_args()
    now, releases = datetime.now(timezone.utc), fetch_releases()
    site = Site(load_submissions(args.submissions), releases, now, args.repo_url,
                count_tests(newest_release(releases, now).tag), args.notice)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "index.html").write_text(site.index())
    (args.out / "history.html").write_text(site.history())
    print(f"{len(site.subs)} submissions, {len(site.engines)} engines -> {args.out}")


if __name__ == "__main__":
    main()
