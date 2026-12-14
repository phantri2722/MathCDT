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

-- Category 10: Phase 1 STACK math expansion (evaluate, expand, factor, prime_factor, assume_pos)
insert into exercises (exercise_key, equation_text, problem_kind, assume_pos, statement, reviewed_at)
values
    ('geom-circle-area', 'S = pi*5^2', 'evaluate', false, 'Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.', now()),
    ('geom-pythagoras-pos', 'c^2 = 3^2 + 4^2', 'equation', true, 'Tam giác vuông có hai cạnh góc vuông dài 3 và 4. Tìm độ dài cạnh huyền c (c > 0).', now()),
    ('seq-arithmetic-term', 'u_n = 2 + (10 - 1)*3', 'evaluate', false, 'Cho cấp số cộng có u_1 = 2 và công sai d = 3. Tính số hạng thứ 10 (u_n).', now()),
    ('seq-arithmetic-system', 'u_1 + 4*d = 14 and u_1 + d = 5', 'equation', false, 'Tìm số hạng đầu u_1 và công sai d của cấp số cộng biết u_5 = 14 và u_2 = 5.', now()),
    ('num-fraction-add', '1/2 + 1/3', 'evaluate', false, 'Tính giá trị biểu thức phân số và đưa về phân số tối giản.', now()),
    ('num-gcd-basic', 'gcd(24, 36)', 'evaluate', false, 'Tìm ước chung lớn nhất của 24 và 36.', now()),
    ('num-lcm-basic', 'lcm(12, 18)', 'evaluate', false, 'Tìm bội chung nhỏ nhất của 12 và 18.', now()),
    ('poly-expand-square', '(x + 1)^2', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-factor-diff-squares', 'x^2 - 4', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('num-prime-factor-360', '360', 'prime_factor', false, 'Phân tích số 360 thành tích các thừa số nguyên tố.', now()),

    -- Category 11: Phase 1 radical polish + Phase 2 (combinatorics, exp, log)
    ('rad-simplify-8', 'sqrt(8)', 'evaluate', false, 'Rút gọn biểu thức căn bậc hai.', now()),
    ('rad-rationalize-2', '1/sqrt(2)', 'evaluate', false, 'Trục căn thức ở mẫu.', now()),
    ('rad-combine-basic', 'sqrt(8) + sqrt(2)', 'evaluate', false, 'Rút gọn tổng các căn thức đồng dạng.', now()),
    ('comb-choose-10-3', 'binomial(10, 3)', 'evaluate', false, 'Tính tổ hợp chập 3 của 10.', now()),
    ('comb-factorial-5', '5!', 'evaluate', false, 'Tính giá trị của 5!.', now()),
    ('comb-prob-basic', 'binomial(5, 2)/binomial(10, 2)', 'evaluate', false, 'Tính xác suất rút được 2 bi đỏ từ 5 bi đỏ và 5 bi xanh.', now()),
    ('exp-basic-1', '2^x = 8', 'equation', false, 'Giải phương trình mũ cơ bản.', now()),
    ('exp-linear-1', '3^(2*x - 1) = 27', 'equation', false, 'Giải phương trình mũ đưa về cùng cơ số.', now()),
    ('log-ln-1', 'ln(x) = 2', 'equation', false, 'Giải phương trình logarit tự nhiên.', now()),
    ('log-lg-1', 'lg(x) = 2', 'equation', false, 'Giải phương trình logarit thập phân.', now()),
    ('log-base2-1', 'logbase(x, 2) = 3', 'equation', false, 'Giải phương trình logarit cơ số 2.', now()),

    -- Category 12: Phase 3 algebraic final-answer kinds (derivative, integral, vector, set)
    ('calc-diff-poly', 'x^3 + 3*x^2 - 5', 'derivative', false, 'Tính đạo hàm của đa thức theo biến x.', now()),
    ('calc-diff-product', 'x^2*sin(x)', 'derivative', false, 'Tính đạo hàm của tích x^2*sin(x) theo biến x.', now()),
    ('calc-int-poly', 'x^2', 'integral', false, 'Tìm nguyên hàm của x^2 (nhớ cộng hằng số c).', now()),
    ('calc-int-trig', '2*x + cos(x)', 'integral', false, 'Tìm nguyên hàm của 2*x + cos(x) (nhớ cộng hằng số c).', now()),
    ('vec-add-2d', '[1, 2] + [3, 4]', 'vector', false, 'Tính tổng hai vectơ [1, 2] và [3, 4].', now()),
    ('vec-dot-2d', '[1, 2] . [3, 4]', 'vector', false, 'Tính tích vô hướng của hai vectơ [1, 2] và [3, 4].', now()),
    ('set-union-basic', 'union({1, 2}, {2, 3})', 'set', false, 'Tìm hợp của hai tập hợp {1, 2} và {2, 3}.', now()),
    ('set-intersection-basic', 'intersection({1, 2, 3}, {2, 3, 4})', 'set', false, 'Tìm giao của hai tập hợp {1, 2, 3} và {2, 3, 4}.', now())
on conflict (exercise_key) do nothing;

commit;
