alter table practice_attempts add column hidden_at timestamptz;
alter table practice_steps add column removed boolean not null default false;
