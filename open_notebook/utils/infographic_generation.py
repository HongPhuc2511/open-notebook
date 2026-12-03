"""LLM-backed Infographic content generation pipeline.

The pipeline accepts a provider callable so it can use the same configured
model/provider adapter as the rest of Open Notebook without coupling the
domain layer to a particular vendor SDK.
"""

from __future__ import annotations

import json
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, Field, ValidationError
from open_notebook.utils.infographic_chunking import chunk_source_items, build_chunk_manifest



class InfographicPage(BaseModel):
    """A single page/slide in a generated infographic."""

    page_number: int = Field(ge=1)
    title: str
    subtitle: str = ""
    sections: list[dict[str, Any]] = Field(default_factory=list)
    visual_guidance: str = ""
    source_refs: list[dict[str, Any]] = Field(default_factory=list)


class InfographicDocument(BaseModel):
    """Structured, renderer-ready infographic document."""

    schema_version: str = "1.0"
    title: str
    summary: str = ""
    language: str = "vi"
    aspect_ratio: str = "landscape"
    style: str = "modern"
    pages: list[InfographicPage] = Field(min_length=1)
    coverage: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


ProviderCall = Callable[[str], Awaitable[str]]


SYSTEM_INSTRUCTIONS = """You are an expert information designer and infographic editor.
Transform the supplied source material into a structured, renderer-ready infographic.
Return ONLY valid JSON matching this schema:
{
  "schema_version":"1.0",
  "title":"string",
  "summary":"string",
  "language":"vi",
  "aspect_ratio":"landscape",
  "style":"modern",
  "pages":[{
    "page_number":1,
    "title":"string",
    "subtitle":"string",
    "sections":[{
      "id":"stable-id",
      "heading":"string",
      "body":"string",
      "bullets":["string"],
      "visual_type":"stat|process|timeline|comparison|quote|list|paragraph",
      "data":{},
      "source_refs":[{"source_id":"...","location":"...","excerpt":"..."}]
    }],
    "visual_guidance":"string",
    "source_refs":[{"source_id":"...","location":"...","excerpt":"..."}]
  }],
  "coverage":{"source_segments_total":0,"source_segments_used":[],"source_segments_omitted":[]},
  "warnings":[]
}
Rules:
- Preserve every material fact, number, condition, caveat, and conclusion from the source.
- Never invent facts, statistics, dates, quotes, sources, or citations.
- Split long material into additional pages instead of omitting content or making text tiny.
- Each factual section must carry source_refs pointing to the supplied source identifiers and locations.
- If a source has no stable location, cite its source_id and use location "unspecified".
- Distinguish direct source content from editorial headings or visual suggestions.
- Use concise wording without changing meaning.
- Include all source segments in coverage; if something cannot be represented, list it in source_segments_omitted and explain in warnings.
- Return JSON only. Do not wrap it in Markdown fences.
"""


def _source_manifest(source_items: list[dict[str, Any]]) -> str:
    return json.dumps(source_items, ensure_ascii=False, default=str)


