from datetime import datetime

from pydantic import BaseModel, Field


# ---- Sections ----
class SectionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = ""
    order_index: int | None = None


class SectionUpdate(BaseModel):
    base_revision: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = None
    order_index: int | None = None
    chapter_id: str | None = None
    closed: bool | None = None


class SectionResponse(BaseModel):
    id: str
    chapter_id: str
    title: str
    content: str
    order_index: int
    revision: int
    archived_at: datetime | None = None
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SectionUploadResult(BaseModel):
    section_id: str
    file_id: str
    filename: str
    size_bytes: int
    inline: bool


# ---- Chapters ----
class ChapterCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    order_index: int | None = None


class ChapterUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    order_index: int | None = None
    closed: bool | None = None


class ChapterResponse(BaseModel):
    id: str
    subject_id: str
    title: str
    order_index: int
    closed_at: datetime | None = None
    sections: list[SectionResponse] = []

    model_config = {"from_attributes": True}


# ---- Subjects ----
class SubjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    icon: str | None = Field(default=None, max_length=16)


class SubjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    icon: str | None = Field(default=None, max_length=16)
    order_index: int | None = None


class SubjectListItem(BaseModel):
    id: str
    title: str
    description: str | None
    icon: str | None
    order_index: int
    chapter_count: int
    section_count: int
    updated_at: datetime


class SubjectDetail(BaseModel):
    id: str
    title: str
    description: str | None
    icon: str | None
    order_index: int
    created_at: datetime
    updated_at: datetime
    chapters: list[ChapterResponse] = []
    archived_sections: list[SectionResponse] = []

    model_config = {"from_attributes": True}


# ---- Search ----
class SearchHit(BaseModel):
    section_id: str
    section_title: str
    chapter_id: str
    chapter_title: str
    subject_id: str
    subject_title: str
    snippet: str


# ---- Chapter documents ----
class ChapterDocument(BaseModel):
    id: str
    filename: str
    content_type: str
    size_bytes: int
    storage_backend: str
    url: str
    module: str | None
    entity_id: str | None
    created_at: datetime
    checksum_sha256: str | None = None
    extension: str | None = None
    visibility: str = "private"
    section_id: str
    section_title: str
    chapter_id: str
    chapter_title: str


class ChapterDocumentsGroup(BaseModel):
    chapter_id: str
    chapter_title: str
    documents: list[ChapterDocument] = []
