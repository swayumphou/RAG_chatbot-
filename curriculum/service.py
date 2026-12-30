"""DSE Course answers (ADR-006, step 5): hybrid search -> gate -> extractive or Gemma.

    result = answer_dse("how many credits is deep learning", client, embedder, 0.45)

Called ONLY by answer.service.answer(mode="dse"); the bot never calls it directly.

- Search: dense + bge-m3 sparse over rupp_dse_curriculum_v1, fused with RRF.
- Gate: the best dense cosine of the retrieved sources. Below it -> abstain,
  and the LLM is never called.
- Default answer: extractive (the top passages, each with [Source: <title>]).
- With ENABLE_LLM: Gemma writes the answer in the user's language. Every
  citation must be a retrieved title, or the extractive answer is served instead.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import httpx
from qdrant_client import models

from config import NUM_CTX, NUM_PREDICT, PREFETCH_K, RRF_K, TEMPERATURE, TOP_K, get_config
from curriculum.ingest import collection_name

logger = logging.getLogger(__name__)

NO_ANSWER = "No DSE source covers this question."
LANGUAGES = {"en": "English", "km": "Khmer"}
TIMEOUT_SECONDS = 120.0
CITE_RE = re.compile(r"\[Source:\s*([^\]]+?)\s*\]")
KHMER_RE = re.compile(r"[ក-៿]")  # the Khmer script block


def answer_language(question, language="en") -> str:
    """A question written in Khmer script is answered in Khmer; otherwise the chosen language."""
    return "km" if KHMER_RE.search(question or "") else language


SYSTEM_PROMPT = f"""You answer questions about the Data Science and Engineering (DSE)
bachelor degree at the Royal University of Phnom Penh (RUPP), using ONLY the passages
inside <dse_sources>.

Rules:
1. Use only the provided passages. Do not add outside knowledge.
2. Cite every factual sentence as [Source: <title>], with the title exactly as given.
3. If the passages do not answer the question, output exactly:
   {NO_ANSWER}
4. Never invent a course, credit number, semester, grade, or requirement.
5. If a passage says it is not an official RUPP document, say so.
6. ONLY if the question asks what "DSE" or "Data Science and Engineering" itself is:
   first explain the meaning, then describe the DSE bachelor degree at RUPP.
   If the question asks about any OTHER term (for example deep learning or big data),
   do NOT explain DSE or data science. Answer directly with what the passages say about
   that term. Do not say what the passages do not contain, and do not start with a
   disclaimer such as "The DSE sources do not define ...".
