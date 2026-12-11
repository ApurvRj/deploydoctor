from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

# Ensure repo root is on sys.path when invoked as `python scripts/ingest.py`
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import upsert_knowledge_docs
from app.embeddings import embed_documents


_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def parse_markdown_doc(path: Path) -> tuple[dict[str, str], str]:
    """Parse optional simple key: value frontmatter from a Markdown runbook/incident."""
    text = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    match = _FRONTMATTER_RE.match(text)
    if match:
        for line in match.group(1).splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                meta[key.strip().lower()] = val.strip().strip("'\"")
        body = text[match.end() :]
    else:
        body = text

    meta.setdefault("title", path.stem.replace("_", " ").title())
    meta.setdefault("category", "unknown")
    meta.setdefault("doc_type", "runbook")
    return meta, body.strip()


def chunk_text(text: str, max_chars: int = 1800, overlap_chars: int = 200) -> list[str]:
    """Split markdown text into overlapping chunks along paragraph boundaries."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
            tail = current[-overlap_chars:] if overlap_chars > 0 else ""
            current = f"{tail}\n\n{para}".strip() if tail else para
        else:
            # Single paragraph exceeds max_chars; hard-slice cleanly.
            for start in range(0, len(para), max_chars - overlap_chars):
                chunks.append(para[start : start + max_chars])
            current = ""

    if current:
        chunks.append(current)
    return chunks


def ingest_directory(docs_dir: Path, batch_size: int = 16) -> int:
    """Embed all markdown runbooks/incidents under docs_dir and upsert into Supabase."""
    files = sorted(docs_dir.rglob("*.md"))
    if not files:
        print(f"No markdown files found in {docs_dir}")
        return 0

    pending_records: list[dict] = []
    pending_texts: list[str] = []

    for path in files:
        meta, body = parse_markdown_doc(path)
        rel_path = path.relative_to(ROOT_DIR).as_posix()
        chunks = chunk_text(body)
        for idx, chunk in enumerate(chunks):
            doc_id = f"{rel_path}#chunk-{idx}"
            embed_input = f"{meta['title']}\nCategory: {meta['category']}\n\n{chunk}"
            pending_texts.append(embed_input)
            pending_records.append(
                {
                    "doc_id": doc_id,
                    "doc_type": meta["doc_type"],
                    "category": meta["category"],
                    "title": meta["title"],
                    "source_path": rel_path,
                    "content": chunk,
                    "metadata": {
                        "chunk_index": idx,
                        "total_chunks": len(chunks),
                    },
                }
            )

    total = len(pending_records)
    for start in range(0, total, batch_size):
        batch_recs = pending_records[start : start + batch_size]
        batch_texts = pending_texts[start : start + batch_size]
        vectors = embed_documents(batch_texts)
        for rec, vec in zip(batch_recs, vectors):
            rec["embedding"] = vec
        upsert_knowledge_docs(batch_recs)
        print(f"Upserted {min(start + batch_size, total)}/{total} chunks...")

    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest runbooks & incidents into Supabase pgvector.")
    parser.add_argument(
        "--dir",
        type=Path,
        action="append",
        dest="dirs",
        help="Directory containing markdown runbooks/incidents (can be passed multiple times).",
    )
    args = parser.parse_args()
    dirs = args.dirs or [
        ROOT_DIR / "data" / "runbooks",
        ROOT_DIR / "data" / "incidents",
    ]
    total = 0
    for target_dir in dirs:
        if target_dir.exists():
            count = ingest_directory(target_dir)
            print(f"Done. Ingested {count} chunks from {target_dir}.")
            total += count
    print(f"Total ingested chunks: {total}.")


if __name__ == "__main__":
    main()
