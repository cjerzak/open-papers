#!/usr/bin/env python3
"""Check the repository before pushing.

  python3 scripts/check.py          local files
  python3 scripts/check.py --site   also compare with connorjerzak.com/PDFs/
  python3 scripts/check.py --live   also request every published file from GitHub Pages
  python3 scripts/check.py --hf     also compare every file with the Hugging Face mirror
"""
import hashlib
import html
import json
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build
import publish_hf

ROOT = build.ROOT
MAX_MB = 50  # GitHub warns above 50 MiB and blocks above 100 MiB
REQUIRED = ("id", "status", "type", "year", "title", "authors", "venue", "version", "pdf")
FOLDER = {"published": "published", "preprint": "preprints"}
# Publisher download notices that record who fetched the file and when.
STAMP = re.compile(r"IP address:?\s*\d|Downloaded (from|by) .{0,80}\bon \d|\b\d{1,3}(\.\d{1,3}){3}, on \d")
PAGE_API = "https://connorjerzak.com/wp-json/wp/v2/pages/8601?_fields=content"


def norm(text):
    return re.sub(r"[^a-z0-9]", "", html.unescape(text).lower())


def pdf_text(path, *args):
    run = subprocess.run(["pdftotext", *args, str(path), "-"], capture_output=True)
    return run.stdout.decode("utf-8", "replace")


def fetch(url, method="GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "open-papers-check"})
    with urllib.request.urlopen(req, timeout=45) as res:
        return res.status, res.headers, (res.read() if method == "GET" else b"")


def check_pdf(paper):
    path, errors = ROOT / paper["pdf"], []
    if not path.exists():
        return [f"{paper['id']}: missing {paper['pdf']}"]
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-"):
        errors.append(f"{paper['id']}: not a PDF")
    if len(raw) > MAX_MB * 2**20:
        errors.append(f"{paper['id']}: larger than {MAX_MB} MB")
    if norm(paper["title"])[:45] not in norm(pdf_text(path, "-l", "2")):
        errors.append(f"{paper['id']}: title not found on the first two pages")
    if STAMP.search(pdf_text(path)) or STAMP.search(raw.decode("latin-1")):
        errors.append(f"{paper['id']}: contains a publisher download stamp")
    if not (ROOT / build.thumb_path(paper)).exists():
        errors.append(f"{paper['id']}: no thumbnail")
    return errors


def check_local(papers):
    errors = []
    for p in papers:
        missing = [k for k in REQUIRED if not p.get(k)]
        if missing:
            errors.append(f"{p.get('id', '?')}: missing {', '.join(missing)}")
        elif Path(p["pdf"]).parent.name != FOLDER.get(p["status"]):
            errors.append(f"{p['id']}: status is {p['status']} but the file is in {p['pdf']}")
    for key in ("id", "pdf", "title"):
        values = [p.get(key) for p in papers]
        errors += [f"duplicate {key}: {v}" for v in sorted({v for v in values if values.count(v) > 1})]
    listed = {p["pdf"] for p in papers}
    for folder in FOLDER.values():
        for f in (ROOT / folder).iterdir():
            if f.suffix == ".pdf" and f"{folder}/{f.name}" not in listed:
                errors.append(f"not in papers.json: {folder}/{f.name}")
    for name, text in build.generated(papers).items():
        path = ROOT / name
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            errors.append(f"out of date, run build.py: {name}")
    with ThreadPoolExecutor(8) as pool:
        for found in pool.map(check_pdf, papers):
            errors += found
    return errors


def check_site(papers):
    content = json.loads(fetch(PAGE_API)[2])["content"]["rendered"]
    found = re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', content, re.S)
    site = {norm(re.sub(r"<[^>]+>", "", t)): html.unescape(re.sub(r"<[^>]+>", "", t))
            for u, t in found if u.endswith(".pdf") or "arxiv.org/pdf" in u}
    repo = {norm(p["title"]): p["title"] for p in papers}
    return ([f"on the website but not here: {site[k]}" for k in site.keys() - repo.keys()]
            + [f"here but not on the website: {repo[k]}" for k in repo.keys() - site.keys()])


def check_live(papers):
    want = {name: None for name in ("", "papers.json", "papers.bib", "papers.js")}
    for p in papers:
        want[p["pdf"]] = (ROOT / p["pdf"]).stat().st_size
        want[build.thumb_path(p)] = (ROOT / build.thumb_path(p)).stat().st_size
        want[f"p/{p['id']}/"] = None

    def one(item):
        name, size = item
        try:
            _, headers, _ = fetch(build.BASE + name, "HEAD")
        except Exception as err:
            return f"{name or 'index'}: {err}"
        if name.endswith(".pdf") and headers.get("Content-Type") != "application/pdf":
            return f"{name}: served as {headers.get('Content-Type')}"
        if size and int(headers.get("Content-Length", size)) != size:
            return f"{name}: size differs from the local file"
        if headers.get("Access-Control-Allow-Origin") != "*":
            return f"{name}: other sites cannot load it"
        return None

    with ThreadPoolExecutor(8) as pool:
        return [r for r in pool.map(one, want.items()) if r]


def check_hf(papers):
    want = {name: text.encode("utf-8") for name, text in publish_hf.text_files(papers).items()}
    want.update({p["pdf"]: (ROOT / p["pdf"]).read_bytes() for p in papers})
    api = f"https://huggingface.co/api/datasets/{publish_hf.DATASET}/tree/main?recursive=true"
    have = {f["path"]: f for f in json.loads(fetch(api)[2]) if f["type"] == "file"}
    have.pop(".gitattributes", None)
    errors = [f"Hugging Face: missing {n}" for n in want.keys() - have.keys()]
    errors += [f"Hugging Face: extra {n}" for n in have.keys() - want.keys()]
    for name in want.keys() & have.keys():
        data, remote = want[name], have[name]
        if "lfs" in remote:
            same = remote["lfs"]["oid"] == hashlib.sha256(data).hexdigest()
        else:
            same = remote["oid"] == hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        if not same:
            errors.append(f"Hugging Face: differs {name}")
    return errors


def main():
    papers = build.load()
    errors = check_local(papers)
    if "--site" in sys.argv:
        errors += check_site(papers)
    if "--hf" in sys.argv:
        errors += check_hf(papers)
    if "--live" in sys.argv:
        errors += check_live(papers)
    print("\n".join(errors) if errors else f"OK: {len(papers)} papers.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
