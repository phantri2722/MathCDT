"""Embed public reviewed exercises into exercise_embeddings (idempotent by content hash, model and dimensions)."""

import argparse
import json

import psycopg
from psycopg.rows import dict_row

from server.seed_adaptation_catalog import database_url
from server.src.modules.adaptation.repository import load_metadata
from server.src.modules.practice.model import Exercise
from server.src.modules.recommendations.embeddings import (
    DIMENSIONS, TASK_TYPE, EmbeddingError, EmbeddingProvider, GeminiEmbeddingProvider,
    build_document, content_hash, embedding_model_id,
)

BATCH_SIZE = 80
# Only content a student could already see publicly; drafts and assigned exercises never leave the server.
_PUBLIC = "reviewed_at is not null and retired_at is null and visibility = 'public'"


def backfill(
    db_url: str, provider: EmbeddingProvider, *,
    model_id: str, dimensions: int = DIMENSIONS, dry_run: bool = False, force: bool = False, prune: bool = False,
) -> dict[str, int]:
    with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=5) as db:
        rows = db.execute(
            f"select id, exercise_key, equation_text, assume_pos, statement from exercises where {_PUBLIC} order by id"
        ).fetchall()
        metadata = load_metadata(db.cursor(), [row["id"] for row in rows])
        stored = {
            row["exercise_id"]: (row["model_id"], row["dimensions"], row["content_hash"])
            for row in db.execute("select exercise_id, model_id, dimensions, content_hash from exercise_embeddings")
        }
    documents = {}
    for row in rows:
        exercise = Exercise(
            row["id"], row["exercise_key"], row["equation_text"], False, False,
            assume_pos=row["assume_pos"], statement=row["statement"],
        )
        documents[row["id"]] = build_document(exercise, metadata[row["id"]])
    pending = [
        key for key, document in documents.items()
        if force or stored.get(key) != (model_id, dimensions, content_hash(document))
    ]
    stale = [key for key in stored if key not in documents]
    summary = {"public": len(documents), "pending": len(pending), "stale": len(stale), "embedded": 0, "pruned": 0}
    if dry_run:
        return summary
    for start in range(0, len(pending), BATCH_SIZE):  # no DB transaction is open while calling Gemini
        batch = pending[start:start + BATCH_SIZE]
        vectors = dict(
            zip(batch, provider.embed_texts([documents[k] for k in batch], task_type=TASK_TYPE), strict=True)
        )
        with psycopg.connect(db_url, connect_timeout=5) as db:
            for key, vector in vectors.items():
                db.execute(
                    """
                    insert into exercise_embeddings (exercise_id, model_id, dimensions, content_hash, embedding, source_text)
                    values (%s, %s, %s, %s, %s, %s)
                    on conflict (exercise_id) do update set
                        model_id = excluded.model_id, dimensions = excluded.dimensions, content_hash = excluded.content_hash,
                        embedding = excluded.embedding, source_text = excluded.source_text, updated_at = now()
                    """,
                    (key, model_id, dimensions, content_hash(documents[key]), list(vector), documents[key]),
                )
        summary["embedded"] += len(vectors)
    if prune:
        with psycopg.connect(db_url, connect_timeout=5) as db:
            db.execute(
                f"delete from exercise_embeddings where exercise_id not in (select id from exercises where {_PUBLIC})"
            )
        summary["pruned"] = len(stale)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-env", default="DATABASE_URL")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Re-embed even when the content hash is unchanged")
    parser.add_argument("--prune", action="store_true", help="Delete embeddings of exercises no longer public")
    args = parser.parse_args()
    model_id = embedding_model_id()
    try:
        result = backfill(
            database_url(args.database_env), GeminiEmbeddingProvider(model_id=model_id), model_id=model_id,
            dry_run=args.dry_run, force=args.force, prune=args.prune,
        )
    except (psycopg.Error, EmbeddingError) as error:
        parser.exit(1, f"Embedding backfill failed ({type(error).__name__}).\n")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
