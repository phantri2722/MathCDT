begin;

alter table exercises
    add column difficulty_rank integer,
    add constraint exercises_positive_difficulty_rank check (difficulty_rank > 0);

create table skills (
    id bigint generated always as identity primary key,
    skill_key text not null unique,
    name_vi text not null,
    description_vi text,
    retired_at timestamptz,
    constraint skills_key_not_blank check (btrim(skill_key) <> ''),
    constraint skills_name_not_blank check (btrim(name_vi) <> '')
);

create table exercise_skills (
    exercise_id bigint not null,
    skill_id bigint not null,
    reviewed_by_account_id bigint,
    reviewed_at timestamptz not null,
    primary key (exercise_id, skill_id),
    constraint exercise_skills_exercise_fk
        foreign key (exercise_id) references exercises (id) on delete restrict,
    constraint exercise_skills_skill_fk
        foreign key (skill_id) references skills (id) on delete restrict,
    constraint exercise_skills_reviewer_fk
        foreign key (reviewed_by_account_id) references accounts (id) on delete set null
);

create index exercise_skills_skill_exercise_idx on exercise_skills (skill_id, exercise_id);
create index exercise_skills_reviewer_idx on exercise_skills (reviewed_by_account_id);

create table error_patterns (
    id bigint generated always as identity primary key,
    pattern_key text not null,
    revision_number integer not null,
    skill_id bigint not null,
    label_vi text not null,
    explanation_vi text not null,
    reviewed_at timestamptz not null,
    retired_at timestamptz,
    constraint error_patterns_key_revision_key unique (pattern_key, revision_number),
    constraint error_patterns_skill_fk
        foreign key (skill_id) references skills (id) on delete restrict,
    constraint error_patterns_key_not_blank check (btrim(pattern_key) <> ''),
    constraint error_patterns_positive_revision check (revision_number > 0)
);

create index error_patterns_skill_idx on error_patterns (skill_id);

-- Practice persistence checks the outcome and structural signature before writing a match.
create table error_observations (
    check_id bigint primary key,
    error_pattern_id bigint not null,
    recorded_at timestamptz not null default now(),
    constraint error_observations_check_fk
        foreign key (check_id) references practice_checks (id) on delete cascade,
    constraint error_observations_pattern_fk
        foreign key (error_pattern_id) references error_patterns (id) on delete restrict
);

create index error_observations_pattern_idx on error_observations (error_pattern_id);

commit;
