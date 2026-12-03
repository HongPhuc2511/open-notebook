"""Helpers for naming reports and letting the AI revise them."""
import re

DEFAULT_TITLE = "New report"

# Character budget for grounding sources when revising a report
REPORT_REVISE_MAX_CHARS = 120_000

# The chat appends a <citations> JSON block; it must survive a revision as-is
CITATIONS_RE = re.compile(
    r"<citations\b[^>]*>[\s\S]*?(?:</citations\s*>|$)", re.IGNORECASE
)
_HEADING_RE = re.compile(r"^\s{0,3}#{1,3}\s+(.+?)\s*#*\s*$", re.MULTILINE)

REPORT_REVISE_PROMPT = """You are editing an existing report written in Markdown.
You get the CURRENT REPORT, the USER REQUEST, and optionally SOURCES.
Rules:
- Apply ONLY the changes the user asked for; keep all other text, headings and structure exactly as they are.
- Keep the SAME language and tone as the current report.
- Keep every existing citation link such as [1](citation:1) exactly as written. Never invent new citation numbers.
- New facts may only come from SOURCES (if given) or from the user request itself. Never invent data.
- Output ONLY the full updated report in Markdown. No code fences, no commentary."""


def _plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[*`~]", "", text).strip()


def derive_title(content: str, fallback: str = DEFAULT_TITLE, max_len: int = 120) -> str:
    """Use the first Markdown heading of the report as its title."""
    body = CITATIONS_RE.sub("", content or "")
    match = _HEADING_RE.search(body)
    if not match:
        return fallback
    title = _plain(match.group(1))
    if not title:
        return fallback
    if len(title) > max_len:
        title = title[: max_len - 1].rstrip() + "…"
    return title


def resolve_report_title(title: str, config: dict | None) -> str:
    """Keep a real title; replace the generic default with the content heading."""
    clean = (title or "").strip()
    if clean and clean.lower() != DEFAULT_TITLE.lower():
        return clean
    content = (config or {}).get("content")
    if isinstance(content, str) and content.strip():
        return derive_title(content, clean or DEFAULT_TITLE)
    return clean or DEFAULT_TITLE


def split_citations(content: str) -> tuple[str, str]:
    """Return (body without citations block, the citations block(s))."""
    blocks = [m.group(0).strip() for m in CITATIONS_RE.finditer(content)]
    body = CITATIONS_RE.sub("", content).strip()
    return body, "\n\n".join(blocks)


def join_citations(body: str, citations_block: str) -> str:
    body = body.strip()
    return f"{body}\n\n{citations_block}" if citations_block else body


def clean_report_output(text: str) -> str:
    """Drop code fences / stray citations block the model may have added."""
    text = CITATIONS_RE.sub("", text or "").strip()
    fence = re.match(r"^```[a-zA-Z]*\n([\s\S]*?)\n```$", text)
    if fence:
        text = fence.group(1).strip()
    return text
