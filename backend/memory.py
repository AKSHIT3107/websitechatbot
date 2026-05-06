"""
PageMind Backend – memory.py
Per-session conversation memory using LangChain's ConversationBufferWindowMemory.
"""

import logging
import time
from threading import Lock

from langchain.memory import ConversationBufferWindowMemory

logger = logging.getLogger("pagemind.memory")

# ─── Config ───────────────────────────────────────────────────────────────────
MAX_WINDOW_TURNS = 10        # Keep last N turns in memory
SESSION_TTL      = 3600      # Expire sessions after 1 hour of inactivity (seconds)
MAX_SESSIONS     = 1000      # Safety cap on concurrent sessions

# ─── Store ────────────────────────────────────────────────────────────────────
# key: session_id → {"memory": ConversationBufferWindowMemory, "last_used": float}
_sessions: dict[str, dict] = {}
_lock = Lock()


# ─── Public API ───────────────────────────────────────────────────────────────
def get_memory(session_id: str) -> ConversationBufferWindowMemory:
    """
    Retrieve existing memory for a session, or create a new one.
    Also runs periodic cleanup of expired sessions.
    """
    with _lock:
        _cleanup_expired()

        if session_id in _sessions:
            _sessions[session_id]["last_used"] = time.time()
            return _sessions[session_id]["memory"]

        # Create new session
        if len(_sessions) >= MAX_SESSIONS:
            _evict_oldest()

        memory = ConversationBufferWindowMemory(
            k=MAX_WINDOW_TURNS,
            memory_key="chat_history",
            return_messages=True,
            human_prefix="User",
            ai_prefix="PageMind",
        )
        _sessions[session_id] = {
            "memory": memory,
            "last_used": time.time(),
        }
        logger.info("New session created: %s | total_sessions=%d", session_id, len(_sessions))
        return memory


def clear_memory(session_id: str) -> bool:
    """Delete memory for a specific session. Returns True if it existed."""
    with _lock:
        if session_id in _sessions:
            del _sessions[session_id]
            logger.info("Session cleared: %s", session_id)
            return True
        return False


def session_stats() -> dict:
    """Return stats about active sessions (for monitoring)."""
    with _lock:
        now = time.time()
        return {
            "active_sessions": len(_sessions),
            "sessions": [
                {
                    "id": sid[:12] + "…",
                    "idle_seconds": round(now - s["last_used"]),
                    "turns": len(s["memory"].chat_memory.messages) // 2,
                }
                for sid, s in _sessions.items()
            ],
        }


# ─── Internal helpers ─────────────────────────────────────────────────────────
def _cleanup_expired():
    """Remove sessions that have been idle longer than SESSION_TTL. Must hold _lock."""
    now = time.time()
    expired = [
        sid for sid, s in _sessions.items()
        if (now - s["last_used"]) > SESSION_TTL
    ]
    for sid in expired:
        del _sessions[sid]
    if expired:
        logger.info("Expired %d session(s)", len(expired))


def _evict_oldest():
    """Evict the single oldest session when at capacity. Must hold _lock."""
    if not _sessions:
        return
    oldest_sid = min(_sessions, key=lambda k: _sessions[k]["last_used"])
    del _sessions[oldest_sid]
    logger.warning("Evicted oldest session due to capacity: %s", oldest_sid)
