# PlacementPilot - AI Placement & Interview Copilot (Multi-Agent RAG)

100% free, local-first. Needs only **Docker Desktop** (8 GB RAM, no GPU is fine).

## 1. Free-tool audit
| Feature | Tool chosen | Cost | Needs API key? | Limits | Fallback |
|---|---|---|---|---|---|
| LLM | Ollama (llama3.2:3b) local | Free | No | Slow on CPU (10-60 s/answer) | Rule-based scoring/rewrite if model is down |
| LLM (optional) | Groq free tier | Free, no card | Yes (optional) | Rate limits | Ollama |
| IBM Granite | Disabled stub | n/a | n/a | not implemented | Ollama |
| Database | PostgreSQL 16 (Docker) | Free | No | local only | SQLite in tests |
| Vector DB | ChromaDB embedded + volume | Free | No | local only | keyword ranking |
| Embeddings | sentence-transformers MiniLM | Free | No | ~90 MB download once | skill-overlap only |
| Parsing / OCR | PyMuPDF, pdfplumber, python-docx, BeautifulSoup, Tesseract | Free | No | OCR quality varies | warning shown |
| NLP | spaCy en_core_web_sm | Free | No | English only | word frequency |
| Export | Jinja2 + python-docx + WeasyPrint | Free | No | PDF needs system libs (in Docker) | DOCX |
| Jobs | Remotive, Arbeitnow, RemoteOK, The Muse | Free | No | rate limits, mostly remote/global jobs | cached + search links |
| Jobs | Adzuna | Free | Yes (free key) | India coverage via `ADZUNA_COUNTRY=in` | skipped if no key |
| Job sites | LinkedIn/Naukri/Indeed/Internshala | Free | No | **links only, no scraping** | - |
| GitHub analyzer | GitHub public REST API | Free | Optional token | 60 req/h without token | friendly error |
| LinkedIn analyzer | User-pasted text only | Free | No | no scraping | - |
| Alerts | APScheduler + Telegram Bot API + Gmail SMTP | Free | Optional | Gmail needs app password | in-app notifications |
| Voice | Browser Web Speech API | Free | No | Chrome/Edge best; Chrome sends audio to Google | type the answer; optional local faster-whisper |
| Frontend | React, Vite, Tailwind, Recharts | Free | No | - | - |

**Removed features:** none. **Honest deviations:** (1) ChromaDB runs embedded in the backend (not a separate container) to avoid version mismatches; (2) Alembic migration 0001 creates tables from the models; (3) only the resume pipeline is a LangGraph graph - the interview, jobs and alert "agents" are service modules that log their steps; (4) Granite is a stub; (5) no login system: one browser profile = one student.

## 2. Setup (step by step)
1. Install **Docker Desktop** (Windows/Mac) or Docker Engine + compose plugin (Linux). Start it.
2. Open this folder in VS Code (`File > Open Folder`), open a terminal (Terminal > New Terminal).
3. Create your env file: Mac/Linux `cp .env.example .env` - Windows `copy .env.example .env`.
4. Start everything: `docker compose up --build` (first time: 10-20 min, downloads ~3-4 GB).
5. In a **second terminal** pull the small model (once): `docker compose exec ollama ollama pull llama3.2:3b`
   (even lighter: `llama3.2:1b`, then set `OLLAMA_MODEL=llama3.2:1b` in `.env` and `docker compose up -d backend`).
6. Open **http://localhost:5173**. API docs: http://localhost:8000/docs. Health: http://localhost:8000/health

Stop: `Ctrl+C`, then `docker compose down` (data stays; `docker compose down -v` wipes it).

