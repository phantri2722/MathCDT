begin;

alter table accounts
    add column email text not null,
    add column password_hash text not null,
    add column verified_at timestamptz,
    add column session_epoch integer not null default 0,
    add constraint accounts_email_key unique (email),
    add constraint accounts_email_normalized
        check (email = lower(btrim(email)) and email <> ''),
    add constraint accounts_password_hash_not_blank check (btrim(password_hash) <> ''),
    add constraint accounts_session_epoch_nonnegative check (session_epoch >= 0);

commit;