def _extract_json(text: str) -> dict[str, Any]:
    """Extract the first complete JSON object, tolerating surrounding prose/fences."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Provider response was empty")

    decoder = json.JSONDecoder()
    raw = text.lstrip().replace("\ufeff", "")
    # Try each object boundary so a leading explanation or Markdown fence
    # does not prevent decoding. raw_decode correctly handles braces in strings.
    for index, char in enumerate(raw):
        if char != "{":
            continue
        try:
            value, _end = decoder.raw_decode(raw[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value

    raise ValueError("Provider response did not contain a valid JSON object")


def _normalize_document_shape(raw: dict[str, Any], fallback_title: str = "") -> dict[str, Any]:
    """Normalize document, page, and section-shaped provider JSON."""
    if isinstance(raw.get("pages"), list):
        normalized = dict(raw)
        normalized.setdefault("title", fallback_title or raw.get("document_title") or "Infographic")
        return normalized

    def _document(page: dict[str, Any], *, warning: str, document_title: str = "") -> dict[str, Any]:
        page = dict(page)
        page.setdefault("page_number", 1)
        page.setdefault(
            "title",
            page.get("page_title") or raw.get("page_title")
            or page.get("heading") or raw.get("heading")
            or "\u004e\u1ed9i dung ch\u00ednh",
        )
        return {
            "schema_version": raw.get("schema_version", "1.0"),
            "title": document_title or raw.get("document_title") or fallback_title or raw.get("title") or "Infographic",
            "summary": raw.get("summary", ""),
            "language": raw.get("language", "vi"),
            "aspect_ratio": raw.get("aspect_ratio", "landscape"),
            "style": raw.get("style", "modern"),
            "pages": [page],
            "coverage": raw.get("coverage", {}),
            "warnings": list(raw.get("warnings", [])) + [warning],
        }

    if isinstance(raw.get("sections"), list):
        return _document(
            raw,
            warning="Model returned a single page at the document root; normalized into pages[].",
            document_title=raw.get("document_title") or fallback_title or raw.get("title", ""),
        )

    if isinstance(raw.get("page"), dict):
        return _document(
            raw["page"],
            warning="Model returned a singular page object; normalized into pages[].",
            document_title=raw.get("document_title") or raw.get("title") or fallback_title,
        )

    # A section object has section-level fields but no document/page container.
    section_fields = {"heading", "body", "bullets", "visual_type", "data", "source_refs"}
    if section_fields.intersection(raw.keys()):
        section = dict(raw)
        page = {
            "page_number": 1,
            "title": raw.get("page_title") or raw.get("heading") or "\u004e\u1ed9i dung ch\u00ednh",
            "sections": [section],
            "visual_guidance": raw.get("visual_guidance", ""),
            "source_refs": raw.get("page_source_refs", [])
            if isinstance(raw.get("page_source_refs", []), list) else [],
        }
        return _document(
            page,
            warning="Model returned a single section object at the document root; normalized into pages[].",
            document_title=raw.get("document_title") or fallback_title or "Infographic",
        )

    if isinstance(raw.get("section"), dict):
        section = dict(raw["section"])
        page = {
            "page_number": 1,
            "title": raw.get("page_title") or section.get("heading") or "\u004e\u1ed9i dung ch\u00ednh",
            "sections": [section],
            "source_refs": [],
        }
        return _document(
            page,
            warning="Model returned a singular section object; normalized into pages[].",
            document_title=raw.get("document_title") or raw.get("title") or fallback_title,
        )

    return raw

def _validation_error(raw: dict[str, Any]) -> str | None:
    try:
        InfographicDocument.model_validate(raw)
        return None
    except ValidationError as exc:
        return str(exc)


def validate_coverage(
    document: InfographicDocument,
    source_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Check traceability and report missing source IDs/segments."""
    known_ids = {
        str(item.get("source_id") or item.get("id") or "")
        for item in source_items
    }
    known_ids.discard("")
    used_ids: set[str] = set()
    missing_refs: list[str] = []

    for page in document.pages:
        for ref in page.source_refs:
            source_id = str(ref.get("source_id") or "")
            if source_id:
                used_ids.add(source_id)
                if source_id not in known_ids:
                    missing_refs.append(source_id)
        for section in page.sections:
            for ref in section.get("source_refs", []):
                if not isinstance(ref, dict):
                    continue
                source_id = str(ref.get("source_id") or "")
                if source_id:
                    used_ids.add(source_id)
                    if source_id not in known_ids:
                        missing_refs.append(source_id)

    absent_sources = sorted(known_ids - used_ids)
    report = {
        "valid": not missing_refs and not absent_sources,
        "source_ids_total": len(known_ids),
        "source_ids_referenced": sorted(used_ids),
        "unknown_source_ids": sorted(set(missing_refs)),
        "unreferenced_source_ids": absent_sources,
        "page_count": len(document.pages),
        "section_count": sum(len(page.sections) for page in document.pages),
    }
    return report