## 3. Folder structure
```
placementpilot/
  docker-compose.yml  .env.example  README.md
  backend/  Dockerfile  requirements.txt  alembic/ (migrations)
    app/  main.py config.py db.py models.py llm.py skills.py
          parsing.py ats.py rewrite.py export.py        (resume)
          jobs.py matching.py alerts.py                 (jobs)
          interview.py memory.py rag.py roadmap.py profile.py
          routes_resume.py routes_jobs.py routes_interview.py
          agents/graph.py                               (LangGraph pipeline)
          data/ question_bank.json companies.json courses.json notes/*.md
    tests/
  frontend/ src/ App.jsx api.js i18n.js pages/ components/
```

## 4. Architecture
```mermaid
flowchart LR
  UI[React UI] --> API[FastAPI]
  API --> G[LangGraph pipeline]
  G --> A1[Orchestrator] --> A2[Ingestion] --> A3[Analysis] --> A4{Goal fit?}
  A4 -- mismatch --> A5[Rewrite proposal] --> H[[Human approval]] --> A6[Apply] --> A7[Job match]
  A4 -- ok --> A7
  H -- declined --> A8[Recommend as-is]
  API --> I[Interview agent] <--> M[(student_weak_topics)]
  I --> R[RAG: ChromaDB]
  API --> DB[(PostgreSQL)]
  API --> LLM[Ollama / Groq]
  API --> J[Free job APIs]
```

## 5. Demo script (for your professor)
1. Create profile, choose **Hinglish**. Upload a resume (try a scanned PDF too). Show ATS score + "what is wrong".
2. **Resume tab > Improve my resume**: show the diff, tick one change, edit the text, Apply. Show new ATS score and the Agent activity log. Nothing changes without your click.
3. **Jobs tab**: pick *ML Engineer* with a resume that lacks ML skills -> mismatch banner. Click "Keep my resume as is" to show the as-is path. Save a job to the tracker, drag it to Applied.
4. **Memory demo**: Interview > Technical > Start. When asked about *normalization*, answer badly: "it organizes tables". See the score and "marked as weak". Click Finish.
5. Start a **new** session: the banner says *I remember you struggled with: dbms normalization* and it asks about normalization first.
6. Show **Dashboard** charts (weak topics, session trend, ATS history, funnel).
7. Try the voice button (Chrome), then open **Profiles** and analyze a GitHub username.

## 6. Tests
`cd backend && pip install -r requirements.txt && pytest -q`  (works without Ollama - tests the fallbacks).
Inside Docker: `docker compose exec backend pytest -q`

## 7. Troubleshooting
| Problem | Fix |
|---|---|
| "AI model unreachable... Used rule-based fallback" | Run step 5 (pull the model). Check http://localhost:8000/health |
| First answers very slow | Normal on CPU. Use `llama3.2:1b` or a free Groq key |
| Docker out of memory | Docker Desktop > Settings > Resources: give 6 GB; close the browser tabs |
| Port in use | Change the left port in `docker-compose.yml` |
| PDF export fails | Use DOCX, or rebuild: `docker compose build backend` |
| Hindi OCR missing text | Tesseract Hindi pack is installed in Docker; scans must be clear |
| Voice not working | Use Chrome/Edge, allow the microphone, or type |
| Jobs list empty | A source may be down; use the generated search links. Add free Adzuna key for India |
| GitHub rate limit | Add `GITHUB_TOKEN` in `.env` |
| Pending approval lost | The graph state is in memory; restart = click Improve again |
| Windows: `docker compose` errors | Enable WSL2 in Docker Desktop settings |

## 8. Known limits (be upfront in your viva)
- Small local models make mistakes; every rewrite passes a guard that rejects new numbers or skills, and you approve each change.
- Company question lists are **sample data curated for this project** (not real company papers). Course URLs marked "verify" must be checked by you. Internshala/Naukri link patterns can change.
- Not load-tested; this is a college-project build. Backend: 16 pytest tests pass (resume parsing, ATS, approval guard, memory demo, API + LangGraph approval flow) and the React app builds cleanly. The full Docker stack, real LLM answers, PDF export and live job APIs were NOT run end-to-end here - run the demo script once before presenting.
