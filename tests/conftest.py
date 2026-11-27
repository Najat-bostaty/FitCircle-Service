from datetime import datetime
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from fitcircle.booking import BookingEngine
from fitcircle.db import Repository
from fitcircle.main import app
from fitcircle.schemas import ExtractedRequest
from fitcircle.service import BookingService, TZ

ROOT = Path(__file__).parent.parent
FIXED_NOW = datetime(2026, 11, 26, 12, 0, tzinfo=TZ)


class FakeModel:
    def __init__(self, extractions):
        self.extractions = iter(extractions)

    def extract(self, customer_message, conversation_context):
        return ExtractedRequest(**next(self.extractions))

    def reply(self, payload):
        return f"mock:{payload['booking_result']['status']}"


def extracted(**values):
    base = dict(sport=None, area=None, date_expression=None, time_expression=None,
                duration_minutes=None, players=None, language="ar", intent="book", selected_option=None)
    return {**base, **values}


@pytest.fixture
def make_service():
    def factory(extractions, now=FIXED_NOW):
        repo = Repository(":memory:")
        return BookingService(repo, BookingEngine(repo, ROOT / "venues.json"), FakeModel(extractions), lambda: now)
    return factory


@pytest.fixture
def client_for(make_service):
    clients = []
    def factory(extractions):
        app.state.service = make_service(extractions)
        client = TestClient(app)
        clients.append(client)
        return client
    yield factory
    if hasattr(app.state, "service"):
        del app.state.service

