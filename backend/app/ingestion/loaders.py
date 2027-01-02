"""Document loaders for various file types.

Supported formats: PDF, DOCX, TXT, Markdown (.md).
Each loader extracts raw text and preserves metadata where possible.
"""

import os
import mimetypes
from pathlib import Path
from typing import Optional, Tuple

from pdfminer.high_level import extract_text as pdf_extract_text
import docx


class UploadValidationError(Exception):
    """Raised when an uploaded file fails validation."""

    def __init__(self, detail: str, code: str = "validation_error"):
        self.detail = detail
        self.code = code
        super().__init__(self.detail)


ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain", "text/x-markdown"},
}


def validate_file(
    file_path: str,
    allowed_extensions: tuple = (".pdf", ".docx", ".txt", ".md"),
    max_size_bytes: int = 10 * 1024 * 1024,  # 10MB default
    allowed_dir: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """Validate an uploaded file's path safety, extension, MIME type, and size.

    Returns (is_valid, error_detail). If valid, error_detail is None.
    """
    path = Path(file_path).resolve()

    # Optional path traversal confinement when an allowed upload directory is provided
    if allowed_dir is not None:
        base_dir = Path(allowed_dir).resolve()
        if not path.is_relative_to(base_dir):
            return False, "File path is outside the allowed upload directory"

    if not path.is_file():
        return False, "File does not exist or is not a regular file"

    # Check extension
    ext = path.suffix.lower()
    if ext not in allowed_extensions:
        return (
            False,
            f"Unsupported file extension: {ext}. Allowed: {', '.join(allowed_extensions)}",
        )

    # Check guessed MIME type consistency when detectable
    mime_type, _ = mimetypes.guess_type(str(path))
    allowed_mimes = ALLOWED_MIME_TYPES.get(ext)
    if mime_type and allowed_mimes and mime_type not in allowed_mimes:
        return False, f"Unexpected MIME type '{mime_type}' for extension '{ext}'"

    # Check size
    size_bytes = path.stat().st_size
    if size_bytes > max_size_bytes:
        return (
            False,
            f"File size {size_bytes / 1024 / 1024:.1f}MB exceeds limit of {max_size_bytes / 1024 / 1024}MB",
        )

    if size_bytes == 0:
        return False, "File is empty"

    return True, None


class BaseLoader:
    """Base class for document loaders."""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.mime_type, _ = mimetypes.guess_type(file_path)

    def validate(self, allowed_extensions: tuple = None, max_size_bytes: int = 10 * 1024 * 1024) -> Tuple[bool, Optional[str]]:
        return validate_file(self.file_path, allowed_extensions, max_size_bytes)

    def load(self) -> Tuple[str, dict]:
        """Load and return (text, metadata). Must be implemented by subclasses."""
        raise NotImplementedError()


class PDFLoader(BaseLoader):
    """Loader for PDF files using pdfminer."""

    def load(self) -> Tuple[str, dict]:
        try:
            text = pdf_extract_text(self.file_path)
        except Exception as e:
            raise UploadValidationError(f"Failed to parse PDF: {e}")

        metadata = {
            "file_path": self.file_path,
            "mime_type": self.mime_type,
            "file_name": os.path.basename(self.file_path),
            "file_size": os.path.getsize(self.file_path),
            "loader": "pdfminer",
        }
        return text, metadata


class DOCXLoader(BaseLoader):
    """Loader for DOCX files using python-docx."""

    def load(self) -> Tuple[str, dict]:
        try:
            doc = docx.Document(self.file_path)
            text = "\n".join([para.text for para in doc.paragraphs])
        except Exception as e:
            raise UploadValidationError(f"Failed to parse DOCX: {e}")

        metadata = {
            "file_path": self.file_path,
            "mime_type": self.mime_type,
            "file_name": os.path.basename(self.file_path),
            "file_size": os.path.getsize(self.file_path),
            "loader": "python-docx",
            "paragraph_count": len(doc.paragraphs),
        }
        return text, metadata


class TXTLoader(BaseLoader):
    """Loader for plain text files."""

    def load(self) -> Tuple[str, dict]:
        try:
            with open(self.file_path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except Exception as e:
            raise UploadValidationError(f"Failed to read TXT file: {e}")

        metadata = {
            "file_path": self.file_path,
            "mime_type": self.mime_type,
            "file_name": os.path.basename(self.file_path),
            "file_size": os.path.getsize(self.file_path),
            "loader": "txt",
        }
        return text, metadata


class MarkdownLoader(BaseLoader):
    """Loader for Markdown files."""

    def load(self) -> Tuple[str, dict]:
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                text = f.read()
        except Exception as e:
            raise UploadValidationError(f"Failed to read Markdown file: {e}")

        # Basic markdown preservation - just extract text for now
        metadata = {
            "file_path": self.file_path,
            "mime_type": self.mime_type,
            "file_name": os.path.basename(self.file_path),
            "file_size": os.path.getsize(self.file_path),
            "loader": "markdown",
        }
        return text, metadata


# Loader registry
LOADER_MAP = {
    ".pdf": PDFLoader,
    ".docx": DOCXLoader,
    ".txt": TXTLoader,
    ".md": MarkdownLoader,
}


def get_loader(file_path: str) -> BaseLoader:
    """Get the appropriate loader for a file based on its extension."""
    ext = Path(file_path).suffix.lower()
    loader_class = LOADER_MAP.get(ext)
    if loader_class is None:
        raise UploadValidationError(f"No loader for extension: {ext}")
    return loader_class(file_path)


def load_document(file_path: str) -> Tuple[str, dict]:
    """Convenience function: validate and load a document in one step."""
    is_valid, error = validate_file(file_path)
    if not is_valid:
        raise UploadValidationError(error)
    loader = get_loader(file_path)
    return loader.load()