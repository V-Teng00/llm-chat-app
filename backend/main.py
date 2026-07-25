from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from anthropic import Anthropic
from db import SessionLocal, Message
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()
client = Anthropic()

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

def get_history(session_id: str):
    db = SessionLocal()
    rows = db.query(Message).filter_by(session_id=session_id).order_by(Message.id).all()
    db.close()
    return [{"role": r.role, "content": r.content} for r in rows]

def save_message(session_id: str, role: str, content: str):
    db = SessionLocal()
    db.add(Message(session_id=session_id, role=role, content=content))
    db.commit()
    db.close()

@app.post("/chat")
async def chat(req: ChatRequest):
    save_message(req.session_id, "user", req.message)
    history = get_history(req.session_id)

    def event_stream():
        full_response = ""
        try:
            with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                messages=history,
            ) as stream:
                for text in stream.text_stream:
                    full_response += text
                    yield text
            save_message(req.session_id, "assistant", full_response)
        except Exception as e:
            yield f"\n[Error: failed to get response from LLM]"

    return StreamingResponse(event_stream(), media_type="text/plain")