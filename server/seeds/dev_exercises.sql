-- Dev-only sample data, safe to re-run, never apply to production.

begin;

insert into exercises (exercise_key, equation_text, reviewed_at)
values
    -- Original 4 exercises
    ('linear-distribute', '2*(x+3)=10', now()),
    ('linear-two-step', '3*x-5=7', now()),
    ('linear-both-sides', '5*x+2=2*x+11', now()),
    ('linear-fraction', 'x/2+1=4', now()),

    -- Category 1: One-step equations
    ('linear-one-step-add', 'x+7=12', now()),
    ('linear-one-step-sub', 'x+8=3', now()),
    ('linear-one-step-zero', '6*x=0', now()),
    ('linear-one-step-fraction', '3*x=7', now()),
    ('linear-one-step-neg-fraction', '-4*x=6', now()),

    -- Category 2: Two-step equations
    ('linear-two-step-neg-coeff', '-2*x+7=15', now()),
    ('linear-two-step-fraction-result', '4*x+3=10', now()),
    ('linear-two-step-zero', '5*x-15=-15', now()),
    ('linear-two-step-neg-fraction', '-6*x-5=4', now()),

    -- Category 3: Distribution and parentheses
    ('linear-distribute-neg', '-3*(x-4)=18', now()),
    ('linear-distribute-zero', '4*(2*x+5)=20', now()),
    ('linear-distribute-fraction', '3*(x-2)=5', now()),
    ('linear-distribute-minus-outer', '-(x+5)=2', now()),

    -- Category 4: Variables on both sides
    ('linear-both-sides-neg', '7*x+20=2*x+5', now()),
    ('linear-both-sides-zero', '4*x-9=-2*x-9', now()),
    ('linear-both-sides-fraction', '6*x-1=2*x+6', now()),
    ('linear-both-sides-neg-fraction', '3*x+4=8*x+7', now()),

    -- Category 5: Fractions with constant denominators
    ('linear-fraction-grouped', '(x+5)/3=4', now()),
    ('linear-fraction-neg', 'x/3-5=-7', now()),
    ('linear-fraction-two-terms', 'x/3+1/2=1', now()),
    ('linear-fraction-zero', '(2*x+8)/4=2', now()),

    -- Category 6: Decimal coefficients
    ('linear-decimal-simple', '0.4*x+1.2=3.6', now()),
    ('linear-decimal-neg', '1.5*x-4.5=-7.5', now()),
    ('linear-decimal-both-sides', '0.8*x-1.4=0.3*x+1.1', now()),
    ('linear-decimal-fraction', '0.6*x+0.5=1.4', now()),
    ('linear-decimal-zero', '2.5*x+0.75=0.75', now()),

    -- Category 7: Mixed, multistep equations
    ('linear-multistep-distribute-both', '3*(x-2)=2*(x+4)', now()),
    ('linear-multistep-combine', '3*(2*x+5)-2*x=3', now()),
    ('linear-multistep-fractions', '(x-1)/2+2*x=7', now()),
    ('linear-multistep-fraction-result', '5*(x-1)=2*(x+1)', now()),
    ('linear-multistep-zero', '3*(2*x+4)=4*(x+3)', now()),

    -- Category 8: Special solution cases (no solution / infinitely many)
    ('linear-special-empty-simple', '2*x+3=2*x+7', now()),
    ('linear-special-allreal-simple', '3*x+6=3*(x+2)', now()),
    ('linear-special-empty-distribute', '4*(x-1)=2*(2*x+1)', now()),
    ('linear-special-allreal-multistep', '2*(2*x-3)+5=4*x-1', now()),
    ('linear-special-empty-fraction', '(x+4)/2=x/2+1', now()),

    -- Category 9: Advanced STACK exercises (quadratic, rational, abs, inequalities, systems)
    ('stack-quad-irrational', 'x^2 - 2 = 0', now()),
    ('stack-rational-1', '1/(x - 1) = 2', now()),
    ('stack-abs-1', 'abs(x - 3) = 5', now()),
    ('stack-ineq-quad', 'x^2 - 4 <= 0', now()),
    ('stack-system-2', 'x + y = 5 and x - y = 1', now())
on conflict (exercise_key) do nothing;

commit;
