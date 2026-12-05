from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: Optional[str] = Field(default=None, max_length=100)

    @field_validator("message")
    @classmethod
    def non_blank(cls, value):
        if not value.strip():
            raise ValueError("Please enter a question.")
        return value.strip()

class Source(BaseModel):
    id: str
    category: str
    subcategory: str
    source_title: str
    source_url: str
    applicant_group: Optional[str] = None
    applicable_year: Optional[str] = None
    evidence_type: Optional[str] = None
    document_id: Optional[str] = None
    section: Optional[str] = None

AnswerStatus = Literal['answered', 'partial', 'insufficient_evidence']


class AnswerPart(BaseModel):
    topic: str
    title: str
    question: str
    phase: Optional[str] = None
    dimension: Optional[str] = None
    status: AnswerStatus
    answer: str
    sources: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    response: str
    success: bool = True
    sources: list[Source] = Field(default_factory=list)
    matched: bool = False
    answer_mode: Literal["faq", "document", "generated", "fallback", "composite"] = "fallback"
    answer_status: AnswerStatus = 'insufficient_evidence'
    parts: list[AnswerPart] = Field(default_factory=list)
    retrieval: dict[str, int] = Field(default_factory=dict)
    error: Optional[str] = None

