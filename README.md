# LLM Chat Interface Setup

## Running locally

```bash
python3 -m venv venv
source venv/bin/activate

cd backend
pip install -r requirements.txt
# create .env with: ANTHROPIC_API_KEY=sk-ant-...
uvicorn main:app --reload
```

In a second terminal:

```bash
cd frontend
pip install -r requirements.txt
streamlit run app.py
```

Visit `http://localhost:8501`.

## Running with Docker

```bash
docker-compose up --build
```

Visit `http://localhost:8501`. The backend is reachable at `http://localhost:8000` and the interactive API docs at `http://localhost:8000/docs`. Chat history in `backend/chat.db` is mounted as a volume, so it survives container rebuilds.

## Testing

Run with:

```bash
pytest tests/ -v
```

Six tests, each targeting a distinct requirement rather than a generic smoke test:

| Test | What it actually catches |
|---|---|
| `test_chat_invokes_stream_once` | The endpoint correctly calls the streaming API and returns the expected content with a 200 status. |
| `test_session_memory_persists_across_requests` | Asserts on the actual payload sent to the LLM on a second request — proves history is being assembled and passed correctly, not just that responses look plausible. |
| `test_messages_saved_to_db` | Both user and assistant messages are persisted, in the correct order, with correct roles — not just "something" is saved. |
| `test_empty_message_does_not_crash` | An empty message string doesn't produce a 500. |
| `test_malformed_request_returns_422` | A request missing the required `message` field is rejected by Pydantic validation rather than reaching application logic. |
| `test_llm_api_failure_does_not_corrupt_db` | If the LLM call raises an exception, the user's message that was already saved remains intact and the app doesn't crash uncontrollably. |