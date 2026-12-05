"""DSE curriculum data -> chunks -> the DSE Course collection (ADR-006, step 4).

    python -m curriculum.ingest            # rebuild rupp_dse_curriculum_v1

Sources (ADR-006 "Sources indexed"), all in data/reference/dse-curriculum/:
  rupp-dse-degree.json             courses, semesters, program, official passages
  documents/dse-admission-guide.md project team guidance, NOT an official RUPP document
  documents/what-is-dse.md         project team explanation of data science / DSE, NOT official

Chunks go ONLY into the DSE collection (config DSE_COLLECTION), never into the
senior-project collection. Payload: source_id, title, kind, text (INTERFACES.md §4).
The data has no contact details or student data.

Every chunk is small (one course, one semester table, one passage, the guide),
so there is no character-window chunking: one source = one chunk. The title is
embedded with the text, so "Deep Learning" finds the Deep Learning course.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from qdrant_client import QdrantClient, models

from config import get_config

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "reference" / "dse-curriculum"
DEGREE_FILE = "rupp-dse-degree.json"
GUIDE_FILE = Path("documents") / "dse-admission-guide.md"

DENSE_DIM = 1024
KINDS = ("course", "semester", "program", "passage", "guide")
NAMESPACE = uuid.UUID("3b9e8f6c-5d2a-4f1b-8c7e-1a2b3c4d5e6f")  # stable point ids
UPSERT_BATCH = 64
TIMEOUT_SECONDS = 120  # creating a collection on a Windows bind mount can take > 5 s

GUIDE_TITLE = "How to apply to DSE (project team guidance, not official RUPP)"
EXPLAINER_FILE = Path("documents") / "what-is-dse.md"
EXPLAINER_TITLE = "What is DSE (project team, not official RUPP)"  # short: cited often


@dataclass(frozen=True)
class DseChunk:
    source_id: str  # stable: "course:y3s2:project-practicum", "semester:y1s1", ...
    title: str  # what a citation shows: [Source: <title>]
    kind: str  # course | semester | program | passage | guide
    text: str

    def payload(self) -> dict:
        return {
            "source_id": self.source_id,
            "title": self.title,
            "kind": self.kind,
            "text": self.text,
        }


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def hours_text(hours: str | None) -> str:
    """'(3-2)' -> '(3-2) = 3 lecture + 2 practice hours' (the legend is in the passages)."""
    match = re.fullmatch(r"\((\d+)-(\d+)\)", hours or "")
    if not match:
        return hours or "not listed"
    return f"{hours} = {match.group(1)} lecture + {match.group(2)} practice hours"


def passage_title(text: str, number: int) -> str:
    """The passage's opening phrase, e.g. 'Grading scale of the ... (DSE) bachelor degree'."""
    first = text.split(". ")[0].split(":")[0].split(" are ")[0]
    first = re.sub(r"\s*\((?!DSE\))[^)]*\)\s*$", "", first).strip().rstrip(".")
    return first or f"DSE official passage {number}"


