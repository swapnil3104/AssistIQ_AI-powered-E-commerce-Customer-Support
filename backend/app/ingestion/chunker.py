"""Document chunker for splitting text into overlapping chunks.

Implements configurable chunk size and overlap, deterministic chunk IDs,
and structure-aware splitting that preserves headings when possible.
"""

from typing import List, Dict, Any, Optional


class ChunkingConfig:
    """Configuration for document chunking."""

    def __init__(
        self,
        chunk_size: int = 500,  # tokens approximately
        chunk_overlap: int = 80,  # overlap between chunks
        min_chunk_size: int = 100,
        preserve_headings: bool = True,
        max_chunks_per_document: Optional[int] = None,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.preserve_headings = preserve_headings
        self.max_chunks_per_document = max_chunks_per_document


def generate_chunk_id(document_id: int, chunk_index: int, section: Optional[str] = None) -> str:
    """Generate a deterministic chunk ID.

    Format: doc_{document_id}_chunk_{chunk_index:03d}[_{section}]_
    """
    if section:
        return f"doc_{document_id}_chunk_{chunk_index:03d}_{section}"
    return f"doc_{document_id}_chunk_{chunk_index:03d}"


def chunk_text(
    text: str,
    config: ChunkingConfig,
    document_id: int = 0,
    section: Optional[str] = None,
    heading_hierarchy: Optional[List[tuple]] = None,
) -> List[Dict[str, Any]]:
    """Split text into overlapping chunks.

    Args:
        text: The full text to chunk
        config: ChunkingConfig with size and overlap settings
        document_id: Identifier for the source document
        section: Optional section name within the document
        heading_hierarchy: List of (level, heading_text) for structure-aware chunking

    Returns:
        List of chunk dictionaries with keys: chunk_id, chunk_index, section, text, token_count
    """
    # If we have heading hierarchy and want to preserve it, use structure-aware chunking
    if config.preserve_headings and heading_hierarchy:
        return _chunk_with_headings(text, config, document_id, section, heading_hierarchy)

    # Otherwise, use simple sliding window chunking
    return _chunk_sliding_window(text, config, document_id, section)


def _chunk_sliding_window(
    text: str,
    config: ChunkingConfig,
    document_id: int,
    section: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Split text using a simple sliding window approach."""

    # Approximate token count: roughly 1 token per 4 characters for English
    # This is a rough estimate; real tokenizers would give different counts
    approx_chars_per_token = 4
    target_chunk_chars = config.chunk_size * approx_chars_per_token
    overlap_chars = config.chunk_overlap * approx_chars_per_token

    if not text.strip():
        return []

    chunks = []
    chunk_index = 0
    start = 0

    while start < len(text):
        # End position for this chunk
        end = start + target_chunk_chars

        # If we're at the end, take the remainder
        if end > len(text):
            chunk_text = text[start:].strip()
            if chunk_text:
                chunk_index += 1
                chunk_id = generate_chunk_id(document_id, chunk_index, section)
                char_count = len(chunk_text)
                # Estimate token count
                token_count = max(1, int(char_count / approx_chars_per_token))
                chunks.append({
                    "chunk_id": chunk_id,
                    "chunk_index": chunk_index,
                    "section": section or "",
                    "text": chunk_text,
                    "token_count": token_count,
                    "char_count": char_count,
                })
            break

        chunk_text = text[start:end].strip()

        if not chunk_text:
            start += 1
            continue

        chunk_index += 1
        chunk_id = generate_chunk_id(document_id, chunk_index, section)
        char_count = len(chunk_text)
        token_count = max(config.min_chunk_size, int(char_count / approx_chars_per_token))

        # Enforce minimum chunk size
        if token_count < config.min_chunk_size and char_count < config.min_chunk_size * approx_chars_per_token:
            # Try to extend the chunk
            if end < len(text):
                # Look ahead for more content
                potential_end = end + config.chunk_overlap
                if potential_end < len(text):
                    chunk_text = text[start:potential_end].strip()
                    end = potential_end
                    char_count = len(chunk_text)
                    token_count = max(config.min_chunk_size, int(char_count / approx_chars_per_token))
                else:
                    # Not enough content, take what we have
                    pass
            else:
                # At end of text
                pass

        chunks.append({
            "chunk_id": chunk_id,
            "chunk_index": chunk_index,
            "section": section or "",
            "text": chunk_text,
            "token_count": token_count,
            "char_count": char_count,
        })

        # Move start position, accounting for overlap
        start = end - overlap_chars if end - overlap_chars > start else end

        # Safety: prevent infinite loop
        if chunk_index > 10000:
            break

    return chunks


def _chunk_with_headings(
    text: str,
    config: ChunkingConfig,
    document_id: int,
    section: Optional[str] = None,
    heading_hierarchy: Optional[List[tuple]] = None,
) -> List[Dict[str, Any]]:
    """Split text respecting document headings/structure.

    Chunks are aligned to heading boundaries when possible.
    """
    if not heading_hierarchy:
        return _chunk_sliding_window(text, config, document_id, section)

    # Build a map of heading positions
    headings = heading_hierarchy  # (level, heading_text)
    heading_positions = []
    current_pos = 0

    lines = text.split("\n")
    for i, line in enumerate(lines):
        stripped = line.strip()
        for level, heading_text in headings:
            if stripped.lower().startswith(heading_text.lower()):
                # This line is a heading
                heading_end = current_pos + len(line) + 1  # +1 for \n
                heading_positions.append({
                    "level": level,
                    "heading": heading_text,
                    "start": current_pos,
                    "end": heading_end,
                })
                current_pos = heading_end
                break

    # If no headings found, fall back to sliding window
    if not heading_positions:
        return _chunk_sliding_window(text, config, document_id, section)

    # Chunk between headings
    chunks = []
    if heading_positions:
        # Start from beginning
        chunk_index = 0
        pos = 0

        # Sort headings by position
        heading_positions.sort(key=lambda h: h["start"])

        for i, heading in enumerate(heading_positions):
            # End of this chunk is the start of the next heading (or end of text)
            if i + 1 < len(heading_positions):
                chunk_end = heading_positions[i + 1]["start"]
            else:
                chunk_end = len(text)

            # If there's enough content between current pos and next heading
            if chunk_end > pos:
                chunk_text = text[pos:chunk_end].strip()
                if chunk_text:
                    chunk_index += 1
                    chunk_id = generate_chunk_id(document_id, chunk_index, section or heading["heading"])
                    char_count = len(chunk_text)
                    approx_chars_per_token = 4
                    token_count = max(
                        config.min_chunk_size,
                        int(char_count / approx_chars_per_token),
                    )

                    chunks.append({
                        "chunk_id": chunk_id,
                        "chunk_index": chunk_index,
                        "section": section or heading["heading"],
                        "text": chunk_text,
                        "token_count": token_count,
                        "char_count": char_count,
                    })

            # Move pos past this heading to start next chunk after it
            # Add some space after heading
            pos = heading["end"] + 20  # 20 chars after heading

        # Handle remaining text after last heading
        if pos < len(text):
            chunk_index += 1
            chunk_id = generate_chunk_id(document_id, chunk_index, section)
            chunk_text = text[pos:].strip()
            if chunk_text:
                char_count = len(chunk_text)
                token_count = max(config.min_chunk_size, int(char_count / 4))
                chunks.append({
                    "chunk_id": chunk_id,
                    "chunk_index": chunk_index,
                    "section": section or "",
                    "text": chunk_text,
                    "token_count": token_count,
                    "char_count": char_count,
                })

    return chunks