"""Read exercise embeddings with a two-step query and an in-process cache (Plan v6 §3.3)."""

import logging

import psycopg
from psycopg.rows import dict_row

from .embeddings import DIMENSIONS, embedding_model_id

logger = logging.getLogger(__name__)

# Joining exercises makes a public -> assigned switch or a retire take effect at once,
# even though neither changes content_hash.
_METADATA_QUERY = """
    select ee.exercise_id, ee.content_hash
    from exercise_embeddings ee
    join exercises e on e.id = ee.exercise_id
    where ee.exercise_id = any(%s) and ee.model_id = %s and ee.dimensions = %s
      and e.reviewed_at is not null and e.retired_at is null and e.visibility = 'public'
"""
_VECTOR_QUERY = """
    select exercise_id, content_hash, embedding
    from exercise_embeddings
    where exercise_id = any(%s) and model_id = %s and dimensions = %s
"""


class EmbeddingStore:
    def __init__(self, database_url: str, *, model_id: str | None = None, dimensions: int = DIMENSIONS):
        self.database_url = database_url
        self.model_id = model_id or embedding_model_id()
        self.dimensions = dimensions
        # shortcut: unbounded cache, entries for edited exercises linger until restart;
        # bound it if exercises are edited often.
        self._cache: dict[tuple[int, str], tuple[float, ...]] = {}

    def load(
        self, expected_hashes: dict[int, str], *, cursor=None, stored_hashes: dict[int, str] | None = None,
    ) -> dict[int, tuple[float, ...]]:
        """Vectors for exercises whose stored hash equals the expected one; others are silently absent."""
        if not expected_hashes:
            return {}
        if stored_hashes is not None:
            present = [key for key in expected_hashes if key in stored_hashes]
            fresh = [key for key in present if stored_hashes[key] == expected_hashes[key]]
            if len(fresh) < len(present):
                logger.warning("embedding_hash_mismatch skipped=%d", len(present) - len(fresh))
            missing = [key for key in fresh if (key, expected_hashes[key]) not in self._cache]
            if missing:
                self._fetch_vectors(missing, cursor=cursor)
            return {
                key: self._cache[(key, expected_hashes[key])]
                for key in fresh if (key, expected_hashes[key]) in self._cache
            }
        if cursor is not None:
            return self._load_with_cursor(cursor, expected_hashes)
        with psycopg.connect(self.database_url, connect_timeout=5, row_factory=dict_row) as db:
            with db.cursor() as cur:
                return self._load_with_cursor(cur, expected_hashes)

    def _fetch_vectors(self, missing: list[int], *, cursor=None) -> None:
        if cursor is not None:
            cursor.execute(_VECTOR_QUERY, (missing, self.model_id, self.dimensions))
            rows = cursor.fetchall()
        else:
            with psycopg.connect(self.database_url, connect_timeout=5, row_factory=dict_row) as db:
                with db.cursor() as cur:
                    cur.execute(_VECTOR_QUERY, (missing, self.model_id, self.dimensions))
                    rows = cur.fetchall()
        for row in rows:
            self._cache[(row["exercise_id"], row["content_hash"])] = tuple(row["embedding"])

    def _load_with_cursor(self, cursor, expected_hashes: dict[int, str]) -> dict[int, tuple[float, ...]]:
        cursor.execute(_METADATA_QUERY, (list(expected_hashes), self.model_id, self.dimensions))
        rows = cursor.fetchall()
        fresh = [row["exercise_id"] for row in rows if row["content_hash"] == expected_hashes[row["exercise_id"]]]
        if len(fresh) < len(rows):
            logger.warning("embedding_hash_mismatch skipped=%d", len(rows) - len(fresh))
        missing = [key for key in fresh if (key, expected_hashes[key]) not in self._cache]
        if missing:
            self._fetch_vectors(missing, cursor=cursor)
        return {
            key: self._cache[(key, expected_hashes[key])]
            for key in fresh if (key, expected_hashes[key]) in self._cache
        }
