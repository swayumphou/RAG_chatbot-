"""Tests for DSE Course mode (ADR-006 steps 4-5): curriculum/ingest.py and curriculum/service.py.

The curriculum data is the migrated reference data (data/reference/dse-curriculum/),
not invented. Qdrant runs in memory; bge-m3 and Gemma are replaced by fakes.
"""

import ast
import math
import re
import zlib
from pathlib import Path

import pytest

pytest.importorskip("qdrant_client")

from qdrant_client import QdrantClient  # noqa: E402

import answer.service as service  # noqa: E402
import curriculum.service as dse  # noqa: E402
from curriculum.ingest import KINDS, build_chunks, ingest  # noqa: E402
from store.db import DB  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DSE_TEST = "test_dse_curriculum"
SENIOR_TEST = "test_senior_projects"


class FakeEmbedder:
    """Deterministic 1024-d word-hash vectors. No model is downloaded."""

    def encode(self, texts):
        dense, sparse = [], []
        for text in texts:
            vector = [0.0] * 1024
            weights = {}
            for word in re.findall(r"\w+", text.lower()):
                code = zlib.crc32(word.encode("utf-8"))
                vector[code % 1024] += 1.0
                weights[code % 50_000] = weights.get(code % 50_000, 0.0) + 1.0
            vector[0] += 0.01
            norm = math.sqrt(sum(v * v for v in vector))
            dense.append([v / norm for v in vector])
            indices = sorted(weights)
            sparse.append((indices, [weights[i] for i in indices]))
        return dense, sparse

    def encode_query(self, text):
        dense, sparse = self.encode([text])
        return dense[0], sparse[0]


@pytest.fixture(scope="module")
def chunks():
    return build_chunks()


@pytest.fixture(scope="module")
def client(chunks):
    qdrant = QdrantClient(":memory:")
    ingest(qdrant, FakeEmbedder(), chunks, collection=DSE_TEST)
    return qdrant


def first_course(chunks):
    return next(c for c in chunks if c.kind == "course")


# ---------------------------------------------------------------- step 4: ingest


def test_chunks_come_from_the_reference_data(chunks):
    kinds = [c.kind for c in chunks]
    assert kinds.count("course") == 51  # every course row in rupp-dse-degree.json
    assert kinds.count("semester") == 8  # 4 years x 2 semesters
    assert kinds.count("program") == 1
    assert kinds.count("passage") == 5
    assert kinds.count("guide") == 2  # admission guide + "what is DSE" explainer
    assert set(kinds) <= set(KINDS)
    assert all(c.text.strip() and c.title.strip() for c in chunks)


def test_source_ids_and_titles_are_unique(chunks):
    # Project Practicum is taught in several semesters: the titles must still differ,
    # or a [Source: <title>] citation would be ambiguous.
    assert len({c.source_id for c in chunks}) == len(chunks)
    assert len({c.title for c in chunks}) == len(chunks)
    assert build_chunks() == chunks  # deterministic: re-ingest gives the same points


def test_guide_is_labelled_as_not_official(chunks):
    # Project team documents (admission guide, "what is DSE") say they are not official.
    guides = [c for c in chunks if c.kind == "guide"]
    assert len(guides) == 2
    assert all("not official RUPP" in c.title for c in guides)
    explainer = [c for c in guides if c.source_id == "guide:what-is-dse"][0]
    assert "Data science is" in explainer.text and "not an official RUPP" in explainer.text
    titles = {c.title for c in chunks if c.kind == "passage"}
    assert "Grading scale of the Data Science and Engineering (DSE) bachelor degree" in titles


def test_ingest_writes_only_the_dse_collection(chunks, client):
    assert client.count(DSE_TEST).count == len(chunks)
    assert not client.collection_exists(SENIOR_TEST)  # nothing goes anywhere else
    points, _ = client.scroll(DSE_TEST, limit=200, with_payload=True)
    for point in points:
        assert set(point.payload) == {"source_id", "title", "kind", "text"}
        assert "project_id" not in point.payload  # never looks like a senior project

    # Re-ingest replaces the collection instead of adding duplicates.
    ingest(client, FakeEmbedder(), chunks, collection=DSE_TEST)
    assert client.count(DSE_TEST).count == len(chunks)


def test_curriculum_never_imports_legacy_or_the_bot():
    for path in (ROOT / "curriculum").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            elif isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            else:
                continue
            for module in modules:
                assert not module.startswith(("legacy", "bot", "telegram")), (path, module)


# ---------------------------------------------------------------- step 5: answer


def test_search_finds_the_course(chunks, client):
    course = first_course(chunks)
    sources = dse.retrieve(client, FakeEmbedder(), course.title, collection=DSE_TEST)
    assert sources and sources[0].title == course.title
    assert 0.0 < sources[0].dense_score <= 1.0001


def test_below_the_gate_the_llm_is_never_called(chunks, client, monkeypatch):
    def no_llm(*args, **kwargs):
        raise AssertionError("the LLM must not be called below the gate")

    monkeypatch.setattr(dse, "synthesize", no_llm)
    result = dse.answer_dse(
        "zzqx", client, FakeEmbedder(), 0.99, enable_llm=True, collection=DSE_TEST
    )
    assert result.mode == "abstain" and result.answer == dse.NO_ANSWER
    assert result.sources == []