def build_chunks(data_dir: Path = DATA_DIR) -> list[DseChunk]:
    """All DSE chunks, in a fixed order. The same data always gives the same chunks."""
    degree = json.loads((data_dir / DEGREE_FILE).read_text(encoding="utf-8"))
    program = degree["programs"][0]
    courses = program["courses"]
    name = program["program_name"]
    chunks = []

    # One chunk per course: "how many credits is Deep Learning?"
    # The title carries year and semester: Project Practicum appears in several semesters.
    for course in courses:
        year, semester = course["academic_year"], course["semester"]
        text = (
            f"{course['course_name']} is a course in the {name} (DSE) bachelor degree at RUPP, "
            f"taught in year {year}, semester {semester}. It is worth {course['credits']:g} "
            f"credits, with hours {hours_text(course['source_hours'])}."
        )
        if course.get("option"):
            text += f" Option: {course['option']}."
        chunks.append(
            DseChunk(
                source_id=f"course:y{year}s{semester}:{slug(course['course_name'])}",
                title=f"DSE course: {course['course_name']} (year {year}, semester {semester})",
                kind="course",
                text=text,
            )
        )

    # One chunk per semester: "what courses are in year 2 semester 1?"
    for year, semester in sorted({(c["academic_year"], c["semester"]) for c in courses}):
        rows = [c for c in courses if (c["academic_year"], c["semester"]) == (year, semester)]
        total = sum(c["credits"] for c in rows)
        lines = "\n".join(
            f"- {c['course_name']}: {c['credits']:g} credits, hours {c['source_hours']}"
            for c in rows
        )
        chunks.append(
            DseChunk(
                source_id=f"semester:y{year}s{semester}",
                title=f"DSE year {year}, semester {semester} courses",
                kind="semester",
                text=(
                    f"Courses in DSE year {year}, semester {semester} "
                    f"({len(rows)} courses, {total:g} credits in total):\n{lines}"
                ),
            )
        )

    # The whole program.
    total = sum(c["credits"] for c in courses)
    years = max(c["academic_year"] for c in courses)
    chunks.append(
        DseChunk(
            source_id="program:dse",
            title="DSE program overview",
            kind="program",
            text=(
                f"{name} (DSE) bachelor degree, {program['department']}, Royal University of "
                f"Phnom Penh. {program['description']} The curriculum has {len(courses)} "
                f"courses over {years} years, {total:g} credits in total."
            ),
        )
    )

    # Official passages: research areas, jobs, evaluation, grading, hours legend.
    for number, text in enumerate(degree["passages"], start=1):
        chunks.append(
            DseChunk(
                source_id=f"passage:{number}",
                title=passage_title(text, number),
                kind="passage",
                text=text,
            )
        )

    # Project team documents, not by RUPP; their titles say so.
    for source_id, title, file in (
        ("guide:admission", GUIDE_TITLE, GUIDE_FILE),
        ("guide:what-is-dse", EXPLAINER_TITLE, EXPLAINER_FILE),
    ):
        text = (data_dir / file).read_text(encoding="utf-8")
        text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE).strip()
        chunks.append(DseChunk(source_id, title, "guide", text))
    return chunks


# ---------------------------------------------------------------- Qdrant


def point_id(source_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, source_id))


def collection_name(collection=None) -> str:
    return collection or get_config().dse_collection


def recreate_collection(client, collection=None):
    """Delete and create the DSE collection. Same vector config as the senior-project one."""
    name = collection_name(collection)
    if client.collection_exists(name):
        client.delete_collection(name)
    client.create_collection(
        collection_name=name,
        vectors_config={
            "dense": models.VectorParams(
                size=DENSE_DIM,
                distance=models.Distance.COSINE,
                hnsw_config=models.HnswConfigDiff(m=16, ef_construct=200),
            )
        },
        sparse_vectors_config={
            "lexical": models.SparseVectorParams(index=models.SparseIndexParams(on_disk=False))
        },
    )
    for field in ("source_id", "kind"):
        client.create_payload_index(name, field, field_schema=models.PayloadSchemaType.KEYWORD)


def ingest(client, embedder, chunks=None, collection=None) -> int:
    """Rebuild the DSE collection from the chunks. Returns the number of points written."""
    chunks = build_chunks() if chunks is None else chunks
    ids = [c.source_id for c in chunks]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate DSE source_id")
    name = collection_name(collection)
    recreate_collection(client, name)
    written = 0
    for start in range(0, len(chunks), UPSERT_BATCH):
        batch = chunks[start : start + UPSERT_BATCH]
        dense, sparse = embedder.encode([f"{c.title}\n{c.text}" for c in batch])
        points = [
            models.PointStruct(
                id=point_id(chunk.source_id),
                vector={
                    "dense": dense_vector,
                    "lexical": models.SparseVector(indices=indices, values=values),
                },
                payload=chunk.payload(),
            )
            for chunk, dense_vector, (indices, values) in zip(batch, dense, sparse, strict=True)
        ]
        client.upsert(name, points=points, wait=True)
        written += len(points)
    logger.info("indexed %d DSE chunks into %s", written, name)
    return written


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Index the DSE curriculum (ADR-006)")
    parser.add_argument("--collection", help="default: DSE_COLLECTION from config")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    from ingestion.embedder import Embedder

    config = get_config()
    client = QdrantClient(url=config.qdrant_url, timeout=TIMEOUT_SECONDS)
    embedder = Embedder(config.embed_model)
    embedder.load()
    name = collection_name(args.collection)
    written = ingest(client, embedder, collection=name)
    print(f"Indexed {written} DSE chunks into '{name}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