async def _repair_structured_response(
    *,
    provider_call: ProviderCall,
    original_response: str,
    error_message: str,
) -> str:
    """Ask the configured model to repair formatting/schema without rewriting content."""
    repair_prompt = f"""You are a strict JSON repair function.

The previous response was not valid for the required Infographic JSON schema.
Repair ONLY the JSON syntax and schema shape. Preserve all original information,
numbers, wording, facts, caveats, page content, and source references.
Do not summarize, omit, invent, or add facts.
Return ONLY one complete valid JSON object. Do not use Markdown fences or commentary.

Validation error:
{error_message}

Required schema:
{SYSTEM_INSTRUCTIONS}

Previous response to repair:
{original_response}
"""
    return await provider_call(repair_prompt)






def _page_chunk_references(pages):
    """Collect explicit chunk IDs echoed in source reference locations."""
    found = set()
    for page in pages:
        page_data = page.model_dump(mode="python") if hasattr(page, "model_dump") else dict(page)
        refs = list(page_data.get("source_refs", []))
        for section in page_data.get("sections", []):
            if isinstance(section, dict):
                refs.extend(section.get("source_refs", []) or [])
        for ref in refs:
            if not isinstance(ref, dict):
                continue
            location = str(ref.get("location") or "")
            chunk_id = str(ref.get("chunk_id") or "")
            if chunk_id:
                found.add(chunk_id)
            if "chunk_id=" in location:
                marker = location.split("chunk_id=", 1)[1].split("|", 1)[0].split(";", 1)[0].strip()
                if marker:
                    found.add(marker)
    return found


def _find_uncovered_chunk_ids(pages, chunks):
    known = {str(chunk["chunk_id"]) for chunk in chunks}
    return sorted(known - _page_chunk_references(pages))


async def _generate_one_chunk_with_repair(*, provider_call, title, chunk, config,
                                          instructions, page_plan, recovery=False):
    source = {
        "source_id": chunk["source_id"],
        "title": chunk["source_title"],
        "location": (
            f'{chunk["source_location"]}|chunk_id={chunk["chunk_id"]}|'
            f'chars-{chunk["start_char"]}-{chunk["end_char"]}'
        ),
        "chunk_id": chunk["chunk_id"],
        "chunk_index": chunk["chunk_index"],
        "chunk_total": chunk["chunk_total"],
        "content": chunk["content"],
    }
    payload = {
        "title": title,
        "language": config.get("language", "vi"),
        "aspect_ratio": config.get("aspectRatio", "landscape"),
        "style": config.get("style", "modern"),
        "detail": config.get("detail", "standard"),
        "layout": config.get("layout", "auto"),
        "preserve_all_content": config.get("preserveAllContent", True),
        "additional_instructions": instructions,
        "chunk_context": {
            "chunk_id": chunk["chunk_id"],
            "chunk_index": chunk["chunk_index"],
            "chunk_total": chunk["chunk_total"],
            "instruction": (
                "Create content only from this chunk. Every factual section must cite "
                "the supplied source_id and copy the complete supplied location string "
                "verbatim, including chunk_id=... ."
            ),
        },
        "global_page_plan": page_plan,
        "instruction": (
            "Use the global page plan for document-wide structure. Generate content "
            "only from this supplied chunk. Do not fabricate details from other chunks. "
            "For every factual section, preserve the source_id and exact location string "
            "including its chunk_id marker."
        ),
        "coverage_recovery": bool(recovery),
        "sources": [source],
    }
    prompt = SYSTEM_INSTRUCTIONS + "\n\nSOURCE CHUNK AND GENERATION SETTINGS:\n" + _source_manifest(payload)
    if recovery:
        prompt += (
            "\n\nCOVERAGE RECOVERY: The previous assembled document did not contain "
            "a traceable reference to this chunk. Produce only the missing factual "
            "content from this chunk, with exact source_id and location including "
            "chunk_id. Do not repeat generic material."
        )
    response_text = await provider_call(prompt)
    try:
        raw = _normalize_document_shape(_extract_json(response_text), title)
        partial = InfographicDocument.model_validate(raw)
    except (ValueError, json.JSONDecodeError, ValidationError) as first_error:
        repaired = await _repair_structured_response(
            provider_call=provider_call,
            original_response=response_text,
            error_message=str(first_error),
        )
        try:
            raw = _normalize_document_shape(_extract_json(repaired), title)
            partial = InfographicDocument.model_validate(raw)
        except (ValueError, json.JSONDecodeError, ValidationError) as repair_error:
            raise ValueError(
                f'Chunk {chunk["chunk_index"]}/{chunk["chunk_total"]} invalid after repair: {repair_error}'
            ) from repair_error
    return partial.pages


