from fastapi import Depends, FastAPI, HTTPException, Request
from .booking import BookingEngine
from .config import Settings
from .db import Repository
from .model import GroqModelClient, ModelConfigurationError
from .schemas import AssistantInput, AssistantResponse
from .service import BookingService

app = FastAPI(title="FitCircle Booking Assistant", version="1.0.0")


def build_service(settings=None):
    settings = settings or Settings()
    model = GroqModelClient(settings.groq_api_key, settings.groq_model, settings.extract_prompt_path.read_text(encoding="utf-8"), settings.reply_prompt_path.read_text(encoding="utf-8"))
    repo = Repository(settings.database_path)
    return BookingService(repo, BookingEngine(repo, settings.venues_path), model)


def get_service(request: Request):
    if hasattr(request.app.state, "service"):
        return request.app.state.service
    try:
        request.app.state.service = build_service()
        return request.app.state.service
    except ModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/booking-assistant", response_model=AssistantResponse)
def booking_assistant(body: AssistantInput, service: BookingService = Depends(get_service)):
    try:
        return service.handle(body.conversation_id, body.message)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

