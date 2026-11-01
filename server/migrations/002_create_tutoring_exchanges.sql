begin;

-- Referenced by the exchange's exact attempt/step/check binding.
alter table practice_checks
    add constraint practice_checks_attempt_step_id_key
    unique (attempt_id, step_id, id);

create table tutoring_exchanges (
    id bigint generated always as identity primary key,
    attempt_id bigint not null,
    client_request_key uuid not null,
    selected_step_id bigint,
    check_id bigint,
    parent_exchange_id bigint,
    attempt_state_version bigint not null,
    context_manifest jsonb not null,
    question text not null,
    student_reasoning text,
    help_level text not null,
    presentation text not null default 'standard',
    status text not null default 'pending',
    published_response jsonb,
    published_assistance text,
    model_id text not null,
    prompt_version text not null,
    policy_version text not null,
    returned_model_version text,
    usage jsonb,
    latency_ms integer,
    failure_code text,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null default (now() + interval '120 seconds'),
    finished_at timestamptz,
    published_at timestamptz,

    constraint tutoring_exchanges_attempt_id_id_key unique (attempt_id, id),
    constraint tutoring_exchanges_attempt_client_key
        unique (attempt_id, client_request_key),
    constraint tutoring_exchanges_attempt_fk
        foreign key (attempt_id) references practice_attempts (id) on delete restrict,
    constraint tutoring_exchanges_step_fk
        foreign key (attempt_id, selected_step_id)
        references practice_steps (attempt_id, id) on delete restrict,
    constraint tutoring_exchanges_check_fk
        foreign key (attempt_id, selected_step_id, check_id)
        references practice_checks (attempt_id, step_id, id) on delete restrict,
    constraint tutoring_exchanges_parent_fk
        foreign key (attempt_id, parent_exchange_id)
        references tutoring_exchanges (attempt_id, id) on delete restrict,

    constraint tutoring_exchanges_positive_ids check (
        id > 0 and attempt_id > 0
        and (selected_step_id is null or selected_step_id > 0)
        and (check_id is null or check_id > 0)
        and (parent_exchange_id is null or parent_exchange_id > 0)
    ),
    constraint tutoring_exchanges_selection_pair check (
        (selected_step_id is null) = (check_id is null)
    ),
    constraint tutoring_exchanges_parent_precedes_child check (
        parent_exchange_id is null or parent_exchange_id < id
    ),
    constraint tutoring_exchanges_version_nonnegative check (attempt_state_version >= 0),
    constraint tutoring_exchanges_question_valid check (
        char_length(question) between 1 and 2000 and btrim(question) <> ''
    ),
    constraint tutoring_exchanges_reasoning_valid check (
        student_reasoning is null or (
            char_length(student_reasoning) between 1 and 2000
            and btrim(student_reasoning) <> ''
        )
    ),
    constraint tutoring_exchanges_help_level_allowed check (
        help_level in ('concept', 'hint', 'worked_step', 'full_solution')
    ),
    constraint tutoring_exchanges_presentation_allowed check (
        presentation in ('standard', 'simpler', 'different_explanation', 'example')
    ),
    constraint tutoring_exchanges_example_permission check (
        presentation <> 'example' or help_level in ('concept', 'hint')
    ),
    constraint tutoring_exchanges_status_allowed check (
        status in ('pending', 'published', 'failed', 'rejected', 'stale')
    ),
    constraint tutoring_exchanges_assistance_allowed check (
        published_assistance in ('concept', 'hint', 'worked_step', 'full_solution', 'clarification')
    ),
    constraint tutoring_exchanges_configuration_valid check (
        btrim(model_id) <> '' and btrim(policy_version) <> ''
        and prompt_version ~ '^[0-9a-f]{64}$'
    ),
    constraint tutoring_exchanges_manifest_object check (
        jsonb_typeof(context_manifest) = 'object'
    ),
    constraint tutoring_exchanges_response_object check (
        published_response is null or jsonb_typeof(published_response) = 'object'
    ),
    constraint tutoring_exchanges_usage_object check (
        usage is null or jsonb_typeof(usage) = 'object'
    ),
    constraint tutoring_exchanges_latency_nonnegative check (latency_ms >= 0),
    constraint tutoring_exchanges_times_valid check (
        expires_at > created_at
        and (finished_at is null or finished_at >= created_at)
    ),
    constraint tutoring_exchanges_failure_not_blank check (
        failure_code is null or btrim(failure_code) <> ''
    ),
    constraint tutoring_exchanges_lifecycle_valid check (
        (
            status = 'pending'
            and published_response is null and published_assistance is null
            and finished_at is null and published_at is null and failure_code is null
        ) or (
            status = 'published'
            and published_response is not null and published_assistance is not null
            and finished_at is not null and published_at is not null
            and published_at = finished_at and published_at < expires_at
            and failure_code is null
        ) or (
            status in ('failed', 'rejected', 'stale')
            and published_response is null and published_assistance is null
            and finished_at is not null and published_at is null
            and failure_code is not null
        )
    ),
    -- COALESCE prevents missing JSON fields from passing CHECK as SQL NULL.
    -- Full candidate shape, math, current revisions and parent publication are
    -- validated by the service; row checks do not enforce terminal immutability.
    constraint tutoring_exchanges_published_type_matches check (
        status <> 'published' or coalesce(
            published_response ->> 'assistance_type' = published_assistance
            and (
                (published_response ->> 'kind' = 'answer' and published_assistance = help_level)
                or (published_response ->> 'kind' = 'clarification' and published_assistance = 'clarification')
            ),
            false
        )
    )
);

create unique index tutoring_exchanges_one_pending_idx
    on tutoring_exchanges (attempt_id) where status = 'pending';

create index tutoring_exchanges_selection_idx
    on tutoring_exchanges (attempt_id, selected_step_id, check_id);

create index tutoring_exchanges_parent_idx
    on tutoring_exchanges (attempt_id, parent_exchange_id);

commit;
