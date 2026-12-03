"""LLM generation endpoint using Open Notebook's configured model manager."""

from fastapi import APIRouter, HTTPException
# GEMINI_IMAGE_PIPELINE_V2
import os
import httpx
from loguru import logger
from pydantic import BaseModel, Field

from open_notebook.ai.provision import provision_langchain_model
from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.domain.infographic import (
    Infographic,
    InfographicGeneration,
    InfographicVersion,
)
from open_notebook.domain.notebook import Notebook, Source
from open_notebook.exceptions import (
    ConfigurationError,
    NotFoundError,
    OpenNotebookError,
)
from open_notebook.utils.infographic_generation import generate_infographic_content

router = APIRouter()


class InfographicGenerateRequest(BaseModel):
    instructions: str = ""
    source_ids: list[str] = Field(default_factory=list)
    source_items: list[dict] = Field(default_factory=list)


async def _call_configured_model(prompt: str) -> str:
    """Use the configured default chat model via Esperanto provisioning."""
    model = await provision_langchain_model(
        content=prompt,
        model_id=None,
        default_type="chat",
    )
    response = await model.ainvoke(prompt)
    content = getattr(response, "content", response)
    if isinstance(content, list):
        return "\n".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)


async def _generate_cloudflare_visual(page: dict, infographic_title: str) -> str:
    """Generate one text-free hero illustration using Cloudflare Workers AI FLUX."""
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not account_id or not api_token:
        raise RuntimeError("Chua cau hinh CLOUDFLARE_ACCOUNT_ID/CLOUDFLARE_API_TOKEN.")
    model = os.getenv("CLOUDFLARE_FLUX_MODEL", "@cf/black-forest-labs/flux-1-schnell")
    title = str(page.get("title") or infographic_title)
    subtitle = str(page.get("subtitle") or "")
    sections = page.get("sections") or []
    brief = []
    for section in sections[:6]:
        if isinstance(section, dict):
            brief.append({
                "heading": str(section.get("heading") or ""),
                "body": str(section.get("body") or "")[:220],
                "visual_type": str(section.get("visual_type") or "list"),
            })
    prompt = (
        "Premium editorial illustration for a Vietnamese infographic poster. "
        "Portrait composition, no text, letters, numbers, labels, logos or watermark. "
        "Use a clear visual metaphor, polished editorial art direction, refined 3D objects, "
        "cohesive colors, strong focal point and uncluttered layout. Leave negative space "
        "for Vietnamese typography to be added by the application. Do not invent facts. "
        f"Infographic: {infographic_title}. Page: {title}. Context: {subtitle}. "
        f"Meaning context only: {brief}"
    )
    endpoint = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/{model}"
    )
    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"},
            json={"prompt": prompt, "steps": 4},
        )
        if response.is_error:
            raise RuntimeError(
                f"Cloudflare FLUX HTTP {response.status_code}: {response.text[:700]}"
            )
        payload = response.json()
    result = payload.get("result") or {}
    image_data = result.get("image")
    if not image_data:
        raise RuntimeError(f"Cloudflare FLUX khong tra ve image. Response: {str(payload)[:500]}")
    return f"data:image/png;base64,{image_data}"


async def _attach_cloudflare_visuals(result: dict, infographic_title: str) -> dict:
    """Attach FLUX images page-by-page; keep vector poster generation alive on provider errors."""
    for index, page in enumerate(result.get("pages") or []):
        if not isinstance(page, dict):
            continue
        try:
            page["hero_image"] = await _generate_cloudflare_visual(page, infographic_title)
            page["visual_engine"] = "cloudflare-flux-1-schnell"
            logger.info("Cloudflare FLUX image generated for infographic page {}", index + 1)
        except Exception as exc:
            page.pop("hero_image", None)
            page["visual_engine"] = "vector-fallback"
            logger.warning(
                "Cloudflare FLUX unavailable for page {}. Keeping vector fallback: {}",
                index + 1, str(exc)[:500]
            )
    return result

async def _load_selected_sources(notebook_id: str, source_ids: list[str]) -> list[dict]:
    """Load full extracted text and ensure each source belongs to the Notebook."""
    await Notebook.get(notebook_id)
    loaded = []
    for source_id in source_ids:
        source = await Source.get(source_id)
        relation = await repo_query(
            "SELECT * FROM reference WHERE out = $notebook_id AND in = $source_id LIMIT 1",
            {
                "notebook_id": ensure_record_id(notebook_id),
                "source_id": ensure_record_id(source_id),
            },
        )
        if not relation:
            raise ValueError(f'Source {source_id} does not belong to Notebook {notebook_id}')
        full_text = (source.full_text or '').strip()
        if not full_text:
            raise ValueError(
                f'Source {source.title or source_id} has no extracted text yet. '
                'Wait for source processing to finish, then retry.'
            )
        loaded.append({
            'source_id': source_id,
            'title': source.title or source_id,
            'content': full_text,
            'location': 'full_text',
            'topics': source.topics or [],
        })
    return loaded


@router.post("/infographics/{infographic_id}/generate")
async def generate_infographic(
    infographic_id: str, request: InfographicGenerateRequest
):
    try:
        item = await Infographic.get(infographic_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Infographic not found")

    generation = InfographicGeneration(
        infographic_id=infographic_id,
        status="running",
        config=item.config,
    )
    await generation.save()
    item.status = "generating"
    await item.save()

    try:
        if request.source_ids:
            source_items = await _load_selected_sources(item.notebook_id, request.source_ids)
        else:
            source_items = request.source_items or item.source_refs
        if not source_items:
            raise ValueError("No source material supplied. Select at least one Notebook Source.")

        result, validation_report = await generate_infographic_content(
            provider_call=_call_configured_model,
            title=item.title,
            source_items=source_items,
            config=item.config,
            instructions=request.instructions,
        )
        if os.getenv("CLOUDFLARE_ACCOUNT_ID") and os.getenv("CLOUDFLARE_API_TOKEN"):
            result = await _attach_cloudflare_visuals(result, item.title)
        item.content = result
        item.validation_report = validation_report
        item.status = "review" if not validation_report["valid"] else "completed"
        item.current_version += 1
        await item.save()

        await InfographicVersion(
            infographic_id=infographic_id,
            version=item.current_version,
            snapshot={
                "notebook_id": item.notebook_id,
                "title": item.title,
                "description": item.description,
                "status": item.status,
                "config": item.config,
                "content": item.content,
                "source_refs": item.source_refs,
                "validation_report": item.validation_report,
            },
            change_summary="Generated infographic content",
        ).save()

        generation.status = "completed"
        generation.result_metadata = {
            "page_count": len(result.get("pages", [])),
            "validation": validation_report,
        }
        await generation.save()
        return {
            "infographic_id": infographic_id,
            "generation_id": generation.id,
            "status": generation.status,
            "infographic": {
                "id": item.id,
                "notebook_id": item.notebook_id,
                "title": item.title,
                "description": item.description,
                "status": item.status,
                "config": item.config,
                "content": item.content,
                "source_refs": item.source_refs,
                "validation_report": item.validation_report,
                "current_version": item.current_version,
            },
            "validation_report": validation_report,
        }
    except Exception as exc:
        logger.exception("Infographic generation failed")
        generation.status = "failed"
        generation.error = str(exc)
        await generation.save()
        item.status = "failed"
        await item.save()
        if isinstance(exc, (OpenNotebookError, ConfigurationError)):
            raise
        raise HTTPException(
            status_code=500, detail=f"Infographic generation failed: {exc}"
        ) from exc

