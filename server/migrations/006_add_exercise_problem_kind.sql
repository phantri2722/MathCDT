begin;

-- Note: `statement` is display-only problem description text; text context is not yet
-- processed, parsed, or graded by STACK.
alter table exercises
    add column problem_kind text not null default 'equation',
    add column assume_pos boolean not null default false,
    add column statement text,
    add constraint exercises_problem_kind_allowed
        check (problem_kind in ('equation', 'evaluate', 'expand', 'factor', 'prime_factor')),
    add constraint exercises_assume_pos_only_equation
        check (not assume_pos or problem_kind = 'equation'),
    add constraint exercises_statement_not_blank
        check (statement is null or btrim(statement) <> '');

comment on column exercises.statement is
    'Display-only problem statement text; text context is not yet processed or graded by STACK.';

alter table practice_attempts
    add column problem_kind text not null default 'equation',
    add column assume_pos boolean not null default false,
    add column statement text,
    add constraint practice_attempts_problem_kind_allowed
        check (problem_kind in ('equation', 'evaluate', 'expand', 'factor', 'prime_factor')),
    add constraint practice_attempts_assume_pos_only_equation
        check (not assume_pos or problem_kind = 'equation'),
    add constraint practice_attempts_statement_not_blank
        check (statement is null or btrim(statement) <> '');

comment on column practice_attempts.statement is
    'Snapshot of display-only problem statement text; text context is not yet processed or graded by STACK.';

commit;
