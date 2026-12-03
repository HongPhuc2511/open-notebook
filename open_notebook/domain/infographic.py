"""First-class Infographic artifact domain models."""

from typing import Any, ClassVar, Literal

from pydantic import Field, field_validator

from open_notebook.database.repository import repo_query
from open_notebook.domain.base import ObjectModel
from open_notebook.exceptions import InvalidInputError

InfographicStatus = Literal[
    "draft",
    "generating",
    "review",
    "completed",
    "failed",
]

InfographicGenerationStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
]


class Infographic(ObjectModel):
    """Persisted infographic artifact belonging to a Notebook."""

    table_name: ClassVar[str] = "infographic"

    notebook_id: str
    title: str
    description: str = ""
    status: InfographicStatus = "draft"
    config: dict[str, Any] = Field(default_factory=dict)
    content: dict[str, Any] = Field(default_factory=dict)
    source_refs: list[dict[str, Any]] = Field(default_factory=list)
    validation_report: dict[str, Any] = Field(default_factory=dict)
    current_version: int = 1

    @field_validator("notebook_id", "title")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise InvalidInputError("notebook_id and title cannot be empty")
        return value

    @classmethod
    async def for_notebook(cls, notebook_id: str) -> list["Infographic"]:
        rows = await repo_query(
            """
            SELECT * FROM infographic
            WHERE notebook_id = $notebook_id
            ORDER BY updated DESC
            """,
            {"notebook_id": notebook_id},
        )
        return [cls(**row) for row in rows or []]

    async def delete_with_children(self) -> None:
        if not self.id:
            raise InvalidInputError(
                "Cannot delete an infographic without an ID"
            )

        params = {"infographic_id": self.id}
        for table in ("infographic_generation", "infographic_version"):
            await repo_query(
                f"DELETE FROM {table} WHERE infographic_id = $infographic_id",
                params,
            )
        await self.delete()


class InfographicVersion(ObjectModel):
    """Immutable snapshot of an infographic at a specific version."""

    table_name: ClassVar[str] = "infographic_version"

    infographic_id: str
    version: int
    snapshot: dict[str, Any]
    change_summary: str = ""


class InfographicGeneration(ObjectModel):
    """Tracks one generation attempt for an infographic."""

    table_name: ClassVar[str] = "infographic_generation"
    nullable_fields: ClassVar[set[str]] = {"error"}

    infographic_id: str
    status: InfographicGenerationStatus = "queued"
    config: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    result_metadata: dict[str, Any] = Field(default_factory=dict)
