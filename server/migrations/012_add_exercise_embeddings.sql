begin;

-- Plain real[] (no pgvector): scoring is done in-process over <= a few thousand public exercises.
create table exercise_embeddings (
    exercise_id bigint primary key references exercises (id) on delete cascade,
    model_id text not null,
    dimensions integer not null,
    content_hash text not null,
    embedding real[] not null,
    source_text text not null,
    updated_at timestamptz not null default now(),
    constraint exercise_embeddings_dimensions_match
        check (dimensions > 0 and cardinality(embedding) = dimensions)
);

commit;
