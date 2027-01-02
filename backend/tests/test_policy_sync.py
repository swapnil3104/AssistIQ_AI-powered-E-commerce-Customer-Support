"""Tests for backend/policies auto-sync into documents & document_chunks and live search updates."""

from pathlib import Path
import sys
import tempfile

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.db import Base
from app.models.Document import Document, DocumentChunk
from app.services import policy_sync


def _make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def test_real_backend_policies_folder_exists_and_syncs_to_db():
    db = _make_session()
    orig_dir = settings.policies_dir
    try:
        settings.policies_dir = "./policies"
        summary = policy_sync.sync_policies_to_db(db=db, force=True)
        assert summary["added"] >= 8
        assert summary["total_chunks"] > 0

        docs = db.query(Document).filter(Document.is_active.is_(True)).all()
        chunks = db.query(DocumentChunk).all()
        assert len(docs) == summary["added"]
        assert len(chunks) == summary["total_chunks"]

        hits = policy_sync.search_policies("refund and return policy", top_k=3, db=db)
        assert len(hits) >= 1
        assert any("Returns_and_Refunds_Policy.md" in h["document_title"] for h in hits)
    finally:
        settings.policies_dir = orig_dir
        db.close()


def test_auto_sync_detects_add_edit_and_delete(tmp_path):
    db = _make_session()
    orig_dir = settings.policies_dir
    try:
        settings.policies_dir = str(tmp_path)

        # 1. Add initial policy
        policy_file = tmp_path / "Custom_Refund_Policy.md"
        policy_file.write_text(
            "# Custom Refund Policy\n\n## Refund Window\n\nStandard refunds are processed within 3 business days.\n",
            encoding="utf-8",
        )
        s1 = policy_sync.sync_policies_to_db(db=db, force=True)
        assert s1["added"] == 1
        hits1 = policy_sync.search_policies("refund window business days", top_k=2, db=db)
        assert hits1 and "3 business days" in hits1[0]["excerpt"]

        # 2. Modify policy file on disk -> DB & search automatically update without force=True
        policy_file.write_text(
            "# Custom Refund Policy\n\n## Refund Window\n\nInstant lightning refunds are completed within 15 minutes for all orders.\n",
            encoding="utf-8",
        )
        # Ensure mtime differs reliably on fast filesystems
        import os, time
        new_mtime = time.time() + 5
        os.utime(policy_file, (new_mtime, new_mtime))

        hits2 = policy_sync.search_policies("instant lightning refunds minutes", top_k=2, db=db)
        assert hits2 and "15 minutes" in hits2[0]["excerpt"]

        doc = db.query(Document).filter(Document.file_name == "Custom_Refund_Policy.md").first()
        assert doc is not None
        assert doc.version == "1.1"
        assert doc.is_active is True

        # 3. Delete policy file -> marked inactive and no longer returned
        policy_file.unlink()
        hits3 = policy_sync.search_policies("instant lightning refunds minutes", top_k=2, db=db)
        assert hits3 == []

        db.refresh(doc)
        assert doc.is_active is False
        assert doc.status == "inactive"
    finally:
        settings.policies_dir = orig_dir
        db.close()
