from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4
import os

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from open_notebook.config import UPLOADS_FOLDER
from open_notebook.database.repository import ensure_record_id, repo_query

router = APIRouter()

PlanStatus = Literal["active", "completed", "archived"]
TaskStatus = Literal["todo", "in_progress", "done"]
TaskPriority = Literal["low", "medium", "high"]
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


class PlanCreate(BaseModel):
    notebook_id: str
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    objective: str | None = None
    start_date: str | None = None
    due_date: str | None = None


class PlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    objective: str | None = None
    start_date: str | None = None
    due_date: str | None = None
    status: PlanStatus | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    phase: str | None = None
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    due_date: str | None = None
    progress_note: str | None = None
    sort_order: int = 0


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    phase: str | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: str | None = None
    progress_note: str | None = None
    sort_order: int | None = None


class NoteUpdate(BaseModel):
    title: str = Field(default="Research notes", min_length=1, max_length=200)
    content: str = Field(default="", max_length=500_000)


class ReferenceCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    url: str | None = Field(default=None, max_length=2048)
    citation: str | None = Field(default=None, max_length=10_000)
    note: str | None = Field(default=None, max_length=10_000)


class ReferenceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    url: str | None = Field(default=None, max_length=2048)
    citation: str | None = Field(default=None, max_length=10_000)
    note: str | None = Field(default=None, max_length=10_000)


class OutputCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    output_type: str = Field(default="note", max_length=80)
    content: str = Field(default="", max_length=500_000)
    artifact_id: str | None = None


class OutputUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    output_type: str | None = Field(default=None, max_length=80)
    content: str | None = Field(default=None, max_length=500_000)
    artifact_id: str | None = None


def rows(result):
    """Normalize the common SurrealDB query response shapes."""
    if result is None:
        return []
    if isinstance(result, list):
        if len(result) == 1 and isinstance(result[0], dict) and "result" in result[0]:
            return result[0]["result"] or []
        return result
    if isinstance(result, dict):
        return result.get("result", [result]) or []
    return []


