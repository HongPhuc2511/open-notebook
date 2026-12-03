import json
import re
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from api.models import (
    FlashcardsRequest,
    MindMapRequest,
    MindMapReviseRequest,
    NoteCreate,
    NoteResponse,
    NoteUpdate,
    QuizRequest,
)
from open_notebook.domain.notebook import Note, Notebook, Source
from open_notebook.exceptions import (
    InvalidInputError,
    NotFoundError,
    OpenNotebookError,
)
from open_notebook.utils.topic_guard import REFUSAL_VI, check_message

router = APIRouter()


@router.get("/notes", response_model=List[NoteResponse])
async def get_notes(
    notebook_id: Optional[str] = Query(None, description="Filter by notebook ID"),
):
    """Get all notes with optional notebook filtering."""
    try:
        if notebook_id:
            # Get notes for a specific notebook
            from open_notebook.domain.notebook import Notebook

            notebook = await Notebook.get(notebook_id)
            notes = await notebook.get_notes()
        else:
            # Get all notes
            notes = await Note.get_all(order_by="updated desc")

        return [
            NoteResponse(
                id=note.id or "",
                title=note.title,
                content=note.content,
                note_type=note.note_type,
                created=str(note.created),
                updated=str(note.updated),
            )
            for note in notes
        ]
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error fetching notes: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching notes: {str(e)}")


