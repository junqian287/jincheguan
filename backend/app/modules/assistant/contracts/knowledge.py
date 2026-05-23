from pydantic import BaseModel, Field


class AssistantKnowledgeArticleOut(BaseModel):
    key: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    source: str


class AssistantKnowledgeListResponse(BaseModel):
    items: list[AssistantKnowledgeArticleOut]


class AssistantKnowledgeUpsert(BaseModel):
    key: str | None = Field(default=None, max_length=80)
    title: str = Field(..., min_length=1, max_length=120)
    content: str = Field(..., min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=20)
