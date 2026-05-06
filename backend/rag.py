"""
PageMind Backend – rag.py
Supports OpenAI OR Groq (free) as the LLM/embedding provider.
Set LLM_PROVIDER=groq in your .env to use Groq for free.
"""

import asyncio
import hashlib
import logging
import os
import re
import time

from dotenv import load_dotenv
_env_path = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(_env_path, override=True)

from langchain.chains import RetrievalQA
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain.prompts import PromptTemplate

logger = logging.getLogger("pagemind.rag")


class RAGException(Exception):
    pass


# ─── Config ───────────────────────────────────────────────────────────────────
OPENAI_API_KEY  = os.getenv("OPENAI_API_KEY", "")
GROQ_API_KEY    = os.getenv("GROQ_API_KEY", "")
LLM_PROVIDER    = os.getenv("LLM_PROVIDER", "openai").lower()  # "openai" or "groq"
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))
CHUNK_SIZE      = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP   = int(os.getenv("CHUNK_OVERLAP", "150"))
CACHE_TTL       = int(os.getenv("CACHE_TTL_SECONDS", "3600"))

_chain_cache: dict[str, dict] = {}


def _content_key(content: str) -> str:
    return hashlib.sha256(content[:50000].encode()).hexdigest()

def _is_valid(entry: dict) -> bool:
    return (time.time() - entry["cached_at"]) < CACHE_TTL


# ─── LLM + Embeddings factory ────────────────────────────────────────────────
def get_llm():
    if LLM_PROVIDER == "groq":
        if not GROQ_API_KEY:
            raise RAGException(
                "GROQ_API_KEY is not set. Get a free key at https://console.groq.com"
            )
        from langchain_groq import ChatGroq
        return ChatGroq(
            model="llama-3.1-8b-instant",
            temperature=LLM_TEMPERATURE,
            groq_api_key=GROQ_API_KEY,
            max_tokens=800,
        )
    else:
        if not OPENAI_API_KEY:
            raise RAGException(
                "OPENAI_API_KEY is not set. Add billing at https://platform.openai.com/settings/billing"
            )
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            temperature=LLM_TEMPERATURE,
            openai_api_key=OPENAI_API_KEY,
            max_tokens=800,
        )


def get_embeddings():
    """
    Embeddings: always use OpenAI if available, else fall back to
    a free local HuggingFace model (no API key needed).
    """
    if OPENAI_API_KEY:
        from langchain_openai import OpenAIEmbeddings
        return OpenAIEmbeddings(
            model=os.getenv("EMBED_MODEL", "text-embedding-3-small"),
            openai_api_key=OPENAI_API_KEY,
        )
    else:
        # Free local embeddings — no API key required
        logger.info("No OpenAI key — using free local HuggingFace embeddings")
        from langchain_community.embeddings import HuggingFaceEmbeddings
        return HuggingFaceEmbeddings(
            model_name="all-MiniLM-L6-v2",
            model_kwargs={"device": "cpu"},
        )


# ─── Pipeline steps ───────────────────────────────────────────────────────────
def clean_text(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = text.strip()
    if not text:
        raise RAGException("No readable content found on this page.")
    MAX = 120000
    if len(text) > MAX:
        text = text[:MAX] + "\n\n[Content truncated.]"
    logger.info("Content ready: %d chars", len(text))
    return text


def chunk_text(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_text(text)
    logger.info("Split into %d chunks", len(chunks))
    return chunks


def build_vector_store(chunks: list[str]) -> FAISS:
    embeddings = get_embeddings()
    vs = FAISS.from_texts(chunks, embeddings)
    logger.info("FAISS index built with %d vectors", len(chunks))
    return vs


RAG_PROMPT = PromptTemplate(
    input_variables=["context", "question"],
    template="""You are PageMind, an AI assistant that answers questions about web pages.
Use ONLY the context below to answer. If the answer isn't there, say so clearly.
Be concise, accurate, and helpful.

Page content:
{context}

Question: {question}

Answer:""",
)


def build_qa_chain(vector_store: FAISS) -> RetrievalQA:
    llm = get_llm()
    retriever = vector_store.as_retriever(search_type="similarity", search_kwargs={"k": 5})
    return RetrievalQA.from_chain_type(
        llm=llm,
        chain_type="stuff",
        retriever=retriever,
        chain_type_kwargs={"prompt": RAG_PROMPT},
        return_source_documents=False,
    )


# ─── Public API ───────────────────────────────────────────────────────────────
async def get_qa_chain_from_content(page_content: str) -> RetrievalQA:
    key = _content_key(page_content)

    if key in _chain_cache and _is_valid(_chain_cache[key]):
        logger.info("Cache HIT (%s…)", key[:12])
        return _chain_cache[key]["chain"]

    logger.info("Cache MISS – building pipeline (%s…)", key[:12])
    text = clean_text(page_content)
    chunks = chunk_text(text)

    if not chunks:
        raise RAGException("Could not extract usable content from this page.")

    vector_store = await asyncio.get_event_loop().run_in_executor(
        None, build_vector_store, chunks
    )
    chain = build_qa_chain(vector_store)
    _chain_cache[key] = {"chain": chain, "cached_at": time.time()}
    logger.info("Pipeline cached | total: %d", len(_chain_cache))
    return chain