def record_id(value: str, table: str):
    try:
        parsed = ensure_record_id(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {table} ID") from exc
    if str(parsed).split(":", 1)[0] != table:
        raise HTTPException(status_code=400, detail=f"Invalid {table} ID")
    return parsed


async def _require_task(task_id: str):
    parsed = record_id(task_id, "research_task")
    found = rows(await repo_query("SELECT * FROM $id", {"id": parsed}))
    if not found:
        raise HTTPException(status_code=404, detail="Research task not found")
    return parsed, found[0]


async def _activity(task_id: str, action: str, summary: str, details: str | None = None):
    payload = {
        "task_id": str(task_id), "action": action, "summary": summary,
        "details": details, "created_at": datetime.now(timezone.utc),
    }
    await repo_query("CREATE research_task_activity CONTENT $data", {"data": payload})


@router.get("/notebooks/{notebook_id}/research-plans")
async def list_plans(notebook_id: str):
    return rows(await repo_query(
        "SELECT * FROM research_plan WHERE notebook_id = $notebook_id ORDER BY updated_at DESC",
        {"notebook_id": notebook_id},
    ))


@router.post("/research-plans")
async def create_plan(data: PlanCreate):
    now = datetime.now(timezone.utc)
    payload = data.model_dump()
    payload.update({"status": "active", "created_at": now, "updated_at": now})
    created = rows(await repo_query("CREATE research_plan CONTENT $data RETURN AFTER", {"data": payload}))
    if not created:
        raise HTTPException(status_code=500, detail="Research plan could not be created")
    return created[0]


@router.get("/research-plans/{plan_id}")
async def get_plan(plan_id: str):
    parsed_id = record_id(plan_id, "research_plan")
    found = rows(await repo_query("SELECT * FROM $id", {"id": parsed_id}))
    if not found:
        raise HTTPException(status_code=404, detail="Research plan not found")
    task_result = await repo_query(
        "SELECT * FROM research_task WHERE plan_id = $plan_id ORDER BY sort_order ASC",
        {"plan_id": str(parsed_id)},
    )
    return {"plan": found[0], "tasks": rows(task_result)}


@router.put("/research-plans/{plan_id}")
async def update_plan(plan_id: str, data: PlanUpdate):
    parsed_id = record_id(plan_id, "research_plan")
    payload = data.model_dump(exclude_unset=True)
    if payload.get("title", "not-set") is None:
        raise HTTPException(status_code=422, detail="title cannot be null")
    if payload:
        payload["updated_at"] = datetime.now(timezone.utc)
        result = await repo_query("UPDATE $id MERGE $data RETURN AFTER", {"id": parsed_id, "data": payload})
    else:
        result = await repo_query("SELECT * FROM $id", {"id": parsed_id})
    found = rows(result)
    if not found:
        raise HTTPException(status_code=404, detail="Research plan not found")
    return found[0]


@router.delete("/research-plans/{plan_id}")
async def delete_plan(plan_id: str):
    parsed_id = record_id(plan_id, "research_plan")
    existing = rows(await repo_query("SELECT * FROM $id", {"id": parsed_id}))
    if not existing:
        raise HTTPException(status_code=404, detail="Research plan not found")
    tasks = rows(await repo_query("SELECT * FROM research_task WHERE plan_id = $plan_id", {"plan_id": str(parsed_id)}))
    for task in tasks:
        task_id = str(task.get("id", ""))
        if task_id:
            await _delete_task_workspace_records(task_id)
    await repo_query("DELETE research_task WHERE plan_id = $plan_id", {"plan_id": str(parsed_id)})
    await repo_query("DELETE $id", {"id": parsed_id})
    return {"ok": True}


@router.post("/research-plans/{plan_id}/tasks")
async def create_task(plan_id: str, data: TaskCreate):
    parsed_plan_id = record_id(plan_id, "research_plan")
    if not rows(await repo_query("SELECT * FROM $id", {"id": parsed_plan_id})):
        raise HTTPException(status_code=404, detail="Research plan not found")
    now = datetime.now(timezone.utc)
    payload = data.model_dump()
    payload.update({"plan_id": str(parsed_plan_id), "created_at": now, "updated_at": now})
    created = rows(await repo_query("CREATE research_task CONTENT $data RETURN AFTER", {"data": payload}))
    if not created:
        raise HTTPException(status_code=500, detail="Research task could not be created")
    await _activity(str(created[0]["id"]), "task_created", "Created task")
    return created[0]


@router.put("/research-tasks/{task_id}")
async def update_task(task_id: str, data: TaskUpdate):
    parsed_id, before = await _require_task(task_id)
    payload = data.model_dump(exclude_unset=True)
    if payload.get("title", "not-set") is None:
        raise HTTPException(status_code=422, detail="title cannot be null")
    if payload:
        payload["updated_at"] = datetime.now(timezone.utc)
        result = await repo_query("UPDATE $id MERGE $data RETURN AFTER", {"id": parsed_id, "data": payload})
        after_rows = rows(result)
    else:
        after_rows = [before]
    if not after_rows:
        raise HTTPException(status_code=404, detail="Research task not found")
    changed = [k for k in payload if before.get(k) != after_rows[0].get(k) and k != "updated_at"]
    if changed:
        await _activity(str(parsed_id), "task_updated", "Updated: " + ", ".join(changed))
    return after_rows[0]


async def _delete_task_workspace_records(task_id: str):
    # Remove only this task's workspace records and files; no Sources/AI pipeline is involved.
    for table in ("research_task_note", "research_task_reference", "research_task_activity", "research_task_output"):
        await repo_query(f"DELETE {table} WHERE task_id = $task_id", {"task_id": task_id})
    attachments = rows(await repo_query(
        "SELECT * FROM research_task_attachment WHERE task_id = $task_id", {"task_id": task_id}
    ))
    root = Path(UPLOADS_FOLDER).resolve()
    for item in attachments:
        rel = item.get("relative_path") or ""
        path = (root / rel).resolve()
        if path != root and root in path.parents and path.is_file():
            try:
                path.unlink()
            except OSError:
                pass
    await repo_query("DELETE research_task_attachment WHERE task_id = $task_id", {"task_id": task_id})


@router.delete("/research-tasks/{task_id}")
async def delete_task(task_id: str):
    parsed_id, _ = await _require_task(task_id)
    await _delete_task_workspace_records(str(parsed_id))
    await repo_query("DELETE $id", {"id": parsed_id})
    return {"ok": True}


@router.get("/research-tasks/{task_id}/notes")
async def get_task_note(task_id: str):
    parsed, _ = await _require_task(task_id)
    found = rows(await repo_query(
        "SELECT * FROM research_task_note WHERE task_id = $task_id ORDER BY updated_at DESC LIMIT 1",
        {"task_id": str(parsed)},
    ))
    return found[0] if found else {"title": "Research notes", "content": "", "task_id": str(parsed)}


@router.put("/research-tasks/{task_id}/notes")
async def save_task_note(task_id: str, data: NoteUpdate):
    parsed, _ = await _require_task(task_id)
    task_key = str(parsed)
    found = rows(await repo_query(
        "SELECT * FROM research_task_note WHERE task_id = $task_id ORDER BY updated_at DESC LIMIT 1",
        {"task_id": task_key},
    ))
    now = datetime.now(timezone.utc)
    payload = data.model_dump()
    payload["updated_at"] = now
    if found:
        result = await repo_query("UPDATE $id MERGE $data RETURN AFTER", {
            "id": record_id(str(found[0]["id"]), "research_task_note"), "data": payload,
        })
        saved = rows(result)
    else:
        payload.update({"task_id": task_key, "created_at": now})
        saved = rows(await repo_query("CREATE research_task_note CONTENT $data RETURN AFTER", {"data": payload}))
    await _activity(task_key, "note_saved", "Saved research notes")
    return saved[0] if saved else payload


@router.get("/research-tasks/{task_id}/references")
async def list_task_references(task_id: str):
    parsed, _ = await _require_task(task_id)
    return rows(await repo_query(
        "SELECT * FROM research_task_reference WHERE task_id = $task_id ORDER BY created_at DESC",
        {"task_id": str(parsed)},
    ))


@router.post("/research-tasks/{task_id}/references")
async def create_task_reference(task_id: str, data: ReferenceCreate):
    parsed, _ = await _require_task(task_id)
    payload = data.model_dump()
    payload.update({"task_id": str(parsed), "created_at": datetime.now(timezone.utc)})
    created = rows(await repo_query("CREATE research_task_reference CONTENT $data RETURN AFTER", {"data": payload}))
    await _activity(str(parsed), "reference_added", f"Added reference: {data.title}")
    return created[0] if created else payload


@router.put("/research-task-references/{reference_id}")
async def update_task_reference(reference_id: str, data: ReferenceUpdate):
    parsed = record_id(reference_id, "research_task_reference")
    payload = data.model_dump(exclude_unset=True)
    if payload.get("title", "not-set") is None:
        raise HTTPException(status_code=422, detail="title cannot be null")
    found = rows(await repo_query("UPDATE $id MERGE $data RETURN AFTER", {"id": parsed, "data": payload}))
    if not found:
        raise HTTPException(status_code=404, detail="Reference not found")
    await _activity(str(found[0]["task_id"]), "reference_updated", f"Updated reference: {found[0].get('title', '')}")
    return found[0]


@router.delete("/research-task-references/{reference_id}")
async def delete_task_reference(reference_id: str):
    parsed = record_id(reference_id, "research_task_reference")
    found = rows(await repo_query("SELECT * FROM $id", {"id": parsed}))
    if not found:
        raise HTTPException(status_code=404, detail="Reference not found")
    await repo_query("DELETE $id", {"id": parsed})
    await _activity(str(found[0]["task_id"]), "reference_deleted", "Deleted a reference")
    return {"ok": True}


@router.get("/research-tasks/{task_id}/attachments")
async def list_task_attachments(task_id: str):
    parsed, _ = await _require_task(task_id)
    return rows(await repo_query(
        "SELECT * FROM research_task_attachment WHERE task_id = $task_id ORDER BY created_at DESC",
        {"task_id": str(parsed)},
    ))


@router.post("/research-tasks/{task_id}/attachments")
async def upload_task_attachment(task_id: str, file: UploadFile = File(...)):
    parsed, _ = await _require_task(task_id)
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    filename = Path(file.filename.replace("\\", "/")).name.strip()
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename")
    content = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=413, detail="Attachment exceeds 25 MB limit")
    stored_name = f"{uuid4().hex}_{filename}"
    relative_dir = Path("research_tasks") / uuid4().hex
    root = Path(UPLOADS_FOLDER).resolve()
    target_dir = (root / relative_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / stored_name
    try:
        target.write_bytes(content)
        relative_path = str((relative_dir / stored_name).as_posix())
        payload = {
            "task_id": str(parsed), "filename": filename, "stored_name": stored_name,
            "relative_path": relative_path, "mime_type": file.content_type,
            "size_bytes": len(content), "created_at": datetime.now(timezone.utc),
        }
        created = rows(await repo_query("CREATE research_task_attachment CONTENT $data RETURN AFTER", {"data": payload}))
    except Exception:
        if target.exists():
            target.unlink()
        raise
    await _activity(str(parsed), "attachment_uploaded", f"Uploaded attachment: {filename}")
    return created[0] if created else payload


async def _resolve_task_attachment(attachment_id: str):
    parsed = record_id(attachment_id, "research_task_attachment")
    found = rows(await repo_query("SELECT * FROM $id", {"id": parsed}))
    if not found:
        raise HTTPException(status_code=404, detail="Attachment not found")
    root = Path(UPLOADS_FOLDER).resolve()
    path = (root / (found[0].get("relative_path") or "")).resolve()
    if path == root or root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Attachment file not found")
    return parsed, found[0], path


@router.get("/research-task-attachments/{attachment_id}/download")
async def download_task_attachment(attachment_id: str):
    _, item, path = await _resolve_task_attachment(attachment_id)
    return FileResponse(path, filename=item.get("filename", path.name), media_type=item.get("mime_type") or "application/octet-stream")


@router.delete("/research-task-attachments/{attachment_id}")
async def delete_task_attachment(attachment_id: str):
    parsed, item, path = await _resolve_task_attachment(attachment_id)
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Could not remove attachment file") from exc
    await repo_query("DELETE $id", {"id": parsed})
    await _activity(str(item["task_id"]), "attachment_deleted", f"Deleted attachment: {item.get('filename', '')}")
    return {"ok": True}


@router.get("/research-tasks/{task_id}/activity")
async def list_task_activity(task_id: str):
    parsed, _ = await _require_task(task_id)
    return rows(await repo_query(
        "SELECT * FROM research_task_activity WHERE task_id = $task_id ORDER BY created_at DESC LIMIT 100",
        {"task_id": str(parsed)},
    ))


@router.get("/research-tasks/{task_id}/outputs")
async def list_task_outputs(task_id: str):
    parsed, _ = await _require_task(task_id)
    return rows(await repo_query(
        "SELECT * FROM research_task_output WHERE task_id = $task_id ORDER BY updated_at DESC",
        {"task_id": str(parsed)},
    ))


@router.post("/research-tasks/{task_id}/outputs")
async def create_task_output(task_id: str, data: OutputCreate):
    parsed, _ = await _require_task(task_id)
    now = datetime.now(timezone.utc)
    payload = data.model_dump()
    payload.update({"task_id": str(parsed), "created_at": now, "updated_at": now})
    created = rows(await repo_query("CREATE research_task_output CONTENT $data RETURN AFTER", {"data": payload}))
    await _activity(str(parsed), "output_created", f"Created output: {data.title}")
    return created[0] if created else payload


@router.put("/research-task-outputs/{output_id}")
async def update_task_output(output_id: str, data: OutputUpdate):
    parsed = record_id(output_id, "research_task_output")
    payload = data.model_dump(exclude_unset=True)
    for required_field in ("title", "output_type", "content"):
        if required_field in payload and payload[required_field] is None:
            raise HTTPException(status_code=422, detail=f"{required_field} cannot be null")
    payload["updated_at"] = datetime.now(timezone.utc)
    found = rows(await repo_query("UPDATE $id MERGE $data RETURN AFTER", {"id": parsed, "data": payload}))
    if not found:
        raise HTTPException(status_code=404, detail="Research output not found")
    await _activity(str(found[0]["task_id"]), "output_updated", f"Updated output: {found[0].get('title', '')}")
    return found[0]


@router.delete("/research-task-outputs/{output_id}")
async def delete_task_output(output_id: str):
    parsed = record_id(output_id, "research_task_output")
    found = rows(await repo_query("SELECT * FROM $id", {"id": parsed}))
    if not found:
        raise HTTPException(status_code=404, detail="Research output not found")
    await repo_query("DELETE $id", {"id": parsed})
    await _activity(str(found[0]["task_id"]), "output_deleted", f"Deleted output: {found[0].get('title', '')}")
    return {"ok": True}
