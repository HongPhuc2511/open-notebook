"""CRUD, version history, and generation-history API for Infographics."""

from typing import Any

from fastapi import APIRouter, HTTPException, Response, status
from loguru import logger

from api.models_infographic import (
    InfographicCreate,
    InfographicGenerationCreate,
    InfographicGenerationResponse,
    InfographicGenerationUpdate,
    InfographicResponse,
    InfographicUpdate,
    InfographicVersionResponse,
)
from open_notebook.database.repository import repo_query
from open_notebook.domain.infographic import (
    Infographic,
    InfographicGeneration,
    InfographicVersion,
)
from open_notebook.domain.notebook import Notebook
from open_notebook.exceptions import (
    InvalidInputError,
    NotFoundError,
    OpenNotebookError,
)

router = APIRouter()


def to_response(item: Infographic) -> InfographicResponse:
    return InfographicResponse(
        id=item.id or "",
        notebook_id=item.notebook_id,
        title=item.title,
        description=item.description,
        status=item.status,
        config=item.config,
        content=item.content,
        source_refs=item.source_refs,
        validation_report=item.validation_report,
        current_version=item.current_version,
        created=str(item.created or ""),
        updated=str(item.updated or ""),
    )


def _snapshot(item: Infographic) -> dict[str, Any]:
    return {
        "notebook_id": item.notebook_id,
        "title": item.title,
        "description": item.description,
        "status": item.status,
        "config": item.config,
        "content": item.content,
        "source_refs": item.source_refs,
        "validation_report": item.validation_report,
    }


async def _save_version(
    item: Infographic, change_summary: str
) -> InfographicVersion:
    if not item.id:
        raise InvalidInputError("Cannot version an infographic without an ID")
    version = InfographicVersion(
        infographic_id=item.id,
        version=item.current_version,
        snapshot=_snapshot(item),
        change_summary=change_summary,
    )
    await version.save()
    return version


def _version_response(item: InfographicVersion) -> InfographicVersionResponse:
    return InfographicVersionResponse(
        id=item.id or "",
        infographic_id=item.infographic_id,
        version=item.version,
        snapshot=item.snapshot,
        change_summary=item.change_summary,
        created=str(item.created or ""),
    )


def _generation_response(
    item: InfographicGeneration,
) -> InfographicGenerationResponse:
    return InfographicGenerationResponse(
        id=item.id or "",
        infographic_id=item.infographic_id,
        status=item.status,
        config=item.config,
        error=item.error,
        result_metadata=item.result_metadata,
        created=str(item.created or ""),
        updated=str(item.updated or ""),
    )


