"""Lightweight local RAG Knowledge Engine supporting PDF, TXT, MD, Java, and Python."""

from __future__ import annotations

import io
import math
import re
from collections import Counter
from typing import Dict, List, Optional

from config import KNOWLEDGE_FILE
from utils.helpers import generate_id, utc_now_iso
from utils.storage import JSONStorage, StorageBackend

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "your", "have", "are",
    "was", "were", "will", "would", "could", "should", "about", "into", "their",
    "they", "them", "been", "being", "also", "more", "than", "when", "what",
    "which", "while", "where", "there", "here", "such", "only", "over", "after",
    "before", "between", "through", "during", "using", "used", "very", "just",
    "can", "not", "but", "all", "any", "each", "other", "some", "most", "make",
}


def _tokenize(text: str) -> List[str]:
    return [
        w for w in re.findall(r"[a-zA-Z0-9_]{2,}", (text or "").lower())
        if w not in _STOPWORDS
    ]


def _chunk_text(text: str, chunk_size: int = 900, overlap: int = 160) -> List[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    chunks: List[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        chunks.append(cleaned[start:end].strip())
        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


def extract_pages_from_bytes(filename: str, raw_bytes: bytes) -> List[Dict[str, object]]:
    """Extract text pages from PDF or plain text/code bytes."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("Install 'pypdf' to parse PDF files.") from exc
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages: List[Dict[str, object]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append({"page": idx, "text": text})
        return pages

    decoded = raw_bytes.decode("utf-8", errors="replace").strip()
    return [{"page": 1, "text": decoded}] if decoded else []


class KnowledgeBase:
    """Persistent chunk store with TF-IDF-style cosine keyword retrieval."""

    def __init__(self, storage: Optional[StorageBackend] = None) -> None:
        self.storage = storage or JSONStorage(KNOWLEDGE_FILE)

    def load_all(self) -> List[Dict[str, object]]:
        data = self.storage.load(default=[])
        return [d for d in data if isinstance(d, dict) and d.get("id")] if isinstance(data, list) else []

    def save_all(self, docs: List[Dict[str, object]]) -> None:
        self.storage.save(docs)

    def ingest_file(self, filename: str, raw_bytes: bytes) -> Dict[str, object]:
        """Extract, chunk, and store a document in the local RAG knowledge base."""
        if len(raw_bytes) > 5_000_000:
            raise ValueError("File exceeds the 5 MB upload limit.")
        pages = extract_pages_from_bytes(filename, raw_bytes)
        if not pages:
            raise ValueError(f"No readable text was found in '{filename}'.")

        chunks: List[Dict[str, object]] = []
        for page_entry in pages[:120]:
            pnum = int(page_entry["page"])
            for piece in _chunk_text(str(page_entry["text"])):
                chunks.append({"page": pnum, "text": piece})

        doc: Dict[str, object] = {
            "id": generate_id("doc"),
            "name": filename,
            "pages": len(pages),
            "chunks": chunks[:350],
            "uploaded_at": utc_now_iso(),
        }
        docs = self.load_all()
        # Replace existing document with the same name to prevent duplicate citations
        docs = [d for d in docs if d.get("name") != filename]
        docs.insert(0, doc)
        self.save_all(docs)
        return doc

    def delete_document(self, doc_id: str) -> bool:
        docs = self.load_all()
        remaining = [d for d in docs if d.get("id") != doc_id]
        if len(remaining) == len(docs):
            return False
        self.save_all(remaining)
        return True

    def clear_all(self) -> None:
        self.storage.clear([])

    def search(self, query: str, top_k: int = 4) -> List[Dict[str, object]]:
        """Retrieve the top-k relevant chunks with exact document & page citations."""
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        q_counts = Counter(q_tokens)

        all_chunks: List[Dict[str, object]] = []
        df: Counter[str] = Counter()
        for doc in self.load_all():
            name = str(doc.get("name", "document"))
            for idx, ch in enumerate(doc.get("chunks", []), start=1):  # type: ignore[arg-type]
                if not isinstance(ch, dict):
                    continue
                txt = str(ch.get("text", ""))
                toks = _tokenize(txt)
                if not toks:
                    continue
                c_map = Counter(toks)
                for term in set(c_map.keys()):
                    df[term] += 1
                all_chunks.append(
                    {
                        "source": name,
                        "page": int(ch.get("page", 1)),
                        "chunk_num": idx,
                        "text": txt,
                        "counts": c_map,
                        "norm": math.sqrt(sum(v * v for v in c_map.values())) or 1.0,
                    }
                )

        if not all_chunks:
            return []

        n_docs = len(all_chunks)
        scored: List[tuple[float, Dict[str, object]]] = []
        for entry in all_chunks:
            c_map: Counter[str] = entry["counts"]  # type: ignore[assignment]
            score = 0.0
            for term, q_tf in q_counts.items():
                tf = c_map.get(term, 0)
                if tf:
                    idf = math.log(1 + n_docs / (1 + df[term]))
                    score += tf * q_tf * idf
            if score > 0:
                score /= float(entry["norm"])  # type: ignore[arg-type]
                scored.append(
                    (
                        round(score, 4),
                        {
                            "source": entry["source"],
                            "page": entry["page"],
                            "chunk": entry["chunk_num"],
                            "score": round(score, 3),
                            "text": entry["text"],
                        },
                    )
                )

        scored.sort(key=lambda pair: -pair[0])
        return [item for _, item in scored[:top_k]]