def validate_chunk_coverage(pages, chunks):
    """Validate chunk-level traceability, not merely source-ID presence."""
    known = {str(chunk["chunk_id"]) for chunk in chunks}
    referenced = _page_chunk_references(pages)
    missing = sorted(known - referenced)
    unknown = sorted(referenced - known)
    return {
        "valid": not missing and not unknown,
        "chunk_ids_total": len(known),
        "chunk_ids_referenced": sorted(referenced & known),
        "unreferenced_chunk_ids": missing,
        "unknown_chunk_ids": unknown,
    }

async def _build_global_page_plan(*, provider_call, title, chunks, config, instructions):
    # Deterministic fallback prevents planner formatting errors from blocking generation.
    compact_chunks = [
        {"chunk_id": c["chunk_id"], "source_id": c["source_id"],
         "source_title": c["source_title"], "chunk_index": c["chunk_index"],
         "chunk_total": c["chunk_total"], "excerpt": str(c["content"])[:700]}
        for c in chunks
    ]
    prompt = (
        "You are an information architect planning a multi-page infographic. "
        "Return ONLY JSON: "
        '{"document_summary":"string","pages":[{"page_number":1,"title":"string",'
        '"purpose":"string","chunk_ids":["..."],"key_points":["..."]}]}. '
        "Every chunk_id must be assigned to at least one page. Group related chunks. "
        "Do not invent facts. This is an outline, not final infographic content. "
        "Additional instructions: " + str(instructions or "")
        + "\nTitle: " + str(title)
        + "\nSettings: " + json.dumps({
            "language": config.get("language", "vi"),
            "style": config.get("style", "modern"),
            "layout": config.get("layout", "auto"),
        }, ensure_ascii=False)
        + "\nChunks:\n" + json.dumps(compact_chunks, ensure_ascii=False)
    )

    known = {str(c["chunk_id"]) for c in chunks}
    warnings = []
    try:
        plan = _extract_json(await provider_call(prompt))
    except Exception as exc:
        plan = {}
        warnings.append("Planner parse/call failed; deterministic fallback used: " + str(exc)[:300])

    pages = plan.get("pages") if isinstance(plan, dict) else None
    if not isinstance(pages, list) or not pages:
        if isinstance(plan, dict):
            for key in ("page_plan", "outline", "slides"):
                candidate = plan.get(key)
                if isinstance(candidate, list) and candidate:
                    pages = candidate
                    warnings.append("Planner alternate wrapper used: " + key)
                    break
            if not pages and isinstance(plan.get("page"), dict):
                pages = [plan["page"]]
                warnings.append("Planner singular page wrapper normalized.")
        if not isinstance(pages, list) or not pages:
            pages = []
            warnings.append("PLANNER_V9_DETERMINISTIC_FALLBACK")

    normalized = []
    assigned = set()
    for index, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            continue
        raw_ids = page.get("chunk_ids", [])
        if not isinstance(raw_ids, list):
            raw_ids = []
        ids = [str(value) for value in raw_ids if str(value) in known]
        assigned.update(ids)
        normalized.append({
            **page,
            "page_number": page.get("page_number") or index,
            "title": str(page.get("title") or page.get("heading") or f"Trang {index}"),
            "purpose": str(page.get("purpose") or page.get("description") or ""),
            "chunk_ids": ids,
            "key_points": page.get("key_points") if isinstance(page.get("key_points"), list) else [],
        })

    # Add a page for every chunk omitted by the model (or all chunks on empty output).
    for chunk in chunks:
        chunk_id = str(chunk["chunk_id"])
        if chunk_id not in assigned:
            normalized.append({
                "page_number": len(normalized) + 1,
                "title": str(chunk.get("source_title") or title or f"Trang {len(normalized)+1}"),
                "purpose": "Nội dung được phân trang tự động từ nguồn đã chọn.",
                "chunk_ids": [chunk_id],
                "key_points": [str(chunk.get("content") or "")[:240]],
            })
            assigned.add(chunk_id)

    if not normalized:
        raise ValueError("Global page planner could not produce a plan: no source chunks were supplied.")
    for index, page in enumerate(normalized, 1):
        page["page_number"] = index

    return {
        "document_summary": str(plan.get("document_summary") or plan.get("summary") or "") if isinstance(plan, dict) else "",
        "pages": normalized,
        "chunk_ids_total": len(known),
        "chunk_ids_assigned": len(assigned),
        "warnings": warnings,
    }

