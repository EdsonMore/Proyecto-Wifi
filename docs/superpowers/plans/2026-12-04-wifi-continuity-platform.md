# Wi-Fi Continuity Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Deliver an executable first vertical slice for network continuity monitoring: site registration, agent snapshots, live device inventory, and an operational dashboard.

**Architecture:** A modular FastAPI backend owns the API and persistence. SQLAlchemy uses SQLite by default for local development and PostgreSQL when `DATABASE_URL` is configured. A lightweight Python agent posts snapshots; a Vite/React frontend consumes the dashboard contract.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic v2, pytest, React, Vite, TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-04-wifi-continuity-platform.md`

## Global Constraints

- Validate all external input at API boundaries.
- Do not store Wi-Fi passwords or expose secrets.
- Use transactions for snapshot ingestion.
- Keep PostgreSQL optional during local development.
- Do not claim packet-level traffic or router blocking before real integrations exist.

## Review Focus

- Duplicate MACs in one snapshot must produce one inventory record.
- A malformed snapshot must not partially update inventory.
- An unknown agent must receive a clear 404 response.
- A stale site must not appear healthy.
- The agent must degrade safely when local discovery is unavailable.

---

### Task 1: Backend contract and persistence

**Files:**
- Create: `backend/requirements.txt`
- Create: `backend/app/config.py`
- Create: `backend/app/db.py`
- Create: `backend/app/models.py`
- Create: `backend/app/schemas.py`
- Test: `backend/tests/test_models.py`

**Interfaces:**
- `get_settings() -> Settings`
- `Base`, `engine`, `SessionLocal` from `app.db`
- Models `Site`, `Agent`, `Device`
- Schemas `SiteCreate`, `AgentCreate`, `SnapshotIn`, `SnapshotDevice`

- [ ] Write a failing test asserting duplicate MACs collapse during normalization and invalid MACs are rejected.
- [ ] Run `pytest backend/tests/test_models.py -v` and confirm it fails because the modules do not exist.
- [ ] Implement settings, SQLAlchemy models, and Pydantic schemas with strict validation.
- [ ] Run the test and confirm it passes.

### Task 2: API vertical slice

**Files:**
- Create: `backend/app/main.py`
- Create: `backend/app/api.py`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- `POST /api/v1/sites`
- `POST /api/v1/agents`
- `POST /api/v1/agents/{agent_id}/snapshots`
- `GET /api/v1/dashboard`
- `GET /health/live`
- `GET /health/ready`

- [ ] Write failing API tests for site creation, snapshot ingestion, duplicate MAC normalization, unknown agent, and dashboard status.
- [ ] Run the tests and verify expected failures.
- [ ] Implement table creation on startup, consistent JSON errors, transactional snapshot replacement, and stale-site status.
- [ ] Run the complete backend test suite.

### Task 3: Local agent

**Files:**
- Create: `agent/requirements.txt`
- Create: `agent/main.py`
- Test: `backend/tests/test_agent.py`

**Interfaces:**
- `discover_devices() -> list[dict]`
- `build_snapshot(devices) -> dict`
- `send_snapshot(base_url, agent_id, token, snapshot) -> None`

- [ ] Write failing tests for snapshot shape and discovery fallback.
- [ ] Implement standard-library discovery using the local ARP table and optional HTTP posting.
- [ ] Run agent tests.

### Task 4: Dashboard frontend

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/index.html`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/styles.css`

- [ ] Implement a responsive operational dashboard against `GET /api/v1/dashboard`.
- [ ] Show site state, last telemetry time, device counts, critical devices, and unknown devices.
- [ ] Run frontend build and typecheck once dependencies are installed.

### Task 5: Local developer setup

**Files:**
- Create: `.env.example`
- Create: `.gitignore`
- Create: `README.md`

- [ ] Document SQLite default, PostgreSQL `DATABASE_URL`, pgAdmin connection expectations, and commands.
- [ ] Run backend tests and available frontend checks.
