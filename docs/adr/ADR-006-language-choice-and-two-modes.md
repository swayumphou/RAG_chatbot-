# ADR-006: Language choice and two bot modes (DSE Course, Senior Help)

- **Status:** Accepted by the product owner on 2026-12-04 (supervisor sign-off pending)
- **Date:** 2026-12-04
- **Owners:** Group 1
- **Related:** ADR-001 (partly superseded if accepted); T5.1 bot bootstrap; `bot/handlers.py` `on_start`; `data/reference/dse-curriculum/`; CLAUDE.md rules 1 and data policy

## Context

The project owner wants the Telegram bot to open with two choices:

1. **Language:** ភាសាខ្មែរ (Khmer) or English.
2. **Mode:**
   - **Senior Help:** the V2.0 senior-project knowledge base (search, name lookup, portfolios, consent-gated contact). Already built.
   - **DSE Course:** answer questions about the DSE bachelor curriculum (courses, credits, semesters, admission).

Today `/start` only shows the help text. There is no language or mode state.

This conflicts with the current scope:

- **ADR-001** retired the DSE curriculum assistant and rejected "run both products side by side" (Option C).
- **CLAUDE.md** forbids indexing `data/reference/dse-curriculum/` and importing from `legacy/`.

ADR-001 is still `Proposed`, so the scope can still change, but it must change by decision, not by drift.

## Decision

If accepted:

1. `/start` shows language buttons (ខ្មែរ / English), then mode buttons (DSE Course / Senior Help). The choice is stored per user and can be changed with `/language` and `/mode`.
2. **Senior Help** behaves exactly as V2.0 specifies. No change to its data, retrieval, consent, or citations.
3. **DSE Course** is re-implemented in the V2.0 packages (no `legacy/` import). The curriculum data in `data/reference/dse-curriculum/` is indexed into its **own Qdrant collection** (for example `rupp_dse_curriculum_v1`) and its own SQLite tables. It is never mixed with senior-project chunks, never cited as a senior project, and never reaches the senior-project golden set.
4. The chosen language sets the bot's button and message text, and tells Gemma which language to answer in. Retrieval stays language-independent (bge-m3 is multilingual).

### Interfaces (recorded in `implementation/spec/INTERFACES.md`)

- **Package** `curriculum/`: `curriculum/ingest.py` (curriculum data → chunks → the DSE collection) and `curriculum/service.py` (DSE retrieval, gate, citations, Gemma). It may use `ingestion/embedder.py` and `config.py`; it never imports `legacy/`, and the senior-project modules never import it except `answer/service.py`.
- **Collection** `rupp_dse_curriculum_v1` (config `DSE_COLLECTION`): same `dense` + `lexical` vectors as the senior-project collection; payload `source_id`, `title`, `kind` (`course` | `semester` | `program` | `passage` | `guide`), `text`. No contact data exists in this data.
- **Citations** in DSE Course: `[Source: <title>]`, validated against the retrieved titles. Senior Help keeps `[Project: <title>, p.<n>]`.
- **Bot entry point:** `answer.service.answer()` gets keyword-only `mode` (`"senior"` default, or `"dse"`) and `language` (`"en"` default, or `"km"`). Handlers still make exactly one `answer()` call per interaction.
- **Per-user state:** language and mode live in the bot's per-user state; `/start` asks for both, `/language` and `/mode` change them.
- **Sources indexed:** `rupp-dse-degree.json` (courses, semesters, program, official passages), `documents/dse-admission-guide.md` (labelled "project team guidance, not official RUPP"), and `documents/what-is-dse.md` (labelled "project team, not official RUPP"; see the 2026-12-05 amendment). Not indexed: the Springer blog PDF and `DSE_Research_Detailed.pdf` (not RUPP documents), the practice slide deck, and `RUPP_resource.pdf` (already contained in the JSON; its page 1 is a copy-paste error).

## Options considered

| Option | Pros | Cons |
|---|---|---|
| A. Two modes, separate DSE collection (proposed) | Both user needs served; senior-project data and rules stay clean | More code, data, and tests; reverses part of ADR-001 |
| B. Senior Help only, add language choice | Stays inside V2.0 scope; small change | DSE curriculum questions are not served |
| C. Mix DSE courses into the senior-project collection | Least code | Breaks the identity rule: courses would appear as fake projects (ADR-001, data README) |

