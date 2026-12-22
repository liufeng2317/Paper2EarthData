"""Build the HTML version of the documentation: every docs/*.md -> docs/html/<name>.html.

    python docs/build_html.py            # needs the python-markdown package (pip install markdown)
    python docs/build_html.py --check    # build, then only check the links
    python docs/build_html.py --out _site --repo-url https://github.com/<owner>/<repo>/blob/main   # the website

One shared template: a left navigation with every page, the page title from its first heading, light and dark mode
(prefers-color-scheme), no external resources. Links between pages (x.md, x.md#anchor) become x.html; other relative
links (repository files and folders) are rewritten relative to docs/html/, or, with --repo-url, to the repository
on GitHub, so that the pages can be published on their own (GitHub Pages, .github/workflows/pages.yml). After the
build every internal link and anchor is checked; the script exits 1 if one does not resolve.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

import markdown

DOCS = Path(__file__).resolve().parent
OUT = DOCS / "html"
# navigation order; pages not listed here follow in alphabetical order
ORDER = ["index", "cases", "reproduce"]

CSS = """
:root {
  --bg: #ffffff; --fg: #1f2328; --muted: #59636e; --border: #d1d9e0; --nav-bg: #f6f8fa;
  --code-bg: #f3f4f6; --link: #0b5c66; --accent: #1b6f78; --row: #fafbfc;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f1419; --fg: #e6e8eb; --muted: #9aa4af; --border: #30363d; --nav-bg: #151b23;
    --code-bg: #1c2229; --link: #6cc4cc; --accent: #6cc4cc; --row: #131920;
  }
}
* { box-sizing: border-box; }
html { font-size: 16px; }
body {
  margin: 0; background: var(--bg); color: var(--fg);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; line-height: 1.6;
  display: flex; min-height: 100vh;
}
nav {
  width: 15rem; flex: 0 0 15rem; background: var(--nav-bg); border-right: 1px solid var(--border);
  padding: 1.5rem 1rem; position: sticky; top: 0; height: 100vh; overflow-y: auto;
}
nav .brand { font-weight: 700; font-size: 1.05rem; margin: 0 0 1rem 0.5rem; color: var(--fg); }
nav ul { list-style: none; margin: 0; padding: 0; }
nav li a {
  display: block; padding: 0.35rem 0.5rem; border-radius: 6px; color: var(--fg); text-decoration: none;
  font-size: 0.95rem;
}
nav li a:hover { background: var(--code-bg); }
nav li a.current { background: var(--accent); color: var(--bg); font-weight: 600; }
main { flex: 1 1 auto; min-width: 0; padding: 2rem 3rem 4rem; }
article { max-width: 60rem; }
h1, h2, h3, h4 { line-height: 1.25; margin: 1.8em 0 0.6em; }
h1 { font-size: 2rem; margin-top: 0; padding-bottom: 0.3em; border-bottom: 1px solid var(--border); }
h2 { font-size: 1.45rem; padding-bottom: 0.25em; border-bottom: 1px solid var(--border); }
h3 { font-size: 1.15rem; }
p, ul, ol { margin: 0 0 1em; }
li { margin: 0.2em 0; }
a { color: var(--link); }
code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; font-size: 0.88em;
  background: var(--code-bg); padding: 0.1em 0.35em; border-radius: 4px;
}
pre {
  background: var(--code-bg); border: 1px solid var(--border); border-radius: 6px; padding: 0.9rem 1rem;
  overflow-x: auto; line-height: 1.45;
}
pre code { background: none; padding: 0; font-size: 0.85em; }
.table-wrap { overflow-x: auto; margin: 0 0 1.2em; }
table { border-collapse: collapse; font-size: 0.9rem; min-width: 50%; }
th, td { border: 1px solid var(--border); padding: 0.4rem 0.65rem; text-align: left; vertical-align: top; }
th { background: var(--nav-bg); font-weight: 600; }
tbody tr:nth-child(even) { background: var(--row); }
footer { margin-top: 3rem; color: var(--muted); font-size: 0.85rem; }
@media (max-width: 52rem) {
  body { display: block; }
  nav { width: auto; height: auto; position: static; border-right: none; border-bottom: 1px solid var(--border); }
  nav ul { display: flex; flex-wrap: wrap; gap: 0.25rem; }
  main { padding: 1.25rem 1rem 3rem; }
}
"""

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{title} | Paper2EarthData</title>
<style>{css}</style>
</head>
<body>
<nav>
<div class="brand">Paper2EarthData</div>
<ul>
{nav}
</ul>
</nav>
<main>
<article>
{body}
</article>
<footer>Generated from docs/{source} by docs/build_html.py.</footer>
</main>
</body>
</html>
"""


def pages() -> list[Path]:
    found = {p.stem: p for p in DOCS.glob("*.md")}
    names = [n for n in ORDER if n in found] + sorted(n for n in found if n not in ORDER)
    return [found[n] for n in names]


def title_of(text: str, fallback: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else fallback


HREF = re.compile(r'(href|src)="([^"]*)"')


def rewrite_link(url: str, page_names: set[str], repo_url: str | None = None) -> str:
    """A link of a docs page, as it must read from the output folder: from docs/html/, or with ``repo_url`` as a link
    to the repository file on GitHub (which shows a folder as well)."""
    if not url or url.startswith(("#", "http://", "https://", "mailto:", "//")):
        return url
    path, sep, frag = url.partition("#")
    if "/" not in path and path.endswith(".md") and path[:-3] in page_names:
        return f"{path[:-3]}.html{sep}{frag}"
    if repo_url:
        target = (DOCS / unquote(path)).resolve()
        if not target.exists():
            raise SystemExit(f"docs link to a missing file: {url}")
        return f"{repo_url.rstrip('/')}/{target.relative_to(DOCS.parent).as_posix()}{sep}{frag}"
    return f"../{path}{sep}{frag}"


def build(out_dir: Path = OUT, repo_url: str | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    srcs = pages()
    names = {p.stem for p in srcs}
    titles = {p.stem: title_of(p.read_text(encoding="utf-8"), p.stem) for p in srcs}
    written = []
    for src in srcs:
        text = src.read_text(encoding="utf-8")
        md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"])
        body = md.convert(text)
        body = HREF.sub(lambda m: f'{m.group(1)}="{rewrite_link(html.unescape(m.group(2)), names, repo_url)}"', body)
        body = body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
        current = ' class="current" aria-current="page"'
        nav = "\n".join(f'<li><a href="{n}.html"{current if n == src.stem else ""}>{html.escape(titles[n])}</a></li>'
                        for n in (p.stem for p in srcs))
        out = out_dir / f"{src.stem}.html"
        out.write_text(TEMPLATE.format(title=html.escape(titles[src.stem]), css=CSS, nav=nav, body=body,
                                       source=src.name), encoding="utf-8")
        written.append(out)
    for stale in out_dir.glob("*.html"):
        if stale.stem not in names:
            stale.unlink()
    return written


class _Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for key in ("href", "src"):
            if a.get(key):
                self.links.append(a[key])


def check(files: list[Path]) -> list[str]:
    parsed = {}
    for f in files:
        c = _Collect()
        c.feed(f.read_text(encoding="utf-8"))
        parsed[f.resolve()] = c
    problems = []
    for f, c in parsed.items():
        for link in c.links:
            if link.startswith(("http://", "https://", "mailto:", "//")):
                continue
            path, _, frag = link.partition("#")
            target = (f.parent / unquote(path)).resolve() if path else f
            if not target.exists():
                problems.append(f"{f.name}: {link} -> missing {target}")
                continue
            if frag and target.suffix == ".html":
                ids = parsed[target].ids if target in parsed else set()
                if frag not in ids:
                    problems.append(f"{f.name}: {link} -> no anchor #{frag}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only report the link check")
    ap.add_argument("--out", type=Path, default=OUT, help="output folder (default: docs/html)")
    ap.add_argument("--repo-url", help="link repository files to this GitHub URL (…/blob/<branch>) instead of relative paths")
    a = ap.parse_args()
    files = build(a.out.resolve(), a.repo_url)
    if not a.check:
        for f in files:
            print("wrote", f)
    problems = check(files)
    for p in problems:
        print("BROKEN", p)
    print(f"{len(files)} pages, {'all internal links resolve' if not problems else f'{len(problems)} broken links'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