@router.post(
    "/infographics",
    response_model=InfographicResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_infographic(request: InfographicCreate):
    try:
        await Notebook.get(request.notebook_id)
        item = Infographic(
            notebook_id=request.notebook_id,
            title=request.title,
            description=request.description,
            config=request.config,
            source_refs=request.source_refs,
        )
        await item.save()
        await _save_version(item, "Initial version")
        return to_response(item)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to create infographic")
        raise HTTPException(status_code=500, detail="Unable to create infographic")


@router.get(
    "/notebooks/{notebook_id}/infographics",
    response_model=list[InfographicResponse],
)
async def list_infographics(notebook_id: str):
    try:
        await Notebook.get(notebook_id)
        items = await Infographic.for_notebook(notebook_id)
        return [to_response(item) for item in items]
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to list notebook infographics")
        raise HTTPException(status_code=500, detail="Unable to list infographics")


@router.get("/infographics/{infographic_id}", response_model=InfographicResponse)
async def get_infographic(infographic_id: str):
    try:
        return to_response(await Infographic.get(infographic_id))
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to fetch infographic")
        raise HTTPException(status_code=500, detail="Unable to fetch infographic")


@router.put("/infographics/{infographic_id}", response_model=InfographicResponse)
async def update_infographic(infographic_id: str, request: InfographicUpdate):
    try:
        item = await Infographic.get(infographic_id)
        fields = request.model_fields_set
        changed = False

        if "title" in fields and request.title is not None:
            item.title = request.title.strip()
            changed = True
        if "description" in fields:
            item.description = request.description or ""
            changed = True
        if "status" in fields and request.status is not None:
            item.status = request.status
            changed = True
        if "config" in fields and request.config is not None:
            item.config = request.config
            changed = True
        if "content" in fields and request.content is not None:
            item.content = request.content
            changed = True
        if "source_refs" in fields and request.source_refs is not None:
            item.source_refs = request.source_refs
            changed = True
        if "validation_report" in fields and request.validation_report is not None:
            item.validation_report = request.validation_report
            changed = True

        if changed:
            item.current_version += 1
            await item.save()
            await _save_version(item, "Updated infographic")
        return to_response(item)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except InvalidInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to update infographic")
        raise HTTPException(status_code=500, detail="Unable to update infographic")


@router.get(
    "/infographics/{infographic_id}/versions",
    response_model=list[InfographicVersionResponse],
)
async def list_infographic_versions(infographic_id: str):
    try:
        await Infographic.get(infographic_id)
        rows = await repo_query(
            """
            SELECT * FROM infographic_version
            WHERE infographic_id = $infographic_id
            ORDER BY version DESC
            """,
            {"infographic_id": infographic_id},
        )
        return [
            _version_response(InfographicVersion(**row))
            for row in rows or []
        ]
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to list infographic versions")
        raise HTTPException(status_code=500, detail="Unable to list versions")


@router.post(
    "/infographics/{infographic_id}/versions/{version_number}/restore",
    response_model=InfographicResponse,
)
async def restore_infographic_version(
    infographic_id: str, version_number: int
):
    try:
        item = await Infographic.get(infographic_id)
        rows = await repo_query(
            """
            SELECT * FROM infographic_version
            WHERE infographic_id = $infographic_id AND version = $version
            LIMIT 1
            """,
            {"infographic_id": infographic_id, "version": version_number},
        )
        if not rows:
            raise HTTPException(
                status_code=404, detail="Infographic version not found"
            )

        snapshot = InfographicVersion(**rows[0]).snapshot
        item.title = snapshot["title"]
        item.description = snapshot.get("description", "")
        item.status = snapshot.get("status", "draft")
        item.config = snapshot.get("config", {})
        item.content = snapshot.get("content", {})
        item.source_refs = snapshot.get("source_refs", [])
        item.validation_report = snapshot.get("validation_report", {})
        item.current_version += 1
        await item.save()
        await _save_version(item, f"Restored from version {version_number}")
        return to_response(item)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except HTTPException:
        raise
    except InvalidInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to restore infographic version")
        raise HTTPException(status_code=500, detail="Unable to restore version")


@router.delete(
    "/infographics/{infographic_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_infographic(infographic_id: str):
    try:
        item = await Infographic.get(infographic_id)
        await item.delete_with_children()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to delete infographic")
        raise HTTPException(status_code=500, detail="Unable to delete infographic")


@router.post(
    "/infographics/{infographic_id}/generations",
    response_model=InfographicGenerationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_infographic_generation(
    infographic_id: str, request: InfographicGenerationCreate
):
    try:
        await Infographic.get(infographic_id)
        generation = InfographicGeneration(
            infographic_id=infographic_id,
            config=request.config,
        )
        await generation.save()
        return _generation_response(generation)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to create infographic generation")
        raise HTTPException(
            status_code=500, detail="Unable to create generation record"
        )


@router.get(
    "/infographics/{infographic_id}/generations",
    response_model=list[InfographicGenerationResponse],
)
async def list_infographic_generations(infographic_id: str):
    try:
        await Infographic.get(infographic_id)
        rows = await repo_query(
            """
            SELECT * FROM infographic_generation
            WHERE infographic_id = $infographic_id
            ORDER BY created DESC
            """,
            {"infographic_id": infographic_id},
        )
        return [
            _generation_response(InfographicGeneration(**row))
            for row in rows or []
        ]
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to list infographic generations")
        raise HTTPException(
            status_code=500, detail="Unable to list generation history"
        )


@router.put(
    "/infographic-generations/{generation_id}",
    response_model=InfographicGenerationResponse,
)
async def update_infographic_generation(
    generation_id: str, request: InfographicGenerationUpdate
):
    try:
        generation = await InfographicGeneration.get(generation_id)
        fields = request.model_fields_set
        if "status" in fields and request.status is not None:
            generation.status = request.status
        if "error" in fields:
            generation.error = request.error
        if "result_metadata" in fields and request.result_metadata is not None:
            generation.result_metadata = request.result_metadata
        await generation.save()
        return _generation_response(generation)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Generation not found")
    except OpenNotebookError:
        raise
    except Exception:
        logger.exception("Unable to update infographic generation")
        raise HTTPException(
            status_code=500, detail="Unable to update generation"
        )
