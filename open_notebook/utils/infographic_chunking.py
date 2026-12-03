"""Deterministic source chunking helpers for the Infographic pipeline.

This module is intentionally provider-agnostic. It does not call an LLM,
modify source records, or discard source text. Every chunk retains its source
identity, title, location, sequence, and character offsets.
"""

from __future__ import annotations

import re
from typing import Any


DEFAULT_CHUNK_CHARS = 12_000
DEFAULT_OVERLAP_CHARS = 800


def _split_paragraphs(text: str) -> list[str]:
    """Split text on paragraph boundaries while preserving readable content."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = re.split(r"\n[ \t]*\n+", normalized)
    return [part.strip() for part in parts if part.strip()]


def _split_oversized_paragraph(
    paragraph: str,
    *,
    max_chars: int,
    overlap_chars: int,
) -> list[tuple[str, int, int]]:
    """Split a long paragraph near sentence/word boundaries."""
    results: list[tuple[str, int, int]] = []
    start = 0
    length = len(paragraph)

    while start < length:
        hard_end = min(start + max_chars, length)
        end = hard_end

        if hard_end < length:
            floor = start + max(1, int(max_chars * 0.65))
            candidates = [
                paragraph.rfind(". ", floor, hard_end),
                paragraph.rfind("? ", floor, hard_end),
                paragraph.rfind("! ", floor, hard_end),
                paragraph.rfind("; ", floor, hard_end),
                paragraph.rfind(" ", floor, hard_end),
            ]
            boundary = max(candidates)
            if boundary > start:
                end = boundary + (1 if paragraph[boundary] == " " else 2)

        piece = paragraph[start:end].strip()
        if piece:
            left_trim = len(paragraph[start:end]) - len(paragraph[start:end].lstrip())
            actual_start = start + left_trim
            actual_end = actual_start + len(piece)
            results.append((piece, actual_start, actual_end))

        if end >= length:
            break
        next_start = max(start + 1, end - overlap_chars)
        # Avoid beginning the next chunk in the middle of a word.
        while next_start < end and paragraph[next_start].isalnum():
            next_start += 1
        start = next_start

    return results


def chunk_source_item(
    source: dict[str, Any],
    *,
    max_chars: int = DEFAULT_CHUNK_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[dict[str, Any]]:
    """Convert one source item into ordered, traceable chunks.

    The function preserves all source text. Paragraphs are packed together
    until max_chars is reached; oversized paragraphs are split with overlap.
    Character offsets refer to the original source content.
    """
    if max_chars < 500:
        raise ValueError("max_chars must be at least 500")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be >= 0 and smaller than max_chars")

    content = str(source.get("content") or "")
    if not content.strip():
        return []

    source_id = str(source.get("source_id") or source.get("id") or "")
    if not source_id:
        raise ValueError("Every source must include source_id or id")

    title = str(source.get("title") or source_id)
    base_location = str(source.get("location") or "full_text")
    paragraphs = _split_paragraphs(content)

    # Map normalized paragraph strings back to source offsets in order.
    paragraph_records: list[tuple[str, int, int]] = []
    cursor = 0
    for paragraph in paragraphs:
        found = content.find(paragraph, cursor)
        if found < 0:
            found = cursor
        end = found + len(paragraph)
        paragraph_records.append((paragraph, found, end))
        cursor = end

    raw_chunks: list[dict[str, Any]] = []
    current_parts: list[str] = []
    current_start: int | None = None
    current_end: int | None = None

    def flush() -> None:
        nonlocal current_parts, current_start, current_end
        if current_parts and current_start is not None and current_end is not None:
            raw_chunks.append({
                "content": "\n\n".join(current_parts),
                "start_char": current_start,
                "end_char": current_end,
            })
        current_parts = []
        current_start = None
        current_end = None

    for paragraph, p_start, p_end in paragraph_records:
        if len(paragraph) > max_chars:
            flush()
            for piece, local_start, local_end in _split_oversized_paragraph(
                paragraph, max_chars=max_chars, overlap_chars=overlap_chars
            ):
                raw_chunks.append({
                    "content": piece,
                    "start_char": p_start + local_start,
                    "end_char": p_start + local_end,
                })
            continue

        proposed_length = sum(len(part) for part in current_parts) + len(paragraph)
        proposed_length += max(0, len(current_parts)) * 2
        if current_parts and proposed_length > max_chars:
            flush()

        if current_start is None:
            current_start = p_start
        current_end = p_end
        current_parts.append(paragraph)

    flush()

    total = len(raw_chunks)
    return [
        {
            "chunk_id": f"{source_id}:chunk:{index + 1:04d}",
            "source_id": source_id,
            "source_title": title,
            "source_location": base_location,
            "chunk_index": index + 1,
            "chunk_total": total,
            "start_char": chunk["start_char"],
            "end_char": chunk["end_char"],
            "content": chunk["content"],
        }
        for index, chunk in enumerate(raw_chunks)
    ]


def chunk_source_items(
    source_items: list[dict[str, Any]],
    *,
    max_chars: int = DEFAULT_CHUNK_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[dict[str, Any]]:
    """Chunk multiple sources without mixing source identities."""
    chunks: list[dict[str, Any]] = []
    for source in source_items:
        chunks.extend(
            chunk_source_item(
                source,
                max_chars=max_chars,
                overlap_chars=overlap_chars,
            )
        )
    return chunks


def build_chunk_manifest(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Return deterministic counts useful for generation planning and QA."""
    source_ids = sorted({str(chunk["source_id"]) for chunk in chunks})
    return {
        "source_count": len(source_ids),
        "chunk_count": len(chunks),
        "source_ids": source_ids,
        "chunks_per_source": {
            source_id: sum(1 for chunk in chunks if chunk["source_id"] == source_id)
            for source_id in source_ids
        },
        "total_characters": sum(len(str(chunk.get("content") or "")) for chunk in chunks),
    }
