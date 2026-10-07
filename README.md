<p align="center"><img src="frontend/public/brand/journeyjunction-logo.svg" width="320" alt="Journey Junction"></p>

<h1 align="center">Journey Junction</h1>
<p align="center">AI-powered smart travel planning &amp; document verification platform.</p>

---

Journey Junction lets a traveller enter a destination and instantly receive **flights, hotels, budget-aware
recommendations and an AI-generated itinerary** — plus its flagship feature: **AI-powered travel
document verification & correction** (OCR + LLM analysis of passports, visa forms and tickets with
compliance checking).

> Final Year Project — Group 12, Superior University (Lahore). Initial market: **Dubai, UAE**
> (fully configurable for future expansion). Formerly branded "Tripzy".

## Tech stack (free / open-source first)

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12 · FastAPI · SQLAlchemy (async) · Alembic |
| Frontend | Next.js 16 · React 19 · TypeScript · Tailwind v4 · Framer Motion |
| Database | PostgreSQL 16 |
| Cache / jobs | Redis · Celery |
| AI | Google Gemini 2.5 Flash (chat + vision OCR) |
| Flights | Travelpayouts / Aviasales (free) + mock fallback |
| Hotels | Geoapify Places (free) + mock fallback |
| Payments | Stripe (test mode) |
| Email / Messaging | Klaviyo · Meta WhatsApp Cloud API |
| DevOps | Docker · docker-compose · GitHub Actions |

## Project layout

```
backend/      FastAPI app, tests, Dockerfile, Alembic migrations
frontend/     Next.js app (App Router, src/)
docs/         ARCHITECTURE, DATABASE, SECURITY, ENVIRONMENT, ROADMAP
docker-compose.yml   Full local stack
PROJECT_CONTEXT.md   Living single-source-of-truth for continuity/recovery
```

## Running the project

Open the folder in **VS Code** or **Kiro**, then use its integrated terminal. The app runs fully
on **mock data** with no API keys — add keys to `.env` later to switch any service to live.

### Option A — npm (standard, recommended) ⭐
Prerequisites on the machine: **Node.js 20+**, **Python 3.12**, **Git**. No database to install
(it uses a local SQLite file). From the project root, open a terminal in VS Code / Kiro:

```bash
npm install     # installs the runner (one-time)
npm run setup   # one-time: creates the Python venv, installs backend + frontend deps, seeds the DB
npm run dev     # starts BOTH the API and the frontend in one terminal
```

Then open **http://localhost:3000** (API docs at **http://localhost:8000/docs**) and sign in with the
seeded super admin **`admin@journeyjunction.app` / `Admin@12345`**, or register a new account.

- `npm run dev` runs the FastAPI backend and the Next.js frontend together (labelled `[API]` / `[WEB]`),
  both with live-reload. Stop both with **Ctrl+C**.
- `npm test` runs the backend test suite.
- The app runs on **mock data** by default; add API keys to `.env` to make any service live.

### Option B — Docker (one command, no Python/Node needed)
Requires Docker Desktop (WSL 2 backend on Windows). First time, create `.env` with
`copy .env.example .env`, then:
```bash
docker compose up --build
```
Or in VS Code / Kiro: `Terminal → Run Task… → Run app (Docker)`. This also starts PostgreSQL + Redis.
Stop with `Ctrl+C`; wipe the DB with `docker compose down -v`.

**Run the tests:**
```powershell
cd backend
$env:APP_ENV = "testing"
pytest                               # 95 tests, uses in-memory SQLite
```

## Security & secrets
Secrets live **only** in `.env` (never committed). See `.env.example` for the full list and
`docs/SECURITY.md` for the security architecture. Passport/visa uploads are treated as sensitive PII
(encrypted at rest, short retention, auto-deleted).

## Status
See `PROJECT_CONTEXT.md` → **CURRENT PROJECT STATE** for the live phase tracker.
