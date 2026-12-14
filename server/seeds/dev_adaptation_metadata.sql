-- Apply after dev_exercises.sql. Development fixtures only.
begin;

insert into skills (skill_key, name_vi)
values ('linear-equation-balance', 'Thực hiện cùng một phép biến đổi ở hai vế')
on conflict (skill_key) do nothing;

with reviewed(exercise_key, equation_text) as (
    values ('linear-two-step', '3*x-5=7'),
           ('linear-two-step-neg-coeff', '-2*x+7=15'),
           ('linear-two-step-zero', '5*x-15=-15')
), tagged as (
    update exercises e set difficulty_rank = 2
    from reviewed r
    where e.exercise_key = r.exercise_key and e.equation_text = r.equation_text
      and e.reviewed_at is not null
    returning e.id
)
insert into exercise_skills (exercise_id, skill_id, reviewed_at)
select tagged.id, skills.id, now()
from tagged cross join skills
where skill_key = 'linear-equation-balance'
on conflict (exercise_id, skill_id) do nothing;

insert into error_patterns (
    pattern_key, revision_number, skill_id, label_vi, explanation_vi, reviewed_at
)
select 'wrong-sign-constant-transfer', 1, id, 'Sai dấu khi chuyển hạng tử',
       'Để khử hạng tử hằng ở một vế, hãy trừ cùng hạng tử đó ở cả hai vế.', now()
from skills where skill_key = 'linear-equation-balance'
on conflict (pattern_key, revision_number) do nothing;

commit;