@router.post("/notes", response_model=NoteResponse)
async def create_note(note_data: NoteCreate):
    """Create a new note."""
    try:
        # Auto-generate title if not provided and it's an AI note
        title = note_data.title
        if not title and note_data.note_type == "ai" and note_data.content:
            from open_notebook.graphs.prompt import graph as prompt_graph

            prompt = "Based on the Note below, please provide a Title for this content, with max 15 words"
            # LangGraph accepts a partial state dict at runtime, but its typed
            # overloads require the full state type (langgraph typing limitation).
            result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
                {
                    "input_text": note_data.content,
                    "prompt": prompt,
                }
            )
            title = result.get("output", "Untitled Note")

        # Validate note_type
        note_type: Optional[Literal["human", "ai"]] = None
        if note_data.note_type in ("human", "ai"):
            note_type = note_data.note_type  # type: ignore[assignment]
        elif note_data.note_type is not None:
            raise HTTPException(
                status_code=400, detail="note_type must be 'human' or 'ai'"
            )

        new_note = Note(
            title=title,
            content=note_data.content,
            note_type=note_type,
        )
        command_id = await new_note.save()

        # Add to notebook if specified
        if note_data.notebook_id:
            from open_notebook.domain.notebook import Notebook

            # Verify the notebook exists (raises NotFoundError -> 404)
            await Notebook.get(note_data.notebook_id)
            await new_note.add_to_notebook(note_data.notebook_id)

        return NoteResponse(
            id=new_note.id or "",
            title=new_note.title,
            content=new_note.content,
            note_type=new_note.note_type,
            created=str(new_note.created),
            updated=str(new_note.updated),
            command_id=str(command_id) if command_id else None,
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook not found")
    except InvalidInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error creating note: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating note: {str(e)}")


@router.get("/notes/{note_id}", response_model=NoteResponse)
async def get_note(note_id: str):
    """Get a specific note by ID."""
    try:
        note = await Note.get(note_id)

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error fetching note {note_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching note: {str(e)}")


@router.put("/notes/{note_id}", response_model=NoteResponse)
async def update_note(note_id: str, note_update: NoteUpdate):
    """Update a note."""
    try:
        note = await Note.get(note_id)

        # Update only provided fields
        if note_update.title is not None:
            note.title = note_update.title
        if note_update.content is not None:
            note.content = note_update.content
        if note_update.note_type is not None:
            if note_update.note_type in ("human", "ai"):
                note.note_type = note_update.note_type  # type: ignore[assignment]
            else:
                raise HTTPException(
                    status_code=400, detail="note_type must be 'human' or 'ai'"
                )

        command_id = await note.save()

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
            command_id=str(command_id) if command_id else None,
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    except InvalidInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error updating note {note_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error updating note: {str(e)}")


@router.delete("/notes/{note_id}")
async def delete_note(note_id: str):
    """Delete a note."""
    try:
        note = await Note.get(note_id)

        await note.delete()

        return {"message": "Note deleted successfully"}
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Note not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error deleting note {note_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error deleting note: {str(e)}")


STUDIO_SAFETY_RULE = (
    "- Do not create content about war, military topics, weapons or politically "
    "sensitive issues. Skip those parts of the content and cover everything else."
)

STUDIO_REFUSAL_VI = (
    "Xin lỗi, mình không thể tạo nội dung về chiến tranh, quân sự hoặc các vấn đề "
    "chính trị nhạy cảm. Bạn hãy chọn chủ đề khác nhé."
)
STUDIO_REFUSAL_EN = (
    "Sorry, I can't create content about war, military topics or politically "
    "sensitive issues. Please pick a different topic."
)


def _guard_topic(topic: str | None) -> None:
    """Refuse Studio requests whose topic hits the same blocklist the chat uses."""
    refusal = check_message(topic or "")
    if refusal:
        raise HTTPException(
            status_code=400,
            detail=STUDIO_REFUSAL_VI if refusal == REFUSAL_VI else STUDIO_REFUSAL_EN,
        )


MINDMAP_PROMPT = """Create a mind map of the content below as a Markdown outline.
Rules:
- Write in the SAME language as the content.
- Line 1 is a single '# ' heading: the central topic (max 8 words).
- Then 4-8 main branches as '## ' headings, each with 2-5 sub-branches as '- ' bullets.
  Nested bullets (indented by two spaces) are allowed up to 3 levels deep.
- Every node is a short phrase (max 10 words), never a full sentence.
- Output ONLY the Markdown outline. No code fences, no explanations."""

MINDMAP_MAX_CHARS = 80_000


def _clean_outline(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
    if t.endswith("```"):
        t = t[:-3]
    return t.strip()


def _build_mindmap_prompt(language: str | None, topic: str | None) -> str:
    prompt = MINDMAP_PROMPT
    lang = (language or "").strip()[:40]
    if lang and lang.lower() != "auto":
        prompt = prompt.replace(
            "- Write in the SAME language as the content.",
            f"- Write ALL node text in {lang}, translating if needed.",
        )
    focus = (topic or "").strip()[:500]
    if focus:
        prompt += (
            "\n- The user asked for this focus; build the mind map around it "
            f"(use only facts from the content): {focus}"
        )
    prompt += "\n" + STUDIO_SAFETY_RULE
    return prompt


@router.post("/notes/mindmap", response_model=NoteResponse)
async def generate_mindmap(req: MindMapRequest):
    """Generate a mind map (Markdown outline) from sources and save it as a note."""
    try:
        from open_notebook.graphs.prompt import graph as prompt_graph

        _guard_topic(req.topic)

        notebook = await Notebook.get(req.notebook_id)

        if req.source_ids:
            sources = [await Source.get(sid) for sid in req.source_ids]
        else:
            sources = await notebook.get_sources(include_full_text=True)
        sources = [s for s in sources if s.full_text and s.full_text.strip()]

        if not sources:
            raise HTTPException(
                status_code=400, detail="No source content available for a mind map"
            )

        per_source = MINDMAP_MAX_CHARS // len(sources)
        context = "\n\n".join(
            f"## {s.title or 'Untitled'}\n\n{(s.full_text or '')[:per_source]}"
            for s in sources
        )

        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {
                "input_text": context,
                "prompt": _build_mindmap_prompt(req.language, req.topic),
            },
            config={"configurable": {"model_id": req.model_id}},
        )
        outline = _clean_outline(result.get("output", ""))
        if not outline:
            raise HTTPException(
                status_code=502, detail="Model returned an empty mind map"
            )

        m = re.match(r"#\s+(.+)", outline)
        title = m.group(1).strip() if m else "Mind map"

        note = Note(title=title, content=outline, note_type="mindmap")
        await note.save()
        await note.add_to_notebook(req.notebook_id)

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook or source not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error generating mind map: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Error generating mind map: {str(e)}"
        )


MINDMAP_REVISE_PROMPT = """You are editing an existing mind map written as a Markdown outline.
You get the CURRENT MIND MAP, the USER REQUEST, and optionally SOURCES.
Rules:
- Apply ONLY the changes the user asked for; keep every other node unchanged.
- Keep the SAME language as the current mind map.
- Keep the format: line 1 is a single '# ' heading, branches are '## ' headings,
  sub-branches are '- ' bullets (nested by two spaces, max 3 levels).
- Every node stays a short phrase (max 10 words).
- New facts may only come from SOURCES (if given) or from the user request itself.
- Output ONLY the full updated Markdown outline. No code fences, no explanations."""


@router.post("/notes/{note_id}/mindmap/revise", response_model=NoteResponse)
async def revise_mindmap(note_id: str, req: MindMapReviseRequest):
    """Let the AI revise an existing mind map note following a user instruction."""
    try:
        from open_notebook.graphs.prompt import graph as prompt_graph

        _guard_topic(req.instruction)

        note = await Note.get(note_id)
        if note.note_type != "mindmap" or not (note.content or "").strip():
            raise HTTPException(status_code=400, detail="Note is not a mind map")

        parts = [
            f"CURRENT MIND MAP:\n{note.content}",
            f"USER REQUEST:\n{req.instruction.strip()}",
        ]

        # Optional grounding sources (same char budget logic as generation)
        if req.source_ids:
            sources = [await Source.get(sid) for sid in req.source_ids]
            sources = [s for s in sources if s.full_text and s.full_text.strip()]
            if sources:
                per_source = MINDMAP_MAX_CHARS // len(sources)
                parts.append(
                    "SOURCES:\n"
                    + "\n\n".join(
                        f"## {s.title or 'Untitled'}\n\n{(s.full_text or '')[:per_source]}"
                        for s in sources
                    )
                )

        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {
                "input_text": "\n\n".join(parts),
                "prompt": MINDMAP_REVISE_PROMPT + "\n" + STUDIO_SAFETY_RULE,
            },
            config={"configurable": {"model_id": req.model_id}},
        )
        outline = _clean_outline(result.get("output", ""))
        if not outline:
            raise HTTPException(
                status_code=502, detail="Model returned an empty mind map"
            )

        m = re.match(r"#\s+(.+)", outline)
        note.content = outline
        if m:
            note.title = m.group(1).strip()
        await note.save()

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Mind map or source not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error revising mind map: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Error revising mind map: {str(e)}"
        )


QUIZ_MAX_CHARS = 80_000

QUIZ_DIFFICULTY = {
    "easy": "easy, direct recall of clearly stated facts",
    "medium": "medium, understanding and connecting facts",
    "hard": "hard, inference, comparison and subtle details",
}

QUIZ_SHAPE = (
    '{"title": "...", "questions": [{"type": "single", "question": "...", '
    '"options": ["...", "...", "...", "..."], "correct": [0], '
    '"explanation": "..."}]}'
)


async def _load_sources_context(
    notebook_id: str, source_ids: list[str] | None, max_chars: int
) -> str:
    notebook = await Notebook.get(notebook_id)

    if source_ids:
        sources = [await Source.get(sid) for sid in source_ids]
    else:
        sources = await notebook.get_sources(include_full_text=True)
    sources = [s for s in sources if s.full_text and s.full_text.strip()]

    if not sources:
        raise HTTPException(
            status_code=400, detail="No source content available"
        )

    per_source = max_chars // len(sources)
    return "\n\n".join(
        f"## {s.title or 'Untitled'}\n\n{(s.full_text or '')[:per_source]}"
        for s in sources
    )


def _build_quiz_prompt(req: QuizRequest) -> str:
    lang = (req.language or "").strip()[:40]
    if lang and lang.lower() != "auto":
        language_rule = f"Write ALL text in {lang}, translating if needed."
    else:
        language_rule = "Write in the SAME language as the content."

    types = set(req.question_types)
    if types >= {"single", "multiple"}:
        type_rule = (
            'Mix questions with exactly one correct option ("single") and '
            'questions with two or three correct options ("multiple").'
        )
    elif types == {"multiple"}:
        type_rule = 'Every question has two or three correct options ("multiple").'
    else:
        type_rule = 'Every question has exactly one correct option ("single").'

    lines = [
        "Create a quiz from the content below.",
        "Rules:",
        f"- {language_rule}",
        f"- Write exactly {req.question_count} questions. "
        f"Difficulty: {QUIZ_DIFFICULTY[req.difficulty]}.",
        f"- {type_rule}",
        "- Every question has exactly 4 short options.",
        "- Use only facts from the content.",
        "- 'explanation' is one or two sentences saying why the answer is correct.",
        "- 'correct' lists the zero-based indexes of the correct options.",
        "- Output ONLY one JSON object, no code fences, no commentary, "
        f"shaped like: {QUIZ_SHAPE}",
    ]

    focus = (req.topic or "").strip()[:500]
    if focus:
        lines.append(
            "- The user asked for this focus; build the quiz around it "
            f"(use only facts from the content): {focus}"
        )
    lines.append(STUDIO_SAFETY_RULE)
    return "\n".join(lines)


def _normalize_question(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None

    question = str(item.get("question") or "").strip()

    raw_options = item.get("options")
    if not isinstance(raw_options, list):
        return None
    options = [str(o).strip() for o in raw_options]
    if len(options) < 2 or any(not o for o in options):
        return None

    raw_correct = item.get("correct")
    if not isinstance(raw_correct, list):
        return None
    correct = sorted(
        {i for i in raw_correct if isinstance(i, int) and 0 <= i < len(options)}
    )

    if not question or not correct:
        return None

    return {
        "type": "multiple" if len(correct) > 1 else "single",
        "question": question,
        "options": options,
        "correct": correct,
        "explanation": str(item.get("explanation") or "").strip(),
    }


def _parse_quiz(text: str) -> dict | None:
    raw = _clean_outline(text)
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None

    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        return None

    questions = [
        q for q in (_normalize_question(item) for item in data["questions"]) if q
    ]
    if not questions:
        return None

    return {"title": str(data.get("title") or "").strip(), "questions": questions}


@router.post("/notes/quiz", response_model=NoteResponse)
async def generate_quiz(req: QuizRequest):
    """Generate a multiple-choice quiz (JSON) from sources and save it as a note."""
    try:
        from open_notebook.graphs.prompt import graph as prompt_graph

        _guard_topic(req.topic)

        context = await _load_sources_context(
            req.notebook_id, req.source_ids, QUIZ_MAX_CHARS
        )

        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {"input_text": context, "prompt": _build_quiz_prompt(req)},
            config={"configurable": {"model_id": req.model_id}},
        )
        quiz = _parse_quiz(result.get("output", ""))
        if not quiz:
            raise HTTPException(
                status_code=502, detail="Model returned an invalid quiz"
            )

        title = quiz["title"] or "Quiz"
        note = Note(
            title=title,
            content=json.dumps(quiz, ensure_ascii=False),
            note_type="quiz",
        )
        await note.save()
        await note.add_to_notebook(req.notebook_id)

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook or source not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error generating quiz: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error generating quiz: {str(e)}")


FLASHCARDS_MAX_CHARS = 80_000

FLASHCARDS_SHAPE = '{"title": "...", "cards": [{"front": "...", "back": "..."}]}'


def _build_flashcards_prompt(req: FlashcardsRequest) -> str:
    lang = (req.language or "").strip()[:40]
    if lang and lang.lower() != "auto":
        language_rule = f"Write ALL text in {lang}, translating if needed."
    else:
        language_rule = "Write in the SAME language as the content."

    lines = [
        "Create study flashcards from the content below.",
        "Rules:",
        f"- {language_rule}",
        f"- Write exactly {req.card_count} cards. "
        f"Difficulty: {QUIZ_DIFFICULTY[req.difficulty]}.",
        "- 'front' is a short question or term. 'back' is a concise answer "
        "of at most two sentences.",
        "- Each card tests one fact. No duplicate cards.",
        "- Use only facts from the content.",
        "- Output ONLY one JSON object, no code fences, no commentary, "
        f"shaped like: {FLASHCARDS_SHAPE}",
    ]

    focus = (req.topic or "").strip()[:500]
    if focus:
        lines.append(
            "- The user asked for this focus; build the cards around it "
            f"(use only facts from the content): {focus}"
        )
    lines.append(STUDIO_SAFETY_RULE)
    return "\n".join(lines)


def _parse_flashcards(text: str) -> dict | None:
    raw = _clean_outline(text)
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None

    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
        return None

    cards = []
    for item in data["cards"]:
        if not isinstance(item, dict):
            continue
        front = str(item.get("front") or "").strip()
        back = str(item.get("back") or "").strip()
        if front and back:
            cards.append({"front": front, "back": back})
    if not cards:
        return None

    return {"title": str(data.get("title") or "").strip(), "cards": cards}


@router.post("/notes/flashcards", response_model=NoteResponse)
async def generate_flashcards(req: FlashcardsRequest):
    """Generate flashcards (JSON) from sources and save them as a note."""
    try:
        from open_notebook.graphs.prompt import graph as prompt_graph

        _guard_topic(req.topic)

        context = await _load_sources_context(
            req.notebook_id, req.source_ids, FLASHCARDS_MAX_CHARS
        )

        result = await prompt_graph.ainvoke(  # type: ignore[call-overload]
            {"input_text": context, "prompt": _build_flashcards_prompt(req)},
            config={"configurable": {"model_id": req.model_id}},
        )
        deck = _parse_flashcards(result.get("output", ""))
        if not deck:
            raise HTTPException(
                status_code=502, detail="Model returned invalid flashcards"
            )

        title = deck["title"] or "Flashcards"
        note = Note(
            title=title,
            content=json.dumps(deck, ensure_ascii=False),
            note_type="flashcards",
        )
        await note.save()
        await note.add_to_notebook(req.notebook_id)

        return NoteResponse(
            id=note.id or "",
            title=note.title,
            content=note.content,
            note_type=note.note_type,
            created=str(note.created),
            updated=str(note.updated),
        )
    except HTTPException:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Notebook or source not found")
    except OpenNotebookError:
        raise
    except Exception as e:
        logger.error(f"Error generating flashcards: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Error generating flashcards: {str(e)}"
        )
