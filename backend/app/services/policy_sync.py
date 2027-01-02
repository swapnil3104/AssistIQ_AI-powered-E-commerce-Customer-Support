"""Automatic policy document sync and DB-backed BM25 search service.

Reads markdown policy files from ``backend/policies/``, chunks them by heading,
persists them into the ``documents`` and ``document_chunks`` tables in the
support database, and keeps an in-memory BM25 index synchronized whenever any
policy file is added, edited, or removed.

When a file changes on disk:
1. SHA-256 content hash detects the change reliably.
2. The corresponding ``Document`` row is updated (version bumped) and its
   ``DocumentChunk`` rows are replaced inside a single DB transaction.
3. Removed files are marked ``status='inactive'``, ``is_active=False``.
4. The in-memory BM25 index is rebuilt automatically so the very next chat
   answer reflects the updated policy content.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import re
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models.Document import Document, DocumentChunk

logger = logging.getLogger(__name__)

POLICY_SOURCE_TAG = "backend_policies"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do",
    "does", "for", "from", "get", "have", "how", "i", "if", "in", "is", "it",
    "me", "my", "no", "not", "of", "on", "or", "our", "please", "should",
    "so", "that", "the", "their", "this", "to", "us", "was", "we", "what",
    "when", "where", "which", "who", "why", "will", "with", "would", "you",
    "your", "about", "tell",
}

_sync_lock = threading.RLock()
_last_snapshot: Optional[Tuple[Tuple[str, int, int], ...]] = None
_bm25_index: Optional[BM25Okapi] = None
_bm25_chunks: List[Dict[str, Any]] = []


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_policies_dir() -> Path:
    """Resolve the absolute path to backend/policies."""
    configured = Path(settings.policies_dir)
    if configured.is_absolute():
        return configured
    # Resolve relative to backend/ directory (two levels above app/services/)
    backend_root = Path(__file__).resolve().parents[2]
    return (backend_root / configured).resolve()


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]


def _bump_version(current: Optional[str]) -> str:
    if not current:
        return "1.0"
    parts = current.split(".")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return f"{parts[0]}.{int(parts[1]) + 1}"
    return "1.0"


def _compute_snapshot(policies_dir: Path) -> Tuple[Tuple[str, int, int], ...]:
    if not policies_dir.exists():
        return ()
    entries: List[Tuple[str, int, int]] = []
    for md_path in sorted(policies_dir.glob("*.md")):
        if md_path.name.lower() == "readme.md":
            continue
        try:
            st = md_path.stat()
            entries.append((md_path.name, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return tuple(entries)


def parse_policy_markdown(md_path: Path) -> Tuple[str, str, List[Dict[str, Any]]]:
    """Parse a policy markdown file into (title, sha256, chunk_dicts)."""
    raw_bytes = md_path.read_bytes()
    content_hash = hashlib.sha256(raw_bytes).hexdigest()
    raw = raw_bytes.decode("utf-8", errors="replace")

    title = md_path.stem.replace("_", " ")
    current_section = "Overview"
    buffer: List[str] = []
    chunks: List[Dict[str, Any]] = []

    def _flush(section_name: str, lines: List[str], idx: int) -> None:
        text = "\n".join(lines).strip()
        if len(text) < 20:
            return
        chunks.append(
            {
                "chunk_index": idx,
                "section": section_name[:200],
                "text": text,
                "token_count": len(text.split()),
                "chunk_id": f"{md_path.stem}_sec_{idx}",
            }
        )

    sec_idx = 0
    for line in raw.splitlines():
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", line.strip())
        if heading_match:
            if buffer:
                _flush(current_section, buffer, sec_idx)
                sec_idx += 1
                buffer = []
            heading_text = heading_match.group(2).strip()
            if heading_match.group(1) == "#":
                title = heading_text
            current_section = heading_text
        else:
            buffer.append(line)

    if buffer:
        _flush(current_section, buffer, sec_idx)

    return title, content_hash, chunks


def _extract_stored_hash(doc: Document) -> Optional[str]:
    if not doc.chunks:
        return None
    meta_raw = doc.chunks[0].metadata_json
    if not meta_raw:
        return None
    try:
        return json.loads(meta_raw).get("sha256")
    except Exception:
        return None


def _rebuild_bm25_from_chunks(chunk_rows: List[Dict[str, Any]]) -> None:
    global _bm25_index, _bm25_chunks
    _bm25_chunks = chunk_rows
    if not chunk_rows:
        _bm25_index = None
        return
    tokenized = [
        _tokenize(f"{c['document_title']} {c['section']} {c['text']}")
        for c in chunk_rows
    ]
    _bm25_index = BM25Okapi(tokenized)


def _load_active_policy_chunks_from_db(db: Session) -> List[Dict[str, Any]]:
    docs = (
        db.query(Document)
        .filter(
            Document.mime_type == "text/markdown",
            Document.status == "completed",
            Document.is_active.is_(True),
        )
        .order_by(Document.file_name.asc())
        .all()
    )
    rows: List[Dict[str, Any]] = []
    for doc in docs:
        is_policy = False
        for ch in sorted(doc.chunks, key=lambda c: c.chunk_index):
            meta: Dict[str, Any] = {}
            if ch.metadata_json:
                try:
                    meta = json.loads(ch.metadata_json)
                except Exception:
                    meta = {}
            if meta.get("source") == POLICY_SOURCE_TAG:
                is_policy = True
            if not is_policy:
                continue
            rows.append(
                {
                    "chunk_id": ch.embedding_id or f"doc_{doc.id}_chunk_{ch.chunk_index}",
                    "document_id": Path(doc.file_name).stem,
                    "db_document_id": doc.id,
                    "document_title": f"{doc.title} ({doc.file_name})",
                    "file_name": doc.file_name,
                    "version": doc.version,
                    "section": ch.section or "Overview",
                    "page": ch.page_number,
                    "text": ch.text,
                }
            )
    return rows


def sync_policies_to_db(db: Optional[Session] = None, force: bool = False) -> Dict[str, Any]:
    """Sync backend/policies/*.md into documents & document_chunks tables.

    Returns a summary dict with counts of added, updated, deactivated, and
    unchanged policy documents.
    """
    global _last_snapshot

    with _sync_lock:
        policies_dir = get_policies_dir()
        snapshot = _compute_snapshot(policies_dir)

        if not force and _last_snapshot == snapshot and _bm25_index is not None:
            return {"changed": False, "added": 0, "updated": 0, "deactivated": 0}

        owns_session = db is None
        session = SessionLocal() if owns_session else db
        added = 0
        updated = 0
        deactivated = 0
        unchanged = 0
        now = _utc_now()

        try:
            existing_docs = (
                session.query(Document)
                .filter(Document.mime_type == "text/markdown")
                .all()
            )
            policy_docs_by_name: Dict[str, Document] = {}
            for doc in existing_docs:
                # Track docs created by this policy sync service
                has_tag = False
                for ch in doc.chunks:
                    if ch.metadata_json and f'"{POLICY_SOURCE_TAG}"' in ch.metadata_json:
                        has_tag = True
                        break
                if has_tag or doc.status == "inactive" and (doc.file_name or "").endswith(".md"):
                    policy_docs_by_name[doc.file_name] = doc

            seen_files = set()
            if policies_dir.exists():
                for md_path in sorted(policies_dir.glob("*.md")):
                    if md_path.name.lower() == "readme.md":
                        continue
                    seen_files.add(md_path.name)
                    title, content_hash, parsed_chunks = parse_policy_markdown(md_path)
                    existing = policy_docs_by_name.get(md_path.name)

                    if existing is None:
                        doc = Document(
                            title=title,
                            file_name=md_path.name,
                            mime_type="text/markdown",
                            version="1.0",
                            status="completed",
                            is_active=True,
                            processed_at=now,
                        )
                        session.add(doc)
                        session.flush()
                        for ch in parsed_chunks:
                            meta = {
                                "source": POLICY_SOURCE_TAG,
                                "file_name": md_path.name,
                                "sha256": content_hash,
                                "chunk_id": ch["chunk_id"],
                            }
                            session.add(
                                DocumentChunk(
                                    document_id=doc.id,
                                    chunk_index=ch["chunk_index"],
                                    page_number=None,
                                    section=ch["section"],
                                    text=ch["text"],
                                    token_count=ch["token_count"],
                                    metadata_json=json.dumps(meta),
                                    embedding_id=ch["chunk_id"],
                                )
                            )
                        added += 1
                    else:
                        stored_hash = _extract_stored_hash(existing)
                        if (
                            stored_hash == content_hash
                            and existing.is_active
                            and existing.status == "completed"
                            and existing.title == title
                        ):
                            unchanged += 1
                            continue

                        existing.title = title
                        existing.version = _bump_version(existing.version)
                        existing.status = "completed"
                        existing.is_active = True
                        existing.error_summary = None
                        existing.processed_at = now

                        # Replace old chunks cleanly
                        session.query(DocumentChunk).filter(
                            DocumentChunk.document_id == existing.id
                        ).delete(synchronize_session=False)
                        session.flush()

                        for ch in parsed_chunks:
                            meta = {
                                "source": POLICY_SOURCE_TAG,
                                "file_name": md_path.name,
                                "sha256": content_hash,
                                "chunk_id": ch["chunk_id"],
                            }
                            session.add(
                                DocumentChunk(
                                    document_id=existing.id,
                                    chunk_index=ch["chunk_index"],
                                    page_number=None,
                                    section=ch["section"],
                                    text=ch["text"],
                                    token_count=ch["token_count"],
                                    metadata_json=json.dumps(meta),
                                    embedding_id=ch["chunk_id"],
                                )
                            )
                        updated += 1

            # Deactivate removed policy files
            for file_name, doc in policy_docs_by_name.items():
                if file_name not in seen_files and doc.is_active:
                    doc.is_active = False
                    doc.status = "inactive"
                    doc.processed_at = now
                    deactivated += 1

            session.commit()

            # Rebuild BM25 strictly from active DB chunks
            active_rows = _load_active_policy_chunks_from_db(session)
            _rebuild_bm25_from_chunks(active_rows)
            _last_snapshot = snapshot

            if added or updated or deactivated:
                logger.info(
                    "Policy sync complete: added=%d updated=%d deactivated=%d unchanged=%d total_chunks=%d",
                    added,
                    updated,
                    deactivated,
                    unchanged,
                    len(active_rows),
                )

            return {
                "changed": bool(added or updated or deactivated),
                "added": added,
                "updated": updated,
                "deactivated": deactivated,
                "unchanged": unchanged,
                "total_chunks": len(active_rows),
            }
        except Exception:
            session.rollback()
            raise
        finally:
            if owns_session:
                session.close()


def search_policies(
    query: str,
    top_k: int = 3,
    db: Optional[Session] = None,
) -> List[Dict[str, Any]]:
    """Auto-sync changed policy files to DB, then run BM25 over stored chunks."""
    with _sync_lock:
        sync_policies_to_db(db=db, force=False)
        bm25 = _bm25_index
        chunks = _bm25_chunks

    if bm25 is None or not chunks:
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []

    scores = bm25.get_scores(q_tokens)
    q_token_set = set(q_tokens)
    scored: List[Tuple[float, int]] = []
    for idx in range(len(chunks)):
        score = float(scores[idx])
        if score <= 0.0:
            # BM25Okapi IDF can be <= 0 when the corpus has very few chunks (e.g. 1-2 docs).
            # Fall back to positive token-overlap score so matching docs are still returned.
            c = chunks[idx]
            c_tokens = set(_tokenize(f"{c['document_title']} {c['section']} {c['text']}"))
            overlap = len(q_token_set & c_tokens)
            if overlap > 0 and len(chunks) <= 3:
                score = float(overlap) / max(1, len(q_token_set))
        if score > 0.0:
            scored.append((score, idx))

    scored.sort(key=lambda item: item[0], reverse=True)
    results: List[Dict[str, Any]] = []
    for score, idx in scored[:top_k]:
        chunk = chunks[idx]
        excerpt = re.sub(r"\s+", " ", chunk["text"]).strip()
        if len(excerpt) > 320:
            excerpt = excerpt[:317].rstrip() + "..."
        results.append(
            {
                "chunk_id": chunk["chunk_id"],
                "document_id": chunk["document_id"],
                "document_title": chunk["document_title"],
                "section": chunk["section"],
                "page": chunk["page"],
                "excerpt": excerpt,
                "score": round(score, 4),
            }
        )
    return results
