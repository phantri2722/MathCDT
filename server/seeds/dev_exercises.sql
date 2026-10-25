-- Dev-only sample data, safe to re-run, never apply to production.

begin;

insert into accounts (created_at)
select now()
where not exists (select from accounts);

insert into exercises (exercise_key, equation_text, reviewed_at)
values
    ('linear-distribute', '2(x+3)=10', now()),
    ('linear-two-step', '3x-5=7', now()),
    ('linear-both-sides', '5x+2=2x+11', now()),
    ('linear-fraction', 'x/2+1=4', now())
on conflict (exercise_key) do nothing;

commit;
