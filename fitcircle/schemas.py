from typing import Literal
from pydantic import BaseModel, ConfigDict

Intent = Literal["book", "check_availability", "provide_details", "accept_offer", "decline_offer", "unknown"]
Status = Literal["confirmed", "available_options", "alternatives", "needs_clarification", "unavailable", "declined"]


class ExtractedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sport: str | None
    area: str | None
    date_expression: str | None
    time_expression: str | None
    duration_minutes: int | None
    players: int | None
    language: Literal["ar", "en", "mixed"]
    intent: Intent
    selected_option: str | None


class AssistantInput(BaseModel):
    conversation_id: str
    message: str


class EffectiveRequest(BaseModel):
    sport: str | None = None
    area: str | None = None
    date: str | None = None
    start_time: str | None = None
    duration_minutes: int | None = None
    players: int | None = None
    language: Literal["ar", "en", "mixed"] = "ar"


class AssistantResponse(BaseModel):
    conversation_id: str
    request: EffectiveRequest
    status: Status
    details: dict
    reply: str

