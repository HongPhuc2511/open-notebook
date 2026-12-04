"""Mirror a completed report as a notebook Source so chat/AI can read it."""
from loguru import logger

from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.domain.notebook import Source
from open_notebook.domain.report import Report
from open_notebook.utils.citation_context import strip_citations_block

# Key in report.config that links the report to its mirrored source
SOURCE_ID_KEY = "source_id"


def _report_text(report: Report) -> str:
    content = (report.config or {}).get("content")
    if not isinstance(content, str):
        return ""
    # Do not feed the <citations> block back to the model as source text
    return strip_citations_block(content).strip()


def _source_title(report: Report) -> str:
    return f"Báo cáo: {report.title}"


async def _vectorize_quietly(source: Source) -> None:
    # Embedding needs an embedding model; never fail the report because of it
    try:
        await source.vectorize()
    except Exception as e:
        logger.warning(f"Could not embed report source {source.id}: {e}")


async def sync_report_source(report: Report) -> None:
    """Create or refresh the Source that mirrors this report's content."""
    text = _report_text(report)
    if not text:
        return

    title = _source_title(report)
    config = dict(report.config or {})

    source = None
    existing_id = config.get(SOURCE_ID_KEY)
    if existing_id:
        try:
            source = await Source.get(existing_id)
        except Exception:
            source = None  # deleted by the user: recreate below

    if source is None:
        source = Source(title=title, full_text=text)
        await source.save()
        await source.add_to_notebook(report.notebook_id)
        config[SOURCE_ID_KEY] = source.id
        report.config = config
        await report.save()
    elif source.full_text != text or source.title != title:
        source.title = title
        source.full_text = text
        await source.save()
        # Old chunks no longer match the text: drop them before re-embedding
        await repo_query(
            "DELETE source_embedding WHERE source = $source_id",
            {"source_id": ensure_record_id(source.id)},
        )
    else:
        return  # nothing changed

    await _vectorize_quietly(source)


async def delete_report_source(report: Report) -> None:
    """Remove the mirrored Source when the report is deleted."""
    source_id = (report.config or {}).get(SOURCE_ID_KEY)
    if not source_id:
        return
    try:
        source = await Source.get(source_id)
        await source.delete()
    except Exception as e:
        logger.warning(f"Could not delete report source {source_id}: {e}")
