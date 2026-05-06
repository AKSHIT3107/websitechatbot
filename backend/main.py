"""
PageMind Backend – main.py
"""

import os
import logging

from dotenv import load_dotenv
_env_path = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(_env_path, override=True)

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator
import uvicorn

from rag import get_qa_chain_from_content, RAGException
from memory import get_memory, clear_memory

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s – %(message)s",
)
logger = logging.getLogger("pagemind")

_llm_provider = os.getenv("LLM_PROVIDER", "openai").lower()
if _llm_provider == "groq":
    _key = os.getenv("GROQ_API_KEY", "")
    if _key:
        logger.info("✅ GROQ_API_KEY loaded (starts with: %s...)", _key[:8])
    else:
        logger.warning("⚠️  GROQ_API_KEY is NOT set — check your .env file!")
else:
    _key = os.getenv("OPENAI_API_KEY", "")
    if _key:
        logger.info("✅ OPENAI_API_KEY loaded (starts with: %s...)", _key[:8])
    else:
        logger.warning("⚠️  OPENAI_API_KEY is NOT set — check your .env file!")

app = FastAPI(title="PageMind API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["*"],
)

BEARER_TOKEN = os.getenv("PAGEMIND_API_TOKEN", "")


class ChatRequest(BaseModel):
    url: str
    question: str
    session_id: str
    page_content: str

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("question")
    @classmethod
    def validate_question(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Question cannot be empty")
        if len(v) > 1000:
            raise ValueError("Question too long (max 1000 chars)")
        return v

    @field_validator("page_content")
    @classmethod
    def validate_content(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Page content is empty")
        return v

    @field_validator("session_id")
    @classmethod
    def validate_session(cls, v):
        v = v.strip()
        if not v or len(v) > 128:
            raise ValueError("Invalid session_id")
        return v


class ChatResponse(BaseModel):
    answer: str
    session_id: str


def check_auth(request: Request):
    if not BEARER_TOKEN:
        return
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer ") or auth[7:] != BEARER_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/")
async def root():
    return {"status": "ok", "service": "PageMind API v1.0.0"}

@app.get("/health")
async def health():
    provider = os.getenv("LLM_PROVIDER", "openai").lower()
    if provider == "groq":
        key_set = bool(os.getenv("GROQ_API_KEY", ""))
    else:
        key_set = bool(os.getenv("OPENAI_API_KEY", ""))
    return {"status": "healthy", "llm_provider": provider, "key_set": key_set}

@app.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request):
    check_auth(request)
    logger.info(
        "chat | session=%s | url=%s | content_len=%d | q=%s",
        payload.session_id, payload.url[:60],
        len(payload.page_content), payload.question[:80],
    )
    try:
        qa_chain = await get_qa_chain_from_content(payload.page_content)
        memory = get_memory(payload.session_id)
        history = memory.load_memory_variables({}).get("chat_history", [])

        result = await qa_chain.ainvoke({
            "query": payload.question,
            "chat_history": history,
        })

        answer = result.get("result") or result.get("answer") or "I couldn't find an answer."
        memory.save_context({"input": payload.question}, {"output": answer})
        return ChatResponse(answer=answer, session_id=payload.session_id)

    except RAGException as e:
        logger.warning("RAG error: %s", e)
        # Return the real error message to the frontend
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        # Log full traceback AND return real error to frontend for debugging
        logger.exception("Unexpected error in /chat")
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")


@app.delete("/session/{session_id}")
async def delete_session(session_id: str, request: Request):
    check_auth(request)
    clear_memory(session_id)
    return {"cleared": session_id}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
