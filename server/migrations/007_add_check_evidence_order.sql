begin;

alter table practice_checks
    add column recorded_state_version bigint,
    add constraint practice_checks_positive_recorded_state_version
        check (recorded_state_version > 0);

commit;
