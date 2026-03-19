from typing import Any

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=12000)


class TimelineEntry(BaseModel):
    type: str
    title: str
    detail: str
    payload: dict[str, Any] | None = None


class SourceItem(BaseModel):
    title: str
    url: str
    tool: str


class ResearchResponse(BaseModel):
    answer: str
    timeline: list[TimelineEntry]
    sources: list[SourceItem]


class StreamEvent(BaseModel):
    event: str
    data: dict[str, Any]