def _deduplicate_assembled_pages(pages):
    import re
    seen, cleaned, removed = {}, [], 0
    for page in pages:
        data = page.model_dump(mode="python") if hasattr(page, "model_dump") else dict(page)
        sections = []
        for section in data.get("sections", []):
            heading = re.sub(r"\s+", " ", str(section.get("heading") or "")).strip().casefold()
            body = re.sub(r"\s+", " ", str(section.get("body") or "")).strip().casefold()
            bullets = tuple(re.sub(r"\s+", " ", str(x)).strip().casefold()
                            for x in section.get("bullets", []))
            fingerprint = (heading, body, bullets)
            if fingerprint in seen:
                refs = seen[fingerprint].setdefault("source_refs", [])
                for ref in section.get("source_refs", []):
                    if ref not in refs:
                        refs.append(ref)
                removed += 1
                continue
            copied = dict(section)
            copied["source_refs"] = list(section.get("source_refs", []))
            seen[fingerprint] = copied
            sections.append(copied)
        data["sections"] = sections
        cleaned.append(InfographicPage.model_validate(data))
    return cleaned, removed

async def _generate_chunked_pages(*, provider_call, title, source_items, config, instructions):
    """Generate bounded source chunks sequentially and assemble pages in order."""
    chunk_size = int(config.get("chunkChars", 18000))
    overlap = int(config.get("chunkOverlapChars", 700))
    limit = int(config.get("maxChunks", 48))
    chunks = chunk_source_items(source_items, max_chars=chunk_size, overlap_chars=overlap)
    if not chunks:
        raise ValueError("No non-empty source chunks were produced.")
    manifest = build_chunk_manifest(chunks)
    if len(chunks) > limit:
        raise ValueError(f"Input produced {len(chunks)} chunks, exceeding maxChunks={limit}. Increase the limit deliberately or reduce selected sources; no content was discarded.")
    page_plan = await _build_global_page_plan(
        provider_call=provider_call, title=title, chunks=chunks,
        config=config, instructions=instructions,
    )
    pages, chunk_results = [], []
    recovery_attempts = []
    max_recovery_attempts = max(0, min(int(config.get("coverageRecoveryAttempts", 1)), 2))
    for chunk in chunks:
        generated_pages = await _generate_one_chunk_with_repair(
            provider_call=provider_call, title=title, chunk=chunk, config=config,
            instructions=instructions, page_plan=page_plan, recovery=False,
        )
        before_count = len(pages)
        for page in generated_pages:
            data = page.model_dump(mode="python")
            data["page_number"] = len(pages) + 1
            pages.append(InfographicPage.model_validate(data))
        chunk_results.append({
            "chunk_id": chunk["chunk_id"], "source_id": chunk["source_id"],
            "chunk_index": chunk["chunk_index"], "pages_generated": len(generated_pages),
        })
        if chunk["chunk_id"] not in _page_chunk_references(pages[before_count:]):
            recovered = False
            for attempt in range(1, max_recovery_attempts + 1):
                recovery_pages = await _generate_one_chunk_with_repair(
                    provider_call=provider_call, title=title, chunk=chunk, config=config,
                    instructions=instructions, page_plan=page_plan, recovery=True,
                )
                recovery_refs = _page_chunk_references(recovery_pages)
                recovery_attempts.append({
                    "chunk_id": chunk["chunk_id"], "attempt": attempt,
                    "traceable": chunk["chunk_id"] in recovery_refs,
                })
                if chunk["chunk_id"] in recovery_refs:
                    for page in recovery_pages:
                        data = page.model_dump(mode="python")
                        data["page_number"] = len(pages) + 1
                        pages.append(InfographicPage.model_validate(data))
                    recovered = True
                    break
            if not recovered:
                recovery_attempts.append({
                    "chunk_id": chunk["chunk_id"], "attempt": 0,
                    "traceable": False, "status": "unresolved",
                })
    pages, duplicate_sections_removed = _deduplicate_assembled_pages(pages)
    for index, page in enumerate(pages, start=1):
        data = page.model_dump(mode="python")
        data["page_number"] = index
        pages[index - 1] = InfographicPage.model_validate(data)
    return pages, {
        "chunking": manifest,
        "chunk_ids": [{"chunk_id": c["chunk_id"]} for c in chunks],
        "chunk_results": chunk_results,
        "global_page_plan": page_plan,
        "duplicate_sections_removed": duplicate_sections_removed,
        "coverage_recovery_attempts": recovery_attempts,
        "generation_strategy": "global_plan_then_sequential_chunk_generation",
    }