def test_extractive_is_the_default(chunks, client):
    course = first_course(chunks)
    result = dse.answer_dse(course.title, client, FakeEmbedder(), 0.3, collection=DSE_TEST)
    assert result.mode == "extractive" and result.answer is None
    assert result.sources[0].title == course.title


def test_llm_citations_must_be_retrieved_titles(chunks, client, monkeypatch):
    course = first_course(chunks)
    ask = (course.title, client, FakeEmbedder(), 0.3, True, "en", DSE_TEST)

    monkeypatch.setattr(dse, "synthesize", lambda *a: f"It is a course. [Source: {course.title}]")
    assert dse.answer_dse(*ask).mode == "llm"

    monkeypatch.setattr(dse, "synthesize", lambda *a: "It is 9 credits. [Source: Invented Doc]")
    assert dse.answer_dse(*ask).mode == "extractive_fallback"

    monkeypatch.setattr(dse, "synthesize", lambda *a: "No citation at all.")
    assert dse.answer_dse(*ask).mode == "extractive_fallback"

    monkeypatch.setattr(dse, "synthesize", lambda *a: dse.NO_ANSWER)
    assert dse.answer_dse(*ask).mode == "abstain"

    def down(*args):
        raise dse.DseLLMError("Ollama is not running")

    monkeypatch.setattr(dse, "synthesize", down)
    assert dse.answer_dse(*ask).mode == "extractive_fallback"


def test_prompt_asks_for_the_chosen_language(chunks):
    course = first_course(chunks)
    source = dse.DseSource(course.source_id, course.title, course.kind, course.text, 0.1, 0.8)
    khmer = dse.build_messages("question", [source], "km")
    assert "Write the answer in Khmer" in khmer[0]["content"]
    assert f"[Source: {course.title}]" in khmer[1]["content"]
    english = dse.build_messages("question", [source], "en")
    assert "Write the answer in English" in english[0]["content"]
    # Other terms (e.g. deep learning) are answered directly, without a disclaimer.
    assert "do not start with a" in english[0]["content"]


def test_gemma_request_keeps_the_model_loaded(chunks, monkeypatch):
    from config import get_config

    course = first_course(chunks)
    source = dse.DseSource(course.source_id, course.title, course.kind, course.text, 0.1, 0.8)
    sent = []

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": f"ok [Source: {course.title}]"}, "done_reason": "stop"}

    def post(url, json, timeout):
        sent.append((url, json))
        return Reply()

    monkeypatch.setattr(dse.httpx, "post", post)
    assert dse.synthesize("question", [source]) == f"ok [Source: {course.title}]"
    url, payload = sent[0]
    assert url == get_config().ollama_url + "/api/chat"
    assert payload["think"] is False
    assert payload["keep_alive"] == get_config().ollama_keep_alive


def test_khmer_credit_units_preserve_course_and_source(chunks):
    course = first_course(chunks)
    name = course.title.removeprefix("DSE course: ").rsplit(" (year ", 1)[0]
    citation = f"[Source: {course.title}]"
    draft = f"មុខវិជ្ជា {name} មាន 3 credits {citation}។"
    assert dse.khmer_reply(draft, [course]) == draft.replace("3 credits", "3 ក្រេឌីត")
    assert dse.khmer_reply(draft.replace("credits", "lecture hours"), [course]) is None


def test_a_khmer_question_is_answered_in_khmer(chunks, client, monkeypatch):
    course = first_course(chunks)
    asked = []

    def fake_llm(question, sources, language):
        asked.append(language)
        return f"answer [Source: {course.title}]"

    monkeypatch.setattr(dse, "synthesize", fake_llm)
    khmer_question = f"តើ {course.title} មានប៉ុន្មានក្រេឌីត?"
    # Khmer script -> Khmer, even if the chat's language is English (e.g. after a restart).
    dse.answer_dse(khmer_question, client, FakeEmbedder(), 0.3, True, "en", DSE_TEST)
    # Latin script -> the chosen language.
    dse.answer_dse(course.title, client, FakeEmbedder(), 0.3, True, "en", DSE_TEST)
    result = dse.answer_dse(course.title, client, FakeEmbedder(), 0.3, True, "km", DSE_TEST)
    assert result.mode == "extractive_fallback"  # English-only draft in a Khmer chat.
    assert asked == ["km", "en", "km"]


def test_answer_service_dse_mode_never_searches_senior_projects(tmp_path, monkeypatch):
    def no_senior_search(*args, **kwargs):
        raise AssertionError("DSE mode must not search the senior-project collection")

    monkeypatch.setattr(service, "hybrid_retrieve", no_senior_search)
    source = dse.DseSource("passage:4", "Grading scale", "passage", "85-100 = A", 0.1, 0.8)
    seen = {}

    def fake_dse(question, client, embedder, threshold, enable_llm, language):
        seen.update(question=question, language=language)
        return dse.DseAnswer("extractive", None, [source], 0.8)

    monkeypatch.setattr(service, "answer_dse", fake_dse)
    db = DB(tmp_path / "kb.sqlite3")
    try:
        result = service.answer("grading", None, None, db, 0.45, mode="dse", language="km")
        assert result.route == result.intent == "DSE"
        assert result.mode == "extractive" and result.sources == [source]
        assert result.citations == [] and result.projects == []
        assert seen == {"question": "grading", "language": "km"}

        with pytest.raises(ValueError):
            service.answer("grading", None, None, db, mode="web")
        with pytest.raises(ValueError):
            service.answer("grading", None, None, db, mode="dse", language="fr")
    finally:
        db.close()
