begin;

alter table exercises
    add column visibility text not null default 'public',
    add constraint exercises_visibility_allowed
        check (visibility in ('public', 'assigned'));

create table exercise_assignments (
    id bigint generated always as identity primary key,
    exercise_id bigint not null,
    student_id bigint not null,
    assigned_by bigint,
    note text,
    due_at timestamptz,
    assigned_at timestamptz not null default now(),
    revoked_at timestamptz,
    constraint exercise_assignments_exercise_fk
        foreign key (exercise_id) references exercises (id) on delete restrict,
    constraint exercise_assignments_student_fk
        foreign key (student_id) references accounts (id) on delete cascade,
    constraint exercise_assignments_assigner_fk
        foreign key (assigned_by) references accounts (id) on delete set null,
    constraint exercise_assignments_note_not_blank
        check (note is null or btrim(note) <> '')
);

create unique index exercise_assignments_active_unique_idx
    on exercise_assignments (exercise_id, student_id)
    where revoked_at is null;

create index exercise_assignments_student_idx
    on exercise_assignments (student_id, assigned_at desc, id desc);

create index exercise_assignments_assigner_idx
    on exercise_assignments (assigned_by, assigned_at desc, id desc);

commit;
