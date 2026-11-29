# RUPP-SPKB v2.0 — Progress Audit & Handover Guide for Junior Engineers

**Branch:** `refactored` (merged from `origin/code` at commit `75ea2b6`)
**Scope:** Gap analysis of what is built, what is unverified, and every remaining blocker before RUPP-SPKB v2.0 is ready for a live/real-data demo.
**Companion docs:** [README.md](../README.md) · [implementation/README.md](../implementation/README.md) · [implementation/tasks/README.md](../implementation/tasks/README.md) · [implementation/spec/INTERFACES.md](../implementation/spec/INTERFACES.md)

---

## 1. Executive Summary

- **Codebase completeness (~90–95% written):** Phases 0–8 are implemented across `ingestion/`, `store/`, `retrieval/`, `answer/`, `bot/`, `eval/`, `datasets/`, `scripts/`, `cli.py`, `config.py`, `logging_config.py`, Docker, and GitHub Actions CI, backed by **198 test functions across 28 test files**.
- **Task board:** **43 / 56** task cards are `DONE` in [`implementation/done/`](../implementation/done/README.md). **13 / 56** cards remain in [`implementation/tasks/`](../implementation/tasks/README.md) at **`REVIEW`**.
- **Operational readiness (NOT demo-ready yet):** Everything verified so far ran on **synthetic fixture data** (`tests/fixtures/`), **in-memory Qdrant**, **mocked Ollama**, and a **fake Telegram bot**.

To take the project from its current state to "RAG complete," you must close the **critical blockers**, **architecture/spec gaps**, and **live-environment verifications** listed below.

---

## 2. Critical Blockers (Fix First)

### 2.1 `datasets/` Package Name Clash (Blocks Root CLI Commands)
- **Problem:** The repository folder [`datasets/`](../datasets/build_training_pairs.py) shares the same module name as Hugging Face's `datasets` package, which `FlagEmbedding` (`BAAI/bge-m3`) imports internally.
- **Impact:** Running `python -m ingestion.run`, `python -m eval.run_eval`, `python -m bot.main`, or `python cli.py` from the repo root fails with:
  `AttributeError: module 'datasets' has no attribute 'Dataset'`
