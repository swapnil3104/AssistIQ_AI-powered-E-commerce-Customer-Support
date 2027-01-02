"""Golden dataset and corpus loader for repeatable RAG evaluation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

DATASETS_DIR = Path(__file__).resolve().parent / "datasets"
DEFAULT_THRESHOLDS_PATH = Path(__file__).resolve().parent / "thresholds.json"


class GoldenQuestion(BaseModel):
    id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    expected_document_ids: List[str] = Field(default_factory=list)
    expected_chunk_ids: List[str] = Field(default_factory=list)
    reference_answer: str = Field(..., min_length=1)
    should_abstain: bool = False


class GoldenDataset(BaseModel):
    version: str
    name: str
    description: str = ""
    corpus_name: str = "corpus_v1.json"
    questions: List[GoldenQuestion]
    checksum: str = ""


class CorpusChunk(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    category: str = ""
    section: str = ""
    page_number: Optional[int] = None
    text: str


class EvaluationCorpus(BaseModel):
    version: str
    name: str
    description: str = ""
    chunks: List[CorpusChunk]
    checksum: str = ""


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def list_datasets() -> List[dict]:
    """Return metadata for all versioned golden question datasets."""
    items: List[dict] = []
    if not DATASETS_DIR.exists():
        return items

    for path in sorted(DATASETS_DIR.glob("golden_*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        items.append(
            {
                "name": raw.get("name", path.stem),
                "version": raw.get("version", "unknown"),
                "description": raw.get("description", ""),
                "corpus_name": raw.get("corpus_name", "corpus_v1.json"),
                "question_count": len(raw.get("questions", [])),
                "checksum": _sha256_file(path),
            }
        )
    return items


def load_dataset(name: str = "golden_v1") -> GoldenDataset:
    """Load and validate a versioned golden dataset by name."""
    filename = name if name.endswith(".json") else f"{name}.json"
    path = (DATASETS_DIR / filename).resolve()
    if path.parent != DATASETS_DIR.resolve() or not path.exists():
        raise FileNotFoundError(f"Golden dataset not found: {name}")

    raw = json.loads(path.read_text(encoding="utf-8"))
    dataset = GoldenDataset.model_validate(raw)
    dataset.checksum = _sha256_file(path)
    return dataset


def load_corpus(corpus_name: str = "corpus_v1.json") -> EvaluationCorpus:
    """Load and validate an evaluation corpus JSON file."""
    filename = corpus_name if corpus_name.endswith(".json") else f"{corpus_name}.json"
    path = (DATASETS_DIR / filename).resolve()
    if path.parent != DATASETS_DIR.resolve() or not path.exists():
        raise FileNotFoundError(f"Evaluation corpus not found: {corpus_name}")

    raw = json.loads(path.read_text(encoding="utf-8"))
    corpus = EvaluationCorpus.model_validate(raw)
    corpus.checksum = _sha256_file(path)
    return corpus


def load_thresholds(path: Optional[Path | str] = None) -> dict:
    """Load CI regression thresholds JSON file."""
    target = Path(path) if path else DEFAULT_THRESHOLDS_PATH
    if not target.exists():
        raise FileNotFoundError(f"Thresholds file not found: {target}")
    return json.loads(target.read_text(encoding="utf-8"))
