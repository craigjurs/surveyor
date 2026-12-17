---
spec_id: SPEC-08
title: Streamlit app and optional HTTP service
version: 1.1.0
status: Approved (optional phase)
depends_on: [SPEC-00@^1.1, SPEC-02@^1, SPEC-03@^1, SPEC-07@^2]
last_updated: 2026-12-13
---

# SPEC-08 App

## 1. Purpose

A thin interface over the finished engine for people who prefer clicking to code and do not use
an agent. Since proposal 0001, agent users get the conversational experience through the skill
suite (SPEC-07), so this phase is **optional**: the owner decides at the Phase 7 review whether
to build 8a, 8b, both or neither. The engine does not change in this phase; the app only calls
the public API.

## 2. Scope

**In scope:** 8a, a Streamlit app run locally with `surveyor app`; 8b, an optional FastAPI
service and Dockerfile for teams that want to host it.

**Out of scope:** user accounts, persistence of uploaded data, multi-tenant hosting.

## 3. Requirements

- **R-08.1** The app imports only the public API (`surveyor.survey`, `Report`, `TaskSpec`,
  `SurveyConfig`, `surveyor.io.load`). A test scans app modules for
  imports of private modules (`surveyor.core.*`, `surveyor.checks.*`) and fails if found.
- **R-08.2** `surveyor app [--port 8501] [--max-upload-mb 500]` launches Streamlit on
  `127.0.0.1` by default. Binding to other interfaces requires `--host` explicitly.
- **R-08.3** Uploaded data stays in memory for the session only; nothing is written to disk
  except a temporary file when a loader requires a path, deleted in a `finally` block.
- **R-08.4** Progress is shown per check using the runner callbacks (R-00.15).
- **R-08.5** Every report view offers JSON and HTML downloads identical to the CLI output for the
  same inputs and config.
- **R-08.6** An "Explain with your agent" panel shows the `surveyor.report.digest` output for the
  report (no raw data) with a copy button and a one-line note on installing the Surveyor skills. The app
  makes no calls to any language model. (Changed in 1.1.0: replaces the tutor panel.)
- **R-08.7 (8b)** FastAPI service: `POST /v1/survey` (multipart file + JSON task/config) returns
  the report JSON for files up to `max_sync_mb` (50); larger files return `413` with a message.
  `GET /v1/checks` lists checks; `GET /healthz`. No data persisted. Request size limit enforced.
- **R-08.8 (8b)** `Dockerfile` (python:3.12-slim, non-root user, `pip install data-surveyor[app]`
  pinned to the release version) and a `docker-compose.yml` example. Documentation states that
  authentication must be provided by a reverse proxy.

## 4. Design

### 4.1 Pages (Streamlit multipage)

1. **Data**: upload a file or (local runs) enter a path; preview first 20 rows (the preview is
   shown only in the browser, never sent anywhere); detected schema table with type overrides
   (select boxes).
2. **Task**: wizard. Task type cards with one-line descriptions; target, time, groups, horizon,
   text field selectors shown only when relevant; optional reference file upload; optional
   queries/topics upload for GenAI.
3. **Run**: progress bar and live check list (severity icons as results arrive).
4. **Results**: overall score, grade and verdict at the top; blocking failures panel; category
   bars; check table filterable by category and severity; click a check to see explanation,
   evidence and figures (figures rendered with matplotlib if installed, else tables).
5. **Coverage explorer** (when coverage ran): choose two features; scatter of a data sample with
   hole regions and dense regions overlaid from evidence.
6. **Explain with your agent**: the digest panel from R-08.6.

State in `st.session_state`; heavy work wrapped with `st.cache_data` keyed on the dataset
fingerprint + config digest.

### 4.2 Package layout

`src/surveyor/app/` (`main.py`, `pages/`, `components/`), `src/surveyor/service/` (`api.py`).
CLI command `surveyor app` runs `streamlit run` on the packaged `main.py` via `subprocess` with
`sys.executable -m streamlit`.

## 5. Configuration

```toml
[app]
max_upload_mb = 500
[service]
max_sync_mb = 50
```

## 6. Evidence and output schema

None.

## 7. Tests

- Streamlit `AppTest` (streamlit.testing.v1): load iris, set classification, run, assert verdict
  shown and download buttons present.
- Import rule test (R-08.1).
- FastAPI `TestClient`: survey a small CSV, oversize file → 413, checks endpoint lists all checks.
- Report parity: app download equals CLI JSON after removing volatile fields.

## 8. Calibration additions

None.

## 9. Concept docs to write

`app-guide.md`, `self-hosting.md` (security notes: reverse proxy auth, upload limits, no
persistence, logs never include data).

## 10. Acceptance criteria

- [ ] Only the parts the owner approved at the Phase 7 review are built.
- [ ] 8a (if approved) complete and tested; screenshots in the review packet.
- [ ] 8b (if approved) complete and tested.

## 11. Open questions

- Hosting target (internal server, Streamlit Community Cloud, a cloud container service) is the
  owner's choice at the Phase 7 review.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-13): phase made optional; tutor panel replaced by a digest panel (proposal
  0001). The panel uses `surveyor.report.digest` from the package (SPEC-07 R-07.15).
