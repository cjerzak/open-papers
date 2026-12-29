#!/usr/bin/env python3
"""Mirror this repository to the Hugging Face dataset cjerzak/open-papers.

  python3 scripts/publish_hf.py --build DIR   only write the dataset files to DIR
  python3 scripts/publish_hf.py               build, then upload

GitHub is the master copy: anything on Hugging Face that is not built here is
removed. .github/workflows/huggingface.yml runs this after every push.

Uploading needs `pip install huggingface_hub` and a login or the HF_TOKEN variable.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import build

DATASET = "cjerzak/open-papers"
FOLDERS = {"published": "published", "preprint": "preprints"}

CARD = """---
pretty_name: "Open Papers: Connor T. Jerzak"
language:
- en
license: other
license_name: mixed-see-each-paper
license_link: LICENSE
size_categories:
- n<1K
tags:
- scientific-papers
- political-science
- causal-inference
- earth-observation
- text-as-data
- large-language-models
- pdf
configs:
- config_name: default
  data_files:
  - split: published
    path: "published/*"
  - split: preprints
    path: "preprints/*"
---

# Open Papers

Open versions of published papers ({published}) and preprints ({preprint}) by
[Connor T. Jerzak]({site}) and co-authors. Each row of the table is one paper: its PDF, title,
authors, year, venue, DOI, arXiv ID and license.

This is a mirror. The master copy is [on GitHub]({repo}), and there is a
[page with previews]({base}). [BibTeX](papers.bib) · [Catalog as JSON](papers.json)

```python
from datasets import load_dataset  # also needs: pip install pdfplumber

papers = load_dataset("{dataset}")
papers["published"][0]["title"]
```

{papers}
## Rights

Copyright in each paper stays with its authors or publisher. Where a paper has an open license, it
is listed above and in the `license` column, and applies to that PDF only. A blank license means
that no open license is recorded. The catalog files are under the [MIT License](LICENSE).
"""


def row(paper):
    # Blank text, not null: a column that is null in every row of one split breaks the viewer.
    return {
        "file_name": Path(paper["pdf"]).name,
        "title": paper["title"],
        "authors": paper["authors"],
        "year": paper["year"],
        "venue": paper["venue"],
        "version": paper["version"],
        "doi": paper.get("doi") or "",
        "arxiv": paper.get("arxiv") or "",
        "license": paper.get("license") or "",
        "id": paper["id"],
    }


def text_files(papers):
    """Every file in the dataset except the PDFs, as {path: text}."""
    counts = {s: sum(p["status"] == s for p in papers) for s in FOLDERS}
    files = {
        "README.md": CARD.format(papers=build.paper_list(papers), site=build.SITE, repo=build.REPO,
                                 base=build.BASE, dataset=DATASET, **counts),
    }
    for name in ("LICENSE", "papers.json", "papers.bib"):
        files[name] = (build.ROOT / name).read_text(encoding="utf-8")
    for status, folder in FOLDERS.items():
        rows = [json.dumps(row(p), ensure_ascii=False) for p in papers if p["status"] == status]
        files[f"{folder}/metadata.jsonl"] = "\n".join(rows) + "\n"
    return files


def write(papers, out):
    for name, text in text_files(papers).items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for p in papers:
        shutil.copyfile(build.ROOT / p["pdf"], out / p["pdf"])


def main():
    papers = build.load()
    if "--build" in sys.argv:
        write(papers, Path(sys.argv[sys.argv.index("--build") + 1]))
        return 0

    from huggingface_hub import HfApi

    commit = os.environ.get("GITHUB_SHA") or subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=build.ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        write(papers, Path(tmp))
        HfApi().upload_folder(repo_id=DATASET, repo_type="dataset", folder_path=tmp,
                              delete_patterns="*", commit_message=f"Sync from GitHub {commit[:7]}")
    print(f"Hugging Face is up to date: https://huggingface.co/datasets/{DATASET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
