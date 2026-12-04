"""CRUD API for first-class Notebook Reports."""
from time import perf_counter

from fastapi import APIRouter, HTTPException, Response, status
from loguru import logger

from api.models_reports import (
    ReportCreate,
    ReportResponse,
    ReportReviseRequest,
    ReportUpdate,
)
from open_notebook.domain.notebook import Notebook, Source
from open_notebook.domain.report import Report
from open_notebook.reports.revise import (
    REPORT_REVISE_MAX_CHARS,
    REPORT_REVISE_PROMPT,
    clean_report_output,
    derive_title,
    join_citations,
    resolve_report_title,
    split_citations,
)
from open_notebook.reports.source_sync import (
    delete_report_source,
    sync_report_source,
)
from open_notebook.exceptions import (
    InvalidInputError,
    NotFoundError,
    OpenNotebookError,
)

router = APIRouter()


def to_response(report: Report) -> ReportResponse:
    return ReportResponse(
        id=report.id or "",
        notebook_id=report.notebook_id,
        title=report.title,
        description=report.description,
        status=report.status,
        config=report.config,
        current_version=report.current_version,
        created=str(report.created or ""),
        updated=str(report.updated or ""),
    )


@router.post(
    "/reports",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_report(request: ReportCreate):
    try:
        await Notebook.get(request.notebook_id)
        report = Report(
            notebook_id=request.notebook_id,
            # Use the report's own heading instead of the generic default title
            title=resolve_report_title(request.title, request.config),
            description=request.description,
            config=request.config,
        )
        await report.save()
        # Mirror the report as a Source so AI can read it (best effort)
        try:
            await sync_report_source(report)
        except Exception:
            logger.exception("Unable to mirror report as source")
        return to_response(report)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to create report")
        raise HTTPException(status_code=500, detail="Unable to create report")


@router.get(
    "/notebooks/{notebook_id}/reports",
    response_model=list[ReportResponse],
)
async def list_reports(notebook_id: str):
    try:
        await Notebook.get(notebook_id)
        reports = await Report.for_notebook(notebook_id)
        return [to_response(report) for report in reports]
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to list notebook reports")
        raise HTTPException(status_code=500, detail="Unable to list reports")


@router.get("/reports/{report_id}", response_model=ReportResponse)
async def get_report(report_id: str):
    try:
        return to_response(await Report.get(report_id))
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Report not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to fetch report")
        raise HTTPException(status_code=500, detail="Unable to fetch report")


@router.put("/reports/{report_id}", response_model=ReportResponse)
async def update_report(report_id: str, request: ReportUpdate):
    try:
        report = await Report.get(report_id)
        fields = request.model_fields_set

        if "title" in fields and request.title is not None:
            report.title = request.title.strip()
        if "description" in fields:
            report.description = request.description or ""
        if "status" in fields and request.status is not None:
            report.status = request.status
        if "config" in fields and request.config is not None:
            # Keep the link to the mirrored source if the client omits it
            previous_source_id = (report.config or {}).get("source_id")
            report.config = request.config
            if previous_source_id and "source_id" not in report.config:
                report.config = {**report.config, "source_id": previous_source_id}

        await report.save()
        # Refresh the mirrored source when the report content changed
        try:
            await sync_report_source(report)
        except Exception:
            logger.exception("Unable to refresh report source")
        return to_response(report)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Report not found")
    except InvalidInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to update report")
        raise HTTPException(status_code=500, detail="Unable to update report")


@router.post("/reports/{report_id}/revise", response_model=ReportResponse)
async def revise_report(report_id: str, request: ReportReviseRequest):
    """Let the AI revise an existing report following a user instruction."""
    try:
        from api.routers.notes import STUDIO_SAFETY_RULE, _guard_topic
        from open_notebook.graphs.prompt import graph as prompt_graph

        _guard_topic(request.instruction)

        report = await Report.get(report_id)
        config = dict(report.config or {})
        content = config.get("content")
        if not isinstance(content, str) or not content.strip():
            raise HTTPException(
                status_code=400, detail="Report has no content to revise"
            )

        # The <citations> block is kept untouched and re-attached afterwards
        body, citations_block = split_citations(content)

        parts = [
            f"CURRENT REPORT:\n{body}",
            f"USER REQUEST:\n{request.instruction.strip()}",
        ]

        # Optional grounding: explicit sources, else those the report was built
        # from (never the report's own mirrored source, it duplicates the body)
        own_source_id = config.get("source_id")
        # Sources make the prompt huge and slow: only use them when asked
        use_sources = request.use_sources or bool(request.source_ids)
        source_ids = (
            (request.source_ids or config.get("source_ids") or [])
            if use_sources
            else []
        )
        sources = []
        for sid in source_ids:
            if not isinstance(sid, str) or sid == own_source_id:
                continue
            try:
                source = await Source.get(sid)
            except Exception:
                continue  # source was deleted: skip it
            if source.full_text and source.full_text.strip():
                sources.append(source)

        if sources:
            per_source = REPORT_REVISE_MAX_CHARS // len(sources)
            parts.append(
                "SOURCES:\n"
                + "\n\n".join(
                    f"## {s.title or 'Untitled'}\n\n{(s.full_text or '')[:per_source]}"
                    for s in sources
                )
            )

        llm_started = perf_counter()
        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {
                "input_text": "\n\n".join(parts),
                "prompt": REPORT_REVISE_PROMPT + "\n" + STUDIO_SAFETY_RULE,
            },
            config={"configurable": {"model_id": request.model_id}},
        )
        logger.info(
            f"Report revise: {len(sources)} sources, "
            f"prompt ~{sum(len(p) for p in parts)} chars, "
            f"model time {perf_counter() - llm_started:.1f}s"
        )
        revised = clean_report_output(result.get("output", ""))
        if not revised:
            raise HTTPException(status_code=502, detail="Model returned an empty report")

        config["content"] = join_citations(revised, citations_block)
        report.config = config
        # Old reports saved with the generic title get a real one on first revision
        if report.title.strip().lower() == "new report":
            report.title = derive_title(revised, report.title)
        await report.save()

        # Keep the mirrored source (what chat reads) in sync with the new text
        try:
            await sync_report_source(report)
        except Exception:
            logger.exception("Unable to refresh report source")
        return to_response(report)
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Report not found")
    except InvalidInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenNotebookError as exc:
        # Surface model/provider errors (context too long, rate limit...) to the UI
        logger.error(f"Report revise failed: {exc}")
        raise HTTPException(status_code=502, detail=str(exc)[:300])
    except Exception as exc:
        logger.exception("Unable to revise report")
        raise HTTPException(
            status_code=500,
            detail=f"Unable to revise report: {type(exc).__name__}: {str(exc)[:200]}",
        )


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(report_id: str):
    try:
        report = await Report.get(report_id)
        # Remove the mirrored source together with the report
        await delete_report_source(report)
        await report.delete_with_children()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Report not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to delete report")
        raise HTTPException(status_code=500, detail="Unable to delete report")
