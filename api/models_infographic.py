"""Pydantic contracts for the Infographic API."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

InfographicStatusValue = Literal[
    "draft", "generating", "review", "completed", "failed"
]

InfographicGenerationStatusValue = Literal[
    "pending", "running", "completed", "failed"
]


class InfographicCreate(BaseModel):
    notebook_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=300)
    description: str = ""
    config: dict[str, Any] = Field(default_factory=dict)
    source_refs: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("notebook_id", "title")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field cannot be empty")
        return value


class InfographicUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    description: str | None = None
    status: InfographicStatusValue | None = None
    config: dict[str, Any] | None = None
    content: dict[str, Any] | None = None
    source_refs: list[dict[str, Any]] | None = None
    validation_report: dict[str, Any] | None = None


class InfographicResponse(BaseModel):
    id: str
    notebook_id: str
    title: str
    description: str = ""
    status: InfographicStatusValue = "draft"
    config: dict[str, Any] = Field(default_factory=dict)
    content: dict[str, Any] = Field(default_factory=dict)
    source_refs: list[dict[str, Any]] = Field(default_factory=list)
    validation_report: dict[str, Any] = Field(default_factory=dict)
    current_version: int = 1
    created: str = ""
    updated: str = ""


class InfographicVersionResponse(BaseModel):
    id: str
    infographic_id: str
    version: int
    snapshot: dict[str, Any] = Field(default_factory=dict)
    change_summary: str = ""
    created: str = ""


class InfographicGenerationCreate(BaseModel):
    config: dict[str, Any] = Field(default_factory=dict)


class InfographicGenerationUpdate(BaseModel):
    status: InfographicGenerationStatusValue | None = None
    error: str | None = None
    result_metadata: dict[str, Any] | None = None


class InfographicGenerationResponse(BaseModel):
    id: str
    infographic_id: str
    status: InfographicGenerationStatusValue = "pending"
    config: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    result_metadata: dict[str, Any] = Field(default_factory=dict)
    created: str = ""
    updated: str = ""
