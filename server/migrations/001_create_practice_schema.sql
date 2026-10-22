begin;

create table accounts (
    id bigint generated always as identity primary key,
    created_at timestamptz not null default now()
);

create table exercises (
    id bigint generated always as identity primary key,
    exercise_key text not null unique,
    equation_text text not null,
    reviewed_at timestamptz,
    retired_at timestamptz,
    constraint exercises_key_not_blank check (btrim(exercise_key) <> ''),
    constraint exercises_equation_not_blank check (btrim(equation_text) <> '')
);

create table practice_attempts (
    id bigint generated always as identity primary key,
    owner_id bigint not null,
    exercise_id bigint not null,
    original_equation text not null,
    client_attempt_key uuid not null,
    state_version bigint not null default 0,
    completed boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint practice_attempts_owner_fk
        foreign key (owner_id) references accounts (id) on delete restrict,
    constraint practice_attempts_exercise_fk
        foreign key (exercise_id) references exercises (id) on delete restrict,
    constraint practice_attempts_owner_client_key
        unique (owner_id, client_attempt_key),
    constraint practice_attempts_original_equation_not_blank
        check (btrim(original_equation) <> ''),
    constraint practice_attempts_state_version_nonnegative
        check (state_version >= 0)
);

create table practice_steps (
    id bigint generated always as identity primary key,
    attempt_id bigint not null,
    position integer not null,
    revision_number integer not null,
    client_submission_key uuid not null,
    equation_text text not null,
    submitted_at timestamptz not null default now(),
    constraint practice_steps_attempt_fk
        foreign key (attempt_id) references practice_attempts (id) on delete restrict,
    constraint practice_steps_attempt_position_revision_key
        unique (attempt_id, position, revision_number),
    constraint practice_steps_attempt_client_submission_key
        unique (attempt_id, client_submission_key),
    constraint practice_steps_attempt_id_id_key
        unique (attempt_id, id),
    constraint practice_steps_position_positive check (position > 0),
    constraint practice_steps_revision_positive check (revision_number > 0),
    constraint practice_steps_equation_not_blank check (btrim(equation_text) <> '')
);

create table practice_checks (
    id bigint generated always as identity primary key,
    attempt_id bigint not null,
    step_id bigint not null,
    predecessor_step_id bigint,
    outcome text not null,
    feedback text not null,
    checked_at timestamptz not null default now(),
    constraint practice_checks_step_fk
        foreign key (attempt_id, step_id)
        references practice_steps (attempt_id, id) on delete restrict,
    constraint practice_checks_predecessor_fk
        foreign key (attempt_id, predecessor_step_id)
        references practice_steps (attempt_id, id) on delete restrict,
    constraint practice_checks_distinct_steps
        check (predecessor_step_id is null or predecessor_step_id <> step_id),
    constraint practice_checks_outcome_allowed
        check (outcome in ('valid', 'invalid', 'unsupported', 'check_failed')),
    constraint practice_checks_feedback_not_blank check (btrim(feedback) <> '')
);

create index practice_attempts_owner_updated_idx
    on practice_attempts (owner_id, updated_at desc, id);

create index practice_attempts_exercise_id_idx
    on practice_attempts (exercise_id);

create index practice_checks_pair_idx
    on practice_checks (attempt_id, step_id, predecessor_step_id, id desc);

create index practice_checks_predecessor_idx
    on practice_checks (attempt_id, predecessor_step_id)
    where predecessor_step_id is not null;

commit;
