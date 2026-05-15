from typing import Any

from pydantic import BaseModel, Field


class ProtocolLookupRequest(BaseModel):
    question: str
    worker_role: str = "ASHA"
    session_id: str = "local-session"
    language: str = "english"


class ProtocolLookupResponse(BaseModel):
    answer: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    found: bool
    data_sources: list[str] = Field(default_factory=list)


class ProtocolVoiceLookupResponse(ProtocolLookupResponse):
    transcript: str


class VoiceRecordResponse(BaseModel):
    patient_record: dict[str, Any]
    follow_up_question: str | None = None
    needs_review: bool = False
    transcript: str


class ReferralGuidanceRequest(BaseModel):
    symptoms: str
    worker_role: str = "ASHA"
    patient_context: dict[str, Any] = Field(default_factory=dict)
    session_id: str = "local-session"
    language: str = "english"


class ReferralGuidanceResponse(BaseModel):
    decision: str
    reason: str
    action: str | None = None


class ReferralVoiceGuidanceResponse(ReferralGuidanceResponse):
    transcript: str


class ErrorResponse(BaseModel):
    detail: str