- **Current workarounds:** Only [`Dockerfile`](../Dockerfile#L18-L23), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml#L67-L79), and [`scripts/pre_demo_check.py`](../scripts/pre_demo_check.py#L36-L37) work around this by tweaking `sys.path` or `working-directory`.
- **What you must do:**
  1. Confirm with the project lead and rename `datasets/` (for example, to `training_data/` or `flywheel/`).
  2. Update imports/references in `tests/unit/test_training_pairs.py`, `pyproject.toml`, `README.md`, `implementation/spec/INTERFACES.md`, and `CLAUDE.md`.
  3. Remove the temporary `sys.path` / `WORKDIR /srv` workarounds in `Dockerfile`, `.github/workflows/ci.yml`, and `scripts/pre_demo_check.py`.

### 2.2 Python 3.11 Virtual Environment Missing on Local Machine
- **Problem:** [`pyproject.toml`](../pyproject.toml#L10) requires **Python 3.11** (`>=3.11,<3.12`), and modules (`store/db.py`, `logging_config.py`, `ingestion/run.py`, `eval/run_eval.py`, `bot/relay.py`) import `datetime.UTC` (added in Python 3.11).
- **Local check:** On this machine, Python `3.10.10` fails with `ImportError: cannot import name 'UTC'`, and Python `3.14.7` lacks `FlagEmbedding`, `python-docx`, `rapidfuzz`, `khmer-nltk`, `python-telegram-bot`, `langchain-text-splitters`, and `langchain-qdrant`.
- **What you must do:**
  ```powershell
  # Install Python 3.11 (e.g., with uv) and build .venv
  uv python install 3.11
  uv venv --python 3.11 .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt
  python -m pip install -e ".[dev]"
  ```

### 2.3 Zero Real Senior-Project Data
- **Problem:** [`data/projects.csv`](../data/projects.csv) and [`data/seniors.csv`](../data/seniors.csv) contain **headers only**, and [`data/corpus/`](../data/corpus/) is empty.
- **Rules (`CLAUDE.md`):**
  - **Never** invent real senior names, projects, or contact details to fill `data/`.
  - **Never** index `data/reference/dse-curriculum/` or import from `legacy/`.
- **What you must do:** Collect permission-cleared senior project reports/slides and verified metadata, populate `data/projects.csv`, `data/seniors.csv`, and `data/corpus/<project_id>/`, and validate with:
  ```powershell
  python -m ingestion.validate_manifest --projects data/projects.csv --seniors data/seniors.csv --corpus data/corpus
  ```

---

## 3. Architecture & Specification Gaps

### 3.1 LangChain Orchestration Is Partially Disconnected
Both the teacher's requirements and [`implementation/README.md` §5](../implementation/README.md#L133) specify that LangChain orchestrates **document loading, chunking, vector storage, and retrieval**:

| Stage | Current State in `code` | Gap to Close |
| :--- | :--- | :--- |
| **Document loading** | `ParsedDocument.to_langchain_documents()` exists in [`ingestion/parsers/base.py`](../ingestion/parsers/base.py#L44-L63), tested in `test_parsers.py`. | `ingestion/run.py` calls `build_chunks(parsed, ...)` directly; `to_langchain_documents()` is not used in the live ingestion run. |
| **Text chunking** | `RecursiveCharacterTextSplitter` is actively used in [`ingestion/chunker.py`](../ingestion/chunker.py#L22-L41); `Chunk.to_langchain_document()` exists. | `Chunk` objects are passed directly to `indexer.upsert_chunks()` rather than LangChain `Document` objects. |
| **Vector storage** | `langchain-qdrant==1.1.0` is pinned in [`requirements.txt`](../requirements.txt#L34). | **Unused.** As noted in [`README.md`](../README.md#L165) and `T8.3`, `langchain-qdrant` (`QdrantVectorStore`) is never imported anywhere; `ingestion/indexer.py` uses `qdrant_client` directly. |
| **Query retrieval** | `SeniorProjectKBRetriever(BaseRetriever)` exists in [`retrieval/hybrid.py`](../retrieval/hybrid.py#L198-L226). | [`answer/service.py`](../answer/service.py#L42) calls `hybrid_retrieve()` directly rather than invoking `SeniorProjectKBRetriever` (and `SeniorProjectKBRetriever` has no unit test in `tests/unit/test_hybrid.py` and does not forward `flt` filters). |

- **What you must do:** Either wire `QdrantVectorStore` / `Document` objects / `SeniorProjectKBRetriever` into the live `ingestion/run.py` and `answer/service.py` execution paths (adding tests for `SeniorProjectKBRetriever` with filters), **or** record an ADR approved by the supervisor explaining why native `qdrant_client` RRF prefetch is retained beneath the LangChain adapter.

### 3.2 DOCX and Markdown Citations Print `p.0` (`T4.3`)
- **Problem:** Word (`.docx`) and Markdown (`.md`) files have no reliable page numbers, so [`ingestion/parsers/docx.py`](../ingestion/parsers/docx.py#L57) and [`ingestion/parsers/markdown.py`](../ingestion/parsers/markdown.py#L35) set `Page.number = 0` and `Page.anchor = "section N"`.
- **Gap:** [`answer/service.py`](../answer/service.py), [`answer/validate.py`](../answer/validate.py), [`bot/format.py`](../bot/format.py#L97), and [`cli.py`](../cli.py#L66) format and validate `[Project: <title>, p.<page_number>]`, which renders `p.0` for DOCX/Markdown results.
- **What you must do:** Get a design decision (record in `INTERFACES.md` + `T4.3`): either keep `p.0` as documented behavior, or carry `anchor` on `Citation` / `RetrievedProject` so DOCX/Markdown cite `section N` cleanly.

### 3.3 Empty Evaluation Baseline & Synthetic-Only Golden Set (`T6.3`)
- **Problem:** [`eval/baseline.json`](../eval/baseline.json) is **empty (0 bytes)**. [`eval/golden_set.csv`](../eval/golden_set.csv) currently evaluates the 6 synthetic fixture projects (`dse2024-001`..`006`), and the placeholder `ABSTAIN_THRESHOLD = 0.45` in `config.py` has only been smoke-checked (`0.49` on fixtures, per `T6.3` note).
- **What you must do:** Once real projects are indexed in a live Qdrant server, update/verify the 90-query golden set against the real corpus, run `--sweep-threshold`, commit the approved `eval/baseline.json`, and update `ABSTAIN_THRESHOLD` in `.env` / `config.py`.

### 3.4 Unapproved Architecture Decisions (`ADR-001`, `ADR-004`)
- [`docs/adr/ADR-001-product-scope.md`](../docs/adr/ADR-001-product-scope.md) and [`docs/adr/ADR-004-metadata-only-projects.md`](../docs/adr/ADR-004-metadata-only-projects.md) still have status **`Proposed`** (checkboxes unchecked in their Approval sections).
- **What you must do:** Have the supervisor / project owner review and mark both `Accepted` with the date.

---

## 4. Unverified External Services & Runtime Paths

Every unit/integration test run so far used fakes or embedded `:memory:` Qdrant. None of the external integrations below have been verified end-to-end:

1. **Qdrant Server (`qdrant/qdrant:v1.20.0`)**
   - Embedded `:memory:` Qdrant does not guarantee identical `prefetch` + `RrfQuery` behavior against the server.
   - Start Docker Qdrant (`docker compose up -d qdrant`) and run `pytest tests/integration -q` with `QDRANT_URL=http://localhost:6333` plus `python -m ingestion.verify`.
2. **Tesseract OCR (`eng+khm`)**
   - Tesseract is not installed on the current dev machine; `tests/fixtures/corpus/dse2024-002/report.pdf` (scanned PDF fixture) currently yields `parse_status="failed"` and skips the OCR assertion in `tests/unit/test_parsers.py`.
   - Install Tesseract (`winget install UB-Mannheim.TesseractOCR`) with English + Khmer (`khm.traineddata`), verify `tesseract --version`, and run `pytest tests/unit/test_parsers.py`.
3. **Real `BAAI/bge-m3` Embedding Load**
   - Must load from Hugging Face (`~2.3 GB` download on first run). Blocked from repo root until the `datasets/` name clash (§2.1) is fixed.
4. **Ollama + Gemma 4 (`gemma4:12b-it-qat`)**
   - `answer/prompts.py` has only been tested with fake `httpx.post` mocks. Pull `gemma4:12b-it-qat`, start Ollama, and verify real synthesis + citation validation with `ENABLE_LLM=true` (via `python cli.py --query "who built a Khmer OCR system" --llm`).
5. **Telegram Bot Live Polling & Contact Relay**
   - Obtain `TELEGRAM_BOT_TOKEN` (`@BotFather`) and generate `KB_SALT` in `.env`.
   - Run `python -m bot.main --check`, start `python -m bot.main`, test commands/cards/pagination/rate-limiting on mobile data, and verify relay delivery (note: linking a senior's hashed account requires calling `DB.set_telegram_user_hash` or having the senior start the bot and linking their hash).
6. **Docker Stack & GitHub Actions CI**
   - Build and boot [`docker-compose.yml`](../docker-compose.yml) (`docker compose up -d qdrant bot`).
   - Run [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) on a PR and enable `RUN_EVAL=true` once `eval/baseline.json` is committed.

---

## 5. Remaining Task Cards (`implementation/tasks/` — 13 Cards at `REVIEW`)

These 13 cards have code or drafts written, but have unchecked acceptance criteria keeping them out of `implementation/done/`:

| Card | Remaining Gap / Blocker | How to Close |
| :--- | :--- | :--- |
| [`T0.1`](../implementation/tasks/T0.1-product-scope-decision-adr.md) | `ADR-001` status is `Proposed` | Supervisor marks `Accepted` |
| [`T0.2`](../implementation/tasks/T0.2-v2-0-branch-and-package-skeleton.md) | Verified on `code`, not `refactored` | Now merged into `refactored`; re-verify tree & imports |
| [`T1.1`](../implementation/tasks/T1.1-seniors-manifest-fixture.md) | `data/seniors.csv` stays header-only until real data | Populate with real consented seniors (or confirm synthetic-only ruling) |
| [`T1.3`](../implementation/tasks/T1.3-corpus-fixture-set.md) | Minor card bookkeeping (fixtures exist & are committed) | Manager review & move to `done/` |
| [`T2.2`](../implementation/tasks/T2.2-pdf-parser-and-ocr-fallback.md) | Tesseract OCR not installed; scanned PDF untested | Install Tesseract `eng+khm` and pass `test_pdf_pages_and_ocr_flag` without skip |
| [`T2.4`](../implementation/tasks/T2.4-pptx-parser.md) | Fixture deck has no empty slide, so empty-slide skip is untested | Add an empty-slide test case in `tests/unit/test_parsers.py` |
| [`T2.8`](../implementation/tasks/T2.8-qdrant-indexer-and-integrity-verifier.md) | Never run against a real Qdrant server | Run `pytest tests/integration -q` with `QDRANT_URL=http://localhost:6333` |
| [`T4.3`](../implementation/tasks/T4.3-extractive-answer-and-citations.md) | DOCX/Markdown citations show `p.0` | Resolve citation anchor decision (`section N` vs `p.0`) |
| [`T5.1`](../implementation/tasks/T5.1-bot-bootstrap-and-private-chat-envelope.md) | `bot.main --check` and live `run_polling` not tested | Fix `datasets/` clash, configure `.env`, run `--check` and live smoke test |
| [`T6.3`](../implementation/tasks/T6.3-evaluation-runner-threshold-sweep-and-baseline.md) | `eval/baseline.json` is empty | Run `eval.run_eval --sweep-threshold` against Qdrant server and commit baseline |
| [`T7.1`](../implementation/tasks/T7.1-dockerfile-and-compose-stack.md) | Docker image never built; service networking unverified | Run `docker compose up --build -d` and verify bot $\leftrightarrow$ Qdrant/Ollama |
| [`T7.5`](../implementation/tasks/T7.5-ci-pipeline.md) | CI workflow never executed on GitHub; `RUN_EVAL` disabled | Open PR, verify CI green, enable `RUN_EVAL=true` after committing baseline |
| [`T8.3`](../implementation/tasks/T8.3-final-layout-dead-code-and-readme.md) | Blocked on `datasets/` clash, unused `langchain-qdrant`, and card moves | Fix `datasets/` clash, resolve LangChain wiring, move approved cards to `done/` |

---

## 6. Recommended Step-by-Step Execution Order

1. **Create Python 3.11 environment & install tools** (`.venv` with `requirements.txt` + `.[dev]` + Tesseract `eng+khm`).
2. **Run full test baseline locally** in `.venv`:
   ```powershell
   ruff check .
   black --check .
   pytest tests/unit -q
   pytest tests/integration -q
   ```
3. **Resolve open design/repo blockers** with your lead:
   - Rename `datasets/` to eliminate the Hugging Face import collision.
   - Wire `QdrantVectorStore` / `SeniorProjectKBRetriever` / `Document` into the active paths (or document via ADR).
   - Decide DOCX/Markdown citation formatting (`p.0` vs `section N`).
   - Mark `ADR-001` and `ADR-004` as `Accepted`.
4. **Add real permission-cleared data** to `data/projects.csv`, `data/seniors.csv`, and `data/corpus/`, and verify with `ingestion.validate_manifest`.
5. **Boot Docker services (`qdrant` + optional `ollama`)**, ingest the corpus (`python -m ingestion.run --rebuild`), and verify with `python -m ingestion.verify`.
6. **Run evaluation & lock baseline:**
   ```powershell
   python -m eval.run_eval --golden eval/golden_set.csv --sweep-threshold
   # After reviewing metrics, copy/commit eval/last_report.json -> eval/baseline.json
   python -m eval.compare_baseline eval/baseline.json eval/last_report.json
   ```
7. **Run final pre-demo & bot checks:**
   ```powershell
   python scripts/pre_demo_check.py
   python -m bot.main --check
   ```
   Once every remaining card passes its checks, mark `**Status:** DONE` with date/commit/reviewer, move cards from `implementation/tasks/` to `implementation/done/`, and run `python implementation/tools/rebuild_index.py`.
