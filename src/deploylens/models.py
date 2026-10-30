from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_FILE_BYTES = 200_000
MAX_BUNDLE_BYTES = 1_000_000


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceFile(Model):
    name: str = Field(min_length=1, max_length=128)
    content: str = Field(min_length=1, max_length=MAX_FILE_BYTES)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if any(char in value for char in ("/", "\\", "\x00", "\n", "\r")):
            raise ValueError("Use a filename, without directories or control characters.")
        if not value.lower().endswith((".json", ".yaml", ".yml", ".log", ".txt")):
            raise ValueError("Supported file types: .json, .yaml, .yml, .log, .txt")
        return value

    @field_validator("content")
    @classmethod
    def validate_size(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError("Each file must be at most 200,000 UTF-8 bytes.")
        return value


class IncidentRequest(Model):
    title: str = Field(default="Untitled investigation", min_length=1, max_length=160)
    files: list[SourceFile] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def validate_bundle(self):
        if len({file.name for file in self.files}) != len(self.files):
            raise ValueError("Filenames must be unique within a bundle.")
        if sum(len(file.content.encode("utf-8")) for file in self.files) > MAX_BUNDLE_BYTES:
            raise ValueError("The bundle must be at most 1,000,000 UTF-8 bytes.")
        return self


class Evidence(Model):
    source: str
    location: str
    excerpt: str


class Finding(Model):
    rule: str
    title: str
    severity: Literal["critical", "warning", "info"]
    resource: str
    container: str | None = None
    observation: str
    hypothesis: str
    checks: list[str]
    evidence: list[Evidence]


class TimelineEntry(Model):
    timestamp: datetime | None = None
    resource: str
    summary: str
    evidence: Evidence


class SourceSummary(Model):
    name: str
    kind: str
    bytes: int
    resources: int = 0


class Incident(Model):
    id: str
    title: str
    created_at: datetime
    summary: str
    findings: list[Finding]
    timeline: list[TimelineEntry]
    sources: list[SourceSummary]
    warnings: list[str]
    engine_version: str = "0.1.0"
