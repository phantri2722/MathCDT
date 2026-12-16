"""Backfill and two-step cached reads of exercise_embeddings in an isolated PostgreSQL schema."""

import psycopg
import pytest

from server.backfill_exercise_embeddings import backfill
from server.src.modules.recommendations import embedding_store
from server.src.modules.recommendations.embedding_store import EmbeddingStore
from server.src.modules.recommendations.embeddings import content_hash
from tests.integration.test_adaptation_evidence import adaptation_db  # noqa: F401  (pytest fixture)

DIMS = 4
MODEL = "fake-embedding"


class FakeProvider:
    def __init__(self):
        self.calls = []

    def embed_texts(self, texts, *, task_type):
        self.calls.append(list(texts))
        return [(1.0, 0.0, 0.0, 0.0)] * len(texts)


def run(url, provider, **options):
    return backfill(url, provider, model_id=MODEL, dimensions=DIMS, **options)


def public_ids(db):
    return [row[0] for row in db.execute(
        "select id from exercises where reviewed_at is not null and retired_at is null and visibility = 'public'"
    )]


def expected(db, ids):
    # Hashes as stored by backfill: read them back, since documents are rebuilt there.
    return dict(db.execute(
        "select exercise_id, content_hash from exercise_embeddings where exercise_id = any(%s)", (ids,),
    ).fetchall())


def test_backfill_is_idempotent_and_dry_run_writes_nothing(adaptation_db):
    db, url = adaptation_db
    provider = FakeProvider()
    total = len(public_ids(db))
    assert run(url, provider, dry_run=True)["pending"] == total and not provider.calls
    assert run(url, provider)["embedded"] == total
    assert db.execute("select count(*) from exercise_embeddings").fetchone() == (total,)
    calls = len(provider.calls)
    assert run(url, provider)["embedded"] == 0 and len(provider.calls) == calls
    assert run(url, provider, force=True)["embedded"] == total


def test_backfill_never_sends_non_public_exercises_and_prune_removes_stale_rows(adaptation_db):
    db, url = adaptation_db
    db.execute("update exercises set visibility = 'assigned' where exercise_key = 'linear-two-step'")
    provider = FakeProvider()
    run(url, provider)
    assert not any("Mã định danh: linear-two-step" in text.splitlines() for batch in provider.calls for text in batch)
    db.execute("update exercises set visibility = 'public' where exercise_key = 'linear-two-step'")
    run(url, provider)
    db.execute("update exercises set retired_at = now() where exercise_key = 'linear-two-step'")
    assert run(url, provider, dry_run=True)["stale"] == 1
    assert run(url, provider, prune=True)["pruned"] == 1
    assert db.execute("select count(*) from exercise_embeddings").fetchone() == (len(public_ids(db)),)


def test_store_filters_by_visibility_hash_model_and_caches_vectors(adaptation_db, monkeypatch):
    db, url = adaptation_db
    run(url, FakeProvider())
    ids = public_ids(db)
    hashes = expected(db, ids)
    store = EmbeddingStore(url, model_id=MODEL, dimensions=DIMS)
    assert set(store.load(hashes)) == set(ids)

    # Cache hit: the vector query must not run again.
    monkeypatch.setattr(embedding_store, "_VECTOR_QUERY", "select 1/0")
    assert set(store.load(hashes)) == set(ids)

    victim, drifted, hidden = ids[0], ids[1], ids[2]
    stale_hashes = {**hashes, drifted: content_hash("edited exercise")}
    db.execute("update exercises set visibility = 'assigned' where id = %s", (hidden,))
    loaded = store.load(stale_hashes)
    assert drifted not in loaded and hidden not in loaded and victim in loaded

    db.execute("update exercises set retired_at = now() where id = %s", (victim,))
    assert victim not in store.load(hashes)
    assert EmbeddingStore(url, model_id="other-model", dimensions=DIMS).load(hashes) == {}
    assert EmbeddingStore(url, model_id=MODEL, dimensions=DIMS).load({}) == {}


def test_dimension_check_rejects_malformed_vectors(adaptation_db):
    db, _ = adaptation_db
    exercise_id = public_ids(db)[0]
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "insert into exercise_embeddings (exercise_id, model_id, dimensions, content_hash, embedding, source_text) "
            "values (%s, 'm', 3, 'h', '{1,0}', 't')", (exercise_id,),
        )


def test_store_load_reuses_open_cursor_without_opening_second_connection(adaptation_db, monkeypatch):
    db, url = adaptation_db
    run(url, FakeProvider())
    ids = public_ids(db)
    hashes = expected(db, ids)
    store = EmbeddingStore(url, model_id=MODEL, dimensions=DIMS)

    def fail_connect(*_args, **_kwargs):
        raise AssertionError("psycopg.connect must not be called when cursor is supplied")

    with psycopg.connect(url, row_factory=psycopg.rows.dict_row) as conn:
        monkeypatch.setattr(embedding_store.psycopg, "connect", fail_connect)
        with conn.cursor() as cur:
            assert set(store.load(hashes, cursor=cur)) == set(ids)
            monkeypatch.setattr(embedding_store, "_VECTOR_QUERY", "select 1/0")
            assert set(store.load(hashes, cursor=cur)) == set(ids)
            # With preloaded stored_hashes on cache hit, zero SQL queries run at all.
            monkeypatch.setattr(embedding_store, "_METADATA_QUERY", "select 1/0")
            assert set(store.load(hashes, cursor=cur, stored_hashes=hashes)) == set(ids)
            drifted = {**hashes, ids[0]: content_hash("drifted")}
            assert ids[0] not in store.load(drifted, cursor=cur, stored_hashes=hashes)
