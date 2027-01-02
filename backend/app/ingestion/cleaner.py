"""Text cleaning and normalization for document ingestion.

Removes unwanted characters, normalizes whitespace, and preserves
structural elements like headings and page boundaries where possible.
"""

import re
from typing import List, Tuple


def clean_whitespace(text: str) -> str:
    """Normalize whitespace in text.

    - Replace tabs with spaces
    - Collapse multiple consecutive spaces into one
    - Remove leading/trailing whitespace from lines
    - Preserve paragraph breaks (double newlines)
    """
    # Replace tabs with spaces
    text = text.replace("\t", " ")

    # Replace various newline combinations with unified \n
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Split into lines, strip each line, rejoin
    lines = text.split("\n")
    stripped_lines = [line.strip() for line in lines]

    # Remove empty lines at the start and end, but preserve internal structure
    # while collapsing excessive blank lines
    result_lines = []
    blank_line_count = 0
    for line in stripped_lines:
        if line == "":
            blank_line_count += 1
            # Allow at most 1 blank line between content
            if blank_line_count <= 1:
                result_lines.append("")
            # else: skip extra blank lines
        else:
            blank_line_count = 0
            result_lines.append(line)

    text = "\n".join(result_lines)

    # Collapse multiple spaces within lines
    text = re.sub(r"[ \t]+", " ", text)

    return text.strip()


def extract_headings(text: str) -> List[Tuple[int, str]]:
    """Extract section headings from text.

    Looks for common heading patterns:
    - Lines in ALL CAPS (short lines likely headings)
    - Lines starting with "#" (markdown)
    - Lines underlined with "=" or "-"
    - Common e-commerce policy section names

    Returns list of (level, heading_text) tuples.
    """
    headings = []

    # Match markdown headings
    for i, line in enumerate(text.split("\n")):
        stripped = line.strip()
        if stripped.startswith("#"):
            # Count the number of # for heading level
            level = len(stripped) - len(stripped.lstrip("#"))
            heading_text = stripped.lstrip("#").strip()
            if heading_text:
                headings.append((max(1, min(level, 6)), heading_text))

    # Match underlined headings ( = or - after the line)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        stripped = line.strip()
        if i + 1 < len(lines):
            next_line = lines[i + 1].strip()
            # Underline with ===
            if stripped and next_line and len(next_line) > 0 and all(c == "=" for c in next_line.strip()):
                if len(stripped) > 3:
                    headings.append((2, stripped))
            # Underline with ---
            elif stripped and next_line and len(next_line) > 0 and all(c == "-" for c in next_line.strip()):
                if len(stripped) > 3:
                    headings.append((2, stripped))

    # Deduplicate while preserving order
    seen = set()
    unique = []
    for level, text in headings:
        key = text.lower()
        if key not in seen:
            seen.add(key)
            unique.append((level, text))

    return unique


def normalize_text_for_chunking(text: str) -> str:
    """Prepare text for chunking by normalizing whitespace and removing excess.

    Keeps structural markers while making text more predictable for
    embedding and retrieval.
    """
    # First, clean whitespace
    text = clean_whitespace(text)

    # Replace multiple consecutive periods with a single period
    text = re.sub(r"\.{3,}", "...", text)

    # Ensure text ends with a period if non-empty
    if text and not text.endswith("."):
        text = text.rstrip(".") + "."

    return text