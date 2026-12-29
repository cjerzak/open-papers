#!/usr/bin/env python3
"""Generate everything that is derived from papers.json.

Writes README.md, papers.bib, index.html, thumbs/*.webp and p/<id>/index.html.
Edit papers.json by hand, then run:  python3 scripts/build.py

Needs Python 3.9+, pdftoppm (poppler) and cwebp (webp).
"""
import html
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://cjerzak.github.io/open-papers/"
REPO = "https://github.com/cjerzak/open-papers"
HF = "https://huggingface.co/datasets/cjerzak/open-papers"
SITE = "https://connorjerzak.com/"
SECTIONS = [("published", "Publications"), ("preprint", "Preprints")]
THUMB_WIDTH = 440


def load():
    papers = json.loads((ROOT / "papers.json").read_text(encoding="utf-8"))
    return sorted(papers, key=lambda p: -p["year"])  # stable: keeps file order within a year


def thumb_path(paper):
    return "thumbs/" + Path(paper["pdf"]).stem + ".webp"


def links(paper):
    out = [("PDF", BASE + paper["pdf"])]
    if paper.get("doi"):
        out.append(("DOI", "https://doi.org/" + paper["doi"]))
    elif paper.get("url"):
        out.append(("Publisher", paper["url"]))
    if paper.get("arxiv"):
        out.append(("arXiv", "https://arxiv.org/abs/" + paper["arxiv"]))
    if paper.get("page"):
        out.append(("Overview", paper["page"]))
    return out


# ---------- papers.bib ----------

LATEX = {
    "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "Ö": r'{\"O}', "ö": r'{\"o}',
    "’": "'", "‘": "`", "“": "``", "”": "''", "–": "--", "—": "---",
}


def tex(text):
    return "".join(LATEX.get(c, c) for c in str(text))


def bibtex(paper):
    fields = {
        "title": "{" + tex(paper["title"]) + "}",
        "author": tex(" and ".join(paper["authors"])),
        "year": paper["year"],
    }
    fields.update({k: tex(v) for k, v in paper.get("bib", {}).items()})
    if paper["status"] == "preprint":
        fields["note"] = "Preprint"
    if paper.get("arxiv"):
        fields["eprint"] = paper["arxiv"]
        fields["archivePrefix"] = "arXiv"
        fields["primaryClass"] = paper["arxiv_class"]
    if paper.get("doi"):
        fields["doi"] = paper["doi"]
    fields["url"] = links(paper)[1][1] if len(links(paper)) > 1 else BASE + paper["pdf"]
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items())
    return f"@{paper['type']}{{{paper['id']},\n{body}\n}}\n"


# ---------- README.md ----------

def paper_list(papers):
    out = []
    for status, heading in SECTIONS:
        out += [f"## {heading}", ""]
        for p in (p for p in papers if p["status"] == status):
            refs = " · ".join(f"[{k}]({v})" for k, v in links(p))
            out.append(f"- **{p['title']}**  ")
            out.append(f"  {', '.join(p['authors'])}. *{p['venue']}*, {p['year']}.  ")
            out.append(f"  {refs} · {p['version']}" + (f" · {p['license']}" if p.get("license") else ""))
        out.append("")
    return "\n".join(out)


def readme(papers):
    counts = {s: sum(p["status"] == s for p in papers) for s, _ in SECTIONS}
    out = [
        "# Open Papers",
        "",
        f"Open versions of published papers ({counts['published']}) and preprints "
        f"({counts['preprint']}) by [Connor T. Jerzak]({SITE}) and co-authors.",
        "",
        f"[Browse with previews]({BASE}) · [BibTeX](papers.bib) · [Catalog as JSON](papers.json) · "
        f"[Hugging Face mirror]({HF}) · [Research page]({SITE}research/)",
        "",
        paper_list(papers),
    ]
    out += [
        "## Show these papers on a web page",
        "",
        "```html",
        '<div id="open-papers" data-layout="row"></div>',
        f'<script src="{BASE}papers.js" defer></script>',
        "```",
        "",
        'Set `data-layout` to `row` or `grid`, and `data-show` to `all`, `published` or `preprint`.',
        "",
        "## Add or update a paper",
        "",
        "1. Put the PDF in `published/` or `preprints/`.",
        "2. Add or edit its entry in `papers.json`.",
        "3. Run `python3 scripts/build.py`, then `python3 scripts/check.py`, and push. "
        f"The [Hugging Face mirror]({HF}) updates itself.",
        "",
        f"`{BASE}p/<id>/` always redirects to the current PDF, including after a preprint is published "
        "and its file moves.",
        "",
        "## Rights",
        "",
        "Copyright in each paper stays with its authors or publisher. Where a paper has an open license, "
        "it is listed above and applies to that PDF only. The code and catalog are under the "
        "[MIT License](LICENSE).",
        "",
    ]
    return "\n".join(out)


