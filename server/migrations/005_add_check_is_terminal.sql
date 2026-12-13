begin;

alter table practice_checks
    add column is_terminal boolean not null default false;

commit;