7. Keep the answer under 900 characters — it is delivered as a Telegram message."""


class DseUnavailable(RuntimeError):
    """Qdrant could not be searched."""


class DseLLMError(RuntimeError):
    """Any Gemma problem. The extractive answer is served instead."""


@dataclass(frozen=True)
class DseSource:
    source_id: str
    title: str
    kind: str
    text: str
    score: float  # RRF score (ranking)
    dense_score: float  # dense cosine (gate)


@dataclass
class DseAnswer:
    mode: str  # extractive | llm | extractive_fallback | abstain
    answer: str | None
    sources: list[DseSource] = field(default_factory=list)
    top_score: float | None = None


# ---------------------------------------------------------------- search


def cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def retrieve(client, embedder, question, collection=None, top_k=TOP_K) -> list[DseSource]:
    """Dense + sparse search, fused with RRF. Raises DseUnavailable if Qdrant fails."""
    if not question or not question.strip():
        return []
    dense, (indices, values) = embedder.encode_query(question)
    sparse = models.SparseVector(indices=indices, values=values)
    try:
        points = client.query_points(
            collection_name(collection),
            prefetch=[
                models.Prefetch(query=dense, using="dense", limit=PREFETCH_K),
                models.Prefetch(query=sparse, using="lexical", limit=PREFETCH_K),
            ],
            query=models.RrfQuery(rrf=models.Rrf(k=RRF_K)),
            limit=top_k,
            with_payload=True,
            with_vectors=["dense"],
        ).points
    except Exception as error:
        raise DseUnavailable(f"DSE search failed: {error}") from error

    sources = []
    for point in points:
        vector = point.vector.get("dense") if isinstance(point.vector, dict) else None
        payload = point.payload or {}
        sources.append(
            DseSource(
                source_id=payload.get("source_id", ""),
                title=payload.get("title", ""),
                kind=payload.get("kind", ""),
                text=payload.get("text", ""),
                score=round(point.score, 4),
                dense_score=round(cosine(dense, vector), 4) if vector else 0.0,
            )
        )
    return sources


# ---------------------------------------------------------------- Gemma


def build_messages(question, sources, language="en") -> list[dict]:
    """System prompt (+ the answer language) and one user message with the passages."""
    blocks = "\n\n".join(
        f'<source title="{s.title}">\n[Source: {s.title}]\n{s.text}\n</source>' for s in sources
    )
    system = (
        f"{SYSTEM_PROMPT}\n8. Write the answer in {LANGUAGES.get(language, 'English')}. "
        "Keep titles and citations exactly as given, in English."
    )
    if language == "km":
        system += (
            " Explain the facts in Khmer even if the question and passages are in English. "
            "Only exact course names and [Source: <title>] citations may contain English. "
            "Use ក្រេឌីត for credits, ឆមាស for semester, ឆ្នាំ for year and ម៉ោង for hours."
        )
    user = f"<dse_sources>\n{blocks}\n</dse_sources>\n\nQuestion: {question}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def synthesize(question, sources, language="en") -> str:
    """Ask Gemma (Ollama) for an answer. Raises DseLLMError on any failure."""
    config = get_config()
    payload = {
        "model": config.ollama_model,
        "messages": build_messages(question, sources, language),
        "stream": False,
        "think": False,  # thinking tokens would eat num_predict and cut the answer off
        "keep_alive": config.ollama_keep_alive,  # stay in GPU memory between questions
        "options": {"temperature": TEMPERATURE, "num_ctx": NUM_CTX, "num_predict": NUM_PREDICT},
    }
    start = time.perf_counter()
    try:
        response = httpx.post(
            f"{config.ollama_url}/api/chat", json=payload, timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise DseLLMError(f"Ollama request failed: {error}") from error
    logger.info(
        "ollama dse model=%s latency_ms=%d",
        config.ollama_model,
        int((time.perf_counter() - start) * 1000),
    )
    if data.get("done_reason") == "length":
        raise DseLLMError("the answer was cut off at num_predict")
    text = (data.get("message") or {}).get("content", "").strip()
    if not text:
        raise DseLLMError("Ollama returned an empty answer")
    return text


def citations_valid(text, sources) -> bool:
    """At least one citation, and every cited title was retrieved."""
    cited = CITE_RE.findall(text)
    allowed = {s.title for s in sources}
    return bool(cited) and all(title in allowed for title in cited)


def khmer_reply(draft, sources) -> str | None:
    """Localize credit units without changing retrieved names or citation text."""
    names = set()
    for source in sources:
        if source.kind == "course":
            names.add(source.title.removeprefix("DSE course: ").rsplit(" (year ", 1)[0])
        elif source.kind == "semester":
            names.update(re.findall(r"^- (.+): [\d.]+ credits,", source.text, re.MULTILINE))
    # Match entire titles first, including names that share a prefix.
    protected = [r"\[Source:[^\]]+\]"]
    protected.extend(re.escape(name) for name in sorted(names, key=len, reverse=True) if name)
    parts = re.split("(" + "|".join(protected) + ")", draft)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"(?<![a-z])credits?(?![a-z])", "ក្រេឌីត", parts[i], flags=re.I)
    prose = " ".join(parts[::2])
    if re.search(r"[A-Za-z]", prose) or not re.search(r"[ក-អ]", prose):
        return None
    return "".join(parts)


# ---------------------------------------------------------------- entry point


def answer_dse(
    question,
    client,
    embedder,
    threshold,
    enable_llm=False,
    language="en",
    collection=None,
) -> DseAnswer:
    """Answer one DSE Course question. Raises DseUnavailable when Qdrant is down."""
    sources = retrieve(client, embedder, question, collection)
    top = max((s.dense_score for s in sources), default=None)
    logger.info("dse gate top_dense=%s threshold=%s", top, threshold)
    if top is None or top < threshold:
        return DseAnswer("abstain", NO_ANSWER, [], top)  # the LLM is never called

    result = DseAnswer("extractive", None, sources, top)
    if not enable_llm:
        return result
    try:
        draft = synthesize(question, sources, answer_language(question, language))
    except DseLLMError as error:
        logger.warning("dse llm fallback: %s", error)
        result.mode = "extractive_fallback"
        return result
    if draft.startswith(NO_ANSWER):
        return DseAnswer("abstain", NO_ANSWER, [], top)
    if not citations_valid(draft, sources):
        logger.warning("dse llm fallback: missing or invented citation")
        result.mode = "extractive_fallback"
        return result
    if language == "km":
        draft = khmer_reply(draft, sources)
        if not draft:
            logger.warning("dse llm fallback: Khmer explanation missing or mixed language")
            result.mode = "extractive_fallback"
            return result
    result.mode = "llm"
    result.answer = draft
    return result