async def generate_infographic_content(*, provider_call: ProviderCall, title: str,
    source_items: list[dict[str, Any]], config: dict[str, Any] | None = None,
    instructions: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
    """Generate pages from bounded chunks, then assemble and validate coverage."""
    config = config or {}
    if not source_items:
        raise ValueError("No source material supplied.")
    pages, metadata = await _generate_chunked_pages(provider_call=provider_call,
        title=title, source_items=source_items, config=config, instructions=instructions)
    document = InfographicDocument(title=title, language=config.get("language", "vi"),
        aspect_ratio=config.get("aspectRatio", "landscape"), style=config.get("style", "modern"),
        pages=pages, coverage={"generation": metadata,
            "source_segments_total": metadata["chunking"]["chunk_count"],
            "source_segments_used": [x["chunk_id"] for x in metadata["chunk_results"]],
            "source_segments_omitted": []},
        warnings=["Pages were generated independently from source chunks and assembled in source order. Review transitions and repeated content between pages."])
    coverage = validate_coverage(document, source_items)
    chunk_coverage = validate_chunk_coverage(pages, metadata["chunk_ids"])
    result = document.model_dump(mode="json")
    result["coverage"] = {**result.get("coverage", {}), **coverage, "chunk_coverage": chunk_coverage, "generation": metadata}
    if not coverage["valid"] or not chunk_coverage["valid"]:
        result.setdefault("warnings", []).append("Source coverage requires review: some sources are unreferenced or the model returned unknown source identifiers.")
    report = {"valid": coverage["valid"] and chunk_coverage["valid"], "coverage": coverage, "chunk_coverage": chunk_coverage, "generation": metadata,
        "warnings": result.get("warnings", [])}
    return result, report



