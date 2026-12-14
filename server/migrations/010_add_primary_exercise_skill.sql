begin;

alter table exercise_skills add column is_primary boolean not null default false;

create unique index exercise_skills_one_primary_idx
    on exercise_skills (exercise_id) where is_primary;

commit;