## Consequences

- **Easier:** students get curriculum answers and senior-project help from one bot, in their language.
- **Harder:**
  - CLAUDE.md, `data/reference/dse-curriculum/README.md`, and `implementation/spec/INTERFACES.md` must be updated before code: the "never index" rule becomes "index only into the DSE collection".
  - New pieces: per-user language/mode state, bilingual UI strings, a curriculum ingester, a DSE retrieval path, DSE citation format (for example `[Course: <name>]` / `[Source: <document>, p.<n>]`).
  - Two evaluation sets: the 90-query senior-project set and a DSE set (the old 59-query curriculum set is a starting point; it must be re-checked).
  - The curriculum snapshot (retrieved 2026-11-19) can go out of date; it needs an owner and a refresh plan.
- **Unchanged:** consent rules, Senior Help citations, the senior-project gate and golden set.
- **Tests to add:** language and mode selection flow; DSE and senior-project collections never mix; Gemma answers in the chosen language; existing `test_no_legacy_imports` must still pass.

## Proposed build order (one step at a time, after acceptance)

1. Update CLAUDE.md, the data README, and INTERFACES.md (rules and interfaces first).
2. `/start` language buttons + per-user language state (bilingual UI strings).
3. Mode buttons + per-user mode state; Senior Help routes to the existing `answer()`.
4. DSE curriculum ingester into its own collection.
5. DSE Course answer path (retrieval, gate, citations, Gemma in the chosen language).
6. DSE evaluation set and tests.

## Amendment 2026-12-05: "What is DSE?" explainer

- **Context:** students ask "What is DSE?" or "What is data science and engineering?". The official data only has RUPP's one-line program description; it never defines data science, and Gemma may not use outside knowledge (rule 7 / extractive-first).
- **Decision (product owner, 2026-12-05):** add `documents/what-is-dse.md`, a short general explanation of data science, data engineering, and DSE written by the project team. It is indexed into `rupp_dse_curriculum_v1` as kind `guide`, `source_id` `guide:what-is-dse`, titled "What is DSE (project team, not official RUPP)", so answers cite it and say it is not official. The DSE prompt asks Gemma to explain the meaning first, then the RUPP degree from the official passages.
- **Rejected:** letting Gemma define data science from its own knowledge (uncited, unverifiable); answering with RUPP's description only (does not explain the meaning).
- **Consequence:** the DSE collection has 67 chunks (was 66). The explainer contains no RUPP facts beyond "DSE is a bachelor degree of the Data Science and Engineering Department"; all other RUPP facts still come from `rupp-dse-degree.json`.

## Amendment 2026-12-06: answer text without citation tags

- **Context:** the product owner found Gemma answers hard to read with a `[Source: <title>]` or `[Project: <title>, p.<n>]` tag after every sentence and a "Sources" list below.
- **Decision (product owner, 2026-12-06):** Gemma still must cite, and the answer service still validates every citation against the retrieved titles (rule 8 unchanged; an answer with a missing or invented citation is replaced by the extractive answer). Only the bot's display changes: `bot/format.py` `strip_citations()` removes the tags from the text the user sees, and the DSE "Sources" list is gone. In Senior Help the project cards still follow the answer. Extractive answers are unchanged (they show each passage with its title). A first version added a one-line "not an official RUPP document" note under answers that cite a project-team guide; the product owner removed it the same day (2026-12-06), so the guides' "not official RUPP" label now appears only in their titles (extractive answers) and wherever Gemma follows prompt rule 5.
- **Consequence:** the user no longer sees which passage backs each sentence in a Gemma answer; the guarantee that it is backed by a retrieved passage is unchanged.

## Amendment: Khmer DSE answers (approved by product owner)

For Khmer DSE Course chats, show the English source citation alongside the
Khmer explanation. Keep course names in English. When generation is disabled,
fails validation or returns English prose, render recognized course facts in
Khmer from the retrieved evidence. Use Khmer for credit units. If no Khmer
rendering is available, show a Khmer notice and the English source citations.
This supersedes the citation-hiding rule for Khmer DSE replies only.

## Approval

- [x] Product owner approval (2026-12-04)
- [ ] Supervisor approval
- [x] ADR-001 updated to point here for the DSE Course reversal
- [x] Linked from `implementation/README.md` §9
- [ ] Linked from the affected task card(s) (new cards to be written for steps 2–6)
