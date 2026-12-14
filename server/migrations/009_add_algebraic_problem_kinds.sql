begin;

alter table exercises
    drop constraint exercises_problem_kind_allowed,
    add constraint exercises_problem_kind_allowed
        check (problem_kind in (
            'equation', 'evaluate', 'expand', 'factor', 'prime_factor',
            'derivative', 'integral', 'vector', 'set'
        ));

alter table practice_attempts
    drop constraint practice_attempts_problem_kind_allowed,
    add constraint practice_attempts_problem_kind_allowed
        check (problem_kind in (
            'equation', 'evaluate', 'expand', 'factor', 'prime_factor',
            'derivative', 'integral', 'vector', 'set'
        ));

commit;
