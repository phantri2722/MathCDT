begin;

alter table accounts
    add column role text not null default 'student',
    add constraint accounts_role_allowed
        check (role in ('student', 'teacher', 'admin'));

alter table exercises
    add column author_id bigint null,
    add constraint exercises_author_fk
        foreign key (author_id) references accounts (id) on delete set null;

alter table practice_attempts
    drop constraint practice_attempts_owner_fk,
    add constraint practice_attempts_owner_fk
        foreign key (owner_id) references accounts (id) on delete cascade;

alter table practice_steps
    drop constraint practice_steps_attempt_fk,
    add constraint practice_steps_attempt_fk
        foreign key (attempt_id) references practice_attempts (id) on delete cascade;

alter table practice_checks
    drop constraint practice_checks_step_fk,
    add constraint practice_checks_step_fk
        foreign key (attempt_id, step_id)
        references practice_steps (attempt_id, id) on delete cascade;

alter table practice_checks
    drop constraint practice_checks_predecessor_fk,
    add constraint practice_checks_predecessor_fk
        foreign key (attempt_id, predecessor_step_id)
        references practice_steps (attempt_id, id) on delete cascade;

alter table tutoring_exchanges
    drop constraint tutoring_exchanges_attempt_fk,
    add constraint tutoring_exchanges_attempt_fk
        foreign key (attempt_id) references practice_attempts (id) on delete cascade;

alter table tutoring_exchanges
    drop constraint tutoring_exchanges_step_fk,
    add constraint tutoring_exchanges_step_fk
        foreign key (attempt_id, selected_step_id)
        references practice_steps (attempt_id, id) on delete cascade;

alter table tutoring_exchanges
    drop constraint tutoring_exchanges_check_fk,
    add constraint tutoring_exchanges_check_fk
        foreign key (attempt_id, selected_step_id, check_id)
        references practice_checks (attempt_id, step_id, id) on delete cascade;

alter table tutoring_exchanges
    drop constraint tutoring_exchanges_parent_fk,
    add constraint tutoring_exchanges_parent_fk
        foreign key (attempt_id, parent_exchange_id)
        references tutoring_exchanges (attempt_id, id) on delete cascade;

commit;
