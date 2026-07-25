import os
import sys

# Point tests at an isolated DB BEFORE importing anything that touches it
os.environ["DATABASE_URL"] = "sqlite:///test_chat.db"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from main import app
from db import engine, Base, SessionLocal, Message

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    """Wipe the test DB before every test so tests don't leak state into each other."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


def mock_stream(response_text="Hello there"):
    """Builds a fake context manager that mimics client.messages.stream().
    Yields word-chunks WITH trailing spaces preserved, so concatenation
    reconstructs the original text exactly."""
    words = response_text.split(" ")
    chunks = [w + " " for w in words[:-1]] + [words[-1]]  # no trailing space on last word
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.text_stream = iter(chunks)
    mock_ctx.__exit__.return_value = False
    return mock_ctx


@patch("main.client")
def test_session_memory_persists_across_requests(mock_client):
    """Second request's history sent to the LLM must include the first exchange."""
    mock_client.messages.stream.return_value = mock_stream("42")
    with client.stream("POST", "/chat", json={"message": "My favorite number is 42"}) as r:
        list(r.iter_text())

    mock_client.messages.stream.return_value = mock_stream("Your favorite number is 42")
    with client.stream("POST", "/chat", json={"message": "What is my favorite number?"}) as r:
        list(r.iter_text())

    # Assert on what was actually sent to the LLM, not just the reply text
    second_call_kwargs = mock_client.messages.stream.call_args_list[1].kwargs
    sent_messages = second_call_kwargs["messages"]
    assert any("42" in m["content"] for m in sent_messages if m["role"] == "user")
    assert len(sent_messages) == 3  # user1, assistant1, user2


@patch("main.client")
def test_messages_saved_to_db(mock_client):
    """Both user and assistant messages should be persisted, in order, with correct roles."""
    mock_client.messages.stream.return_value = mock_stream("Hi back")
    with client.stream("POST", "/chat", json={"message": "Hello"}) as r:
        list(r.iter_text())

    db = SessionLocal()
    rows = db.query(Message).order_by(Message.id).all()
    db.close()

    assert len(rows) == 2
    assert rows[0].role == "user" and rows[0].content == "Hello"
    assert rows[1].role == "assistant" and rows[1].content == "Hi back"


def test_empty_message_does_not_crash():
    """Empty string message should not cause a 500 — should be handled gracefully."""
    with patch("main.client") as mock_client:
        mock_client.messages.stream.return_value = mock_stream("")
        response = client.post("/chat", json={"message": ""})
        assert response.status_code != 500


def test_malformed_request_returns_422():
    """Missing required 'message' field should trigger FastAPI/Pydantic validation error."""
    response = client.post("/chat", json={"session_id": "default"})
    assert response.status_code == 422


@patch("main.client")
def test_llm_api_failure_does_not_corrupt_db(mock_client):
    """If the Anthropic API call raises, the user's message should still be saved,
    and the app should not crash uncontrollably."""
    mock_client.messages.stream.side_effect = Exception("API timeout")

    try:
        with client.stream("POST", "/chat", json={"message": "Will this fail?"}) as r:
            list(r.iter_text())
    except Exception:
        pass  # streaming error surfacing as client-side exception is acceptable here

    db = SessionLocal()
    rows = db.query(Message).all()
    db.close()
    assert len(rows) >= 1
    assert rows[0].content == "Will this fail?"
    
@patch("main.client")
def test_chat_invokes_stream_once(mock_client):
    """Verifies the endpoint correctly invokes streaming and returns 200 with the
    full expected content. NOTE: true byte-level streaming (multiple HTTP chunks)
    is verified manually via `curl -N` — Starlette's TestClient collapses SSE
    chunks since it doesn't use a real transport layer, so it can't observe this."""
    mock_client.messages.stream.return_value = mock_stream("This is a streamed reply")

    with client.stream("POST", "/chat", json={"message": "Hi"}) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert body == "This is a streamed reply"