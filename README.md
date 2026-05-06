# PageMind – Chat with Any Website

> AI-powered Chrome extension that lets you ask questions about any webpage using a RAG (Retrieval-Augmented Generation) pipeline.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Chrome Extension (Manifest V3)                                  │
│                                                                  │
│  content.js → injects floating chat widget into every page       │
│  styles.css → scoped widget styles (won't break host pages)      │
│                                                                  │
│  On user question:                                               │
│    POST /chat { url, question, session_id }                      │
└─────────────────────┬───────────────────────────────────────────┘
                       │ HTTP (localhost:8000 in dev)
┌─────────────────────▼───────────────────────────────────────────┐
│  FastAPI Backend (main.py)                                       │
│                                                                  │
│  /chat endpoint                                                  │
│    │                                                             │
│    ├── Input validation (pydantic)                               │
│    ├── Auth check (optional bearer token)                        │
│    │                                                             │
│    ├── rag.py → get_qa_chain(url)                                │
│    │     ├── Cache HIT? → return cached chain instantly          │
│    │     └── Cache MISS?                                         │
│    │           ├── aiohttp: fetch page HTML                      │
│    │           ├── BeautifulSoup: strip noise, extract text      │
│    │           ├── RecursiveCharacterTextSplitter: chunk text    │
│    │           ├── OpenAI Embeddings → FAISS index               │
│    │           └── RetrievalQA chain (cached in memory)         │
│    │                                                             │
│    └── memory.py → get_memory(session_id)                        │
│          └── ConversationBufferWindowMemory per session          │
└─────────────────────────────────────────────────────────────────┘
```

---

## Project Structure

```
website-chat-extension/
├── extension/
│   ├── manifest.json      # Chrome Manifest V3
│   ├── content.js         # Widget injection + API calls
│   └── styles.css         # Scoped widget styles
│
└── backend/
    ├── main.py            # FastAPI app + /chat endpoint
    ├── rag.py             # RAG pipeline with URL caching
    ├── memory.py          # Session memory management
    ├── requirements.txt   # Python dependencies
    └── .env.example       # Environment variable template
```

---

## Backend Setup

### Prerequisites

- Python 3.10+
- An [OpenAI API key](https://platform.openai.com/api-keys)

### 1. Install dependencies

```bash
cd backend

# Create and activate virtual environment (recommended)
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# Install packages
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set your key:

```ini
OPENAI_API_KEY=sk-...your-actual-key...
```

### 3. Start the server

```bash
# Development (auto-reload on changes)
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Production
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

Server runs at: **http://localhost:8000**

Verify with: `curl http://localhost:8000/health`

---

## Extension Installation

### 1. Load unpacked extension in Chrome

1. Open Chrome and go to `chrome://extensions/`
2. Enable **"Developer mode"** (top-right toggle)
3. Click **"Load unpacked"**
4. Select the `extension/` folder from this project
5. The extension is now active on all websites

### 2. Verify the backend URL

In `extension/content.js`, line 9:

```js
const API_BASE = "http://localhost:8000"; // Change for production
```

Make sure this matches where your backend is running.

---

## Testing

### Test the backend directly

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://en.wikipedia.org/wiki/Artificial_intelligence",
    "question": "What is artificial intelligence?",
    "session_id": "test_session_001"
  }'
```

Expected response:
```json
{
  "answer": "Artificial intelligence (AI) is ...",
  "session_id": "test_session_001"
}
```

### Test the extension

1. Navigate to any public webpage (e.g., a Wikipedia article, news site, product page)
2. The PageMind chat widget appears in the bottom-right corner
3. Type a question about the page content
4. The AI responds based on what's on the page

---

## Features

| Feature | Status |
|---------|--------|
| Floating chat widget (bottom-right) | ✅ |
| Minimise / restore / close widget | ✅ |
| URL caching (no re-embedding same page) | ✅ |
| Session conversation memory | ✅ |
| Input validation (backend) | ✅ |
| Large page truncation | ✅ |
| Fetch timeout handling | ✅ |
| Typing indicator | ✅ |
| Auto-scroll on new messages | ✅ |
| Auto-resize textarea | ✅ |
| Optional bearer token auth | ✅ |
| CORS configured | ✅ |
| Manifest V3 | ✅ |

---

## Configuration Reference

All values can be set in the `.env` file.

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | *(required)* | Your OpenAI key |
| `LLM_MODEL` | `gpt-4o-mini` | Chat model for answers |
| `EMBED_MODEL` | `text-embedding-3-small` | Embedding model |
| `LLM_TEMPERATURE` | `0.1` | Answer creativity (0–1) |
| `CHUNK_SIZE` | `1000` | Text chunk size in chars |
| `CHUNK_OVERLAP` | `150` | Overlap between chunks |
| `MAX_PAGE_CHARS` | `150000` | Max page text to process |
| `FETCH_TIMEOUT` | `15` | Page fetch timeout (secs) |
| `CACHE_TTL_SECONDS` | `3600` | URL cache TTL (secs) |
| `PAGEMIND_API_TOKEN` | *(empty)* | Optional bearer token auth |

---

## Production Deployment

### Backend (e.g., Railway, Render, AWS EC2)

```bash
# Set environment variables on your platform, then:
uvicorn main:app --host 0.0.0.0 --port $PORT --workers 2
```

### Extension

1. Update `API_BASE` in `content.js` to your production URL:
   ```js
   const API_BASE = "https://your-api.example.com";
   ```
2. Package the extension: `zip -r pagemind.zip extension/`
3. Submit to the [Chrome Web Store](https://chrome.google.com/webstore/devconsole/)

---

## Known Limitations

- **Requires login pages**: Pages behind authentication cannot be fetched by the backend.
- **JavaScript-heavy SPAs**: The backend fetches static HTML; dynamic content rendered after JS execution may be incomplete. (Future: add Playwright headless browser support.)
- **Rate limits**: OpenAI API rate limits apply. Cache helps significantly.
- **In-memory store**: FAISS indexes and session memory are in RAM. Restart clears them. (Future: persist to Redis/Pinecone for scale.)

---

## License

MIT