# ---------- index.html and p/<id>/ ----------

def index(papers):
    e = html.escape
    items = []
    for status, heading in SECTIONS:
        items.append(f"<h2>{heading}</h2>\n<ul>")
        for p in (p for p in papers if p["status"] == status):
            items.append(
                f'<li><a href="{e(p["pdf"])}">{e(p["title"])}</a>. '
                f'{e(", ".join(p["authors"]))}. <i>{e(p["venue"])}</i>, {p["year"]}.</li>'
            )
        items.append("</ul>")
    static = "\n".join(items)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Open Papers: Connor T. Jerzak</title>
<meta name="description" content="Open versions of published papers and preprints by Connor T. Jerzak and co-authors.">
<link rel="canonical" href="{SITE}pdfs/">
<style>
:root {{ color-scheme: light dark; }}
body {{ margin: 0 auto; max-width: 1120px; padding: 40px 20px 64px; font: 16px/1.5 system-ui, sans-serif;
  color: light-dark(#1c1c1c, #e8e8e8); background: light-dark(#fff, #1b1c1c); }}
h1 {{ margin: 0 0 4px; font-size: 30px; line-height: 1.2; }}
header p {{ margin: 0 0 28px; }}
a {{ color: inherit; text-underline-offset: 3px; }}
li {{ margin: 0 0 10px; }}
</style>
</head>
<body>
<header>
<h1>Open Papers</h1>
<p>Published papers and preprints by <a href="{SITE}">Connor T. Jerzak</a> and co-authors.
<a href="papers.bib">BibTeX</a> · <a href="{REPO}">GitHub</a> · <a href="{HF}">Hugging Face</a></p>
</header>
<main id="open-papers" data-layout="grid">
{static}
</main>
<script src="papers.js" defer></script>
</body>
</html>
"""


def redirect(paper):
    e = html.escape
    url = BASE + paper["pdf"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{e(paper["title"])}</title>
<link rel="canonical" href="{e(url)}">
<meta http-equiv="refresh" content="0; url=../../{e(paper["pdf"])}">
</head>
<body><p><a href="../../{e(paper["pdf"])}">{e(paper["title"])}</a></p></body>
</html>
"""


def generated(papers):
    files = {
        "README.md": readme(papers),
        "papers.bib": "\n".join(bibtex(p) for p in papers),
        "index.html": index(papers),
    }
    files.update({f"p/{p['id']}/index.html": redirect(p) for p in papers})
    return files


# ---------- thumbnails ----------

def make_thumb(paper):
    pdf, out = ROOT / paper["pdf"], ROOT / thumb_path(paper)
    if out.exists() and out.stat().st_mtime >= pdf.stat().st_mtime:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        stem = Path(tmp) / "page"
        subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-png",
                        "-scale-to-x", str(THUMB_WIDTH), "-scale-to-y", "-1", str(pdf), str(stem)],
                       check=True, capture_output=True)
        subprocess.run(["cwebp", "-quiet", "-q", "82", f"{stem}.png", "-o", str(out)], check=True)
    return True


def main():
    papers = load()
    for name, text in generated(papers).items():
        path = ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    ids = {p["id"] for p in papers}
    for old in (ROOT / "p").iterdir():
        if old.is_dir() and old.name not in ids:
            shutil.rmtree(old)
    (ROOT / "thumbs").mkdir(exist_ok=True)
    keep = {Path(thumb_path(p)).name for p in papers}
    for old in (ROOT / "thumbs").glob("*.webp"):
        if old.name not in keep:
            old.unlink()
    with ThreadPoolExecutor(6) as pool:
        made = sum(pool.map(make_thumb, papers))
    print(f"Built {len(papers)} papers ({made} new thumbnails).")


if __name__ == "__main__":
    sys.exit(main())
