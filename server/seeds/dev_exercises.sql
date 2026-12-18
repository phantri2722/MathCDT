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

insert into exercises (exercise_key, equation_text, problem_kind, assume_pos, statement, reviewed_at)
values
    ('poly-expand-square-minus', '(x - 3)^2', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-square-coefficient', '(2*x + 3)^2', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-factor-diff-squares-9', 'x^2 - 9', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-diff-squares-scaled', '4*x^2 - 25', 'factor', false, 'Phân tích đa thức thành nhân tử.', now())
on conflict (exercise_key) do nothing;

insert into exercises (exercise_key, equation_text, problem_kind, assume_pos, statement, reviewed_at)
values
    ('adaptive-quadratic-equation-1', 'x^2-3=0', 'equation', false, null, now()),
    ('adaptive-quadratic-equation-2', 'x^2-5=0', 'equation', false, null, now()),
    ('adaptive-rational-equation-1', '2/(x-3)=4', 'equation', false, null, now()),
    ('adaptive-rational-equation-2', '3/(x+1)=6', 'equation', false, null, now()),
    ('adaptive-absolute-value-equation-1', 'abs(x-2)=3', 'equation', false, null, now()),
    ('adaptive-absolute-value-equation-2', 'abs(x+4)=7', 'equation', false, null, now()),
    ('adaptive-inequality-solution-set-1', 'x^2-9<=0', 'equation', false, null, now()),
    ('adaptive-inequality-solution-set-2', 'x^2-16<=0', 'equation', false, null, now()),
    ('adaptive-linear-system-1', 'x+y=7 and x-y=1', 'equation', false, null, now()),
    ('adaptive-linear-system-2', 'x+y=9 and x-y=3', 'equation', false, null, now()),
    ('adaptive-pythagorean-length-1', 'c^2=5^2+12^2', 'equation', true, null, now()),
    ('adaptive-pythagorean-length-2', 'c^2=8^2+15^2', 'equation', true, null, now()),
    ('adaptive-arithmetic-sequence-system-1', 'u_1+4*d=18 and u_1+d=6', 'equation', false, null, now()),
    ('adaptive-arithmetic-sequence-system-2', 'u_1+4*d=19 and u_1+d=7', 'equation', false, null, now()),
    ('adaptive-exponential-equation-1', '5^x=125', 'equation', false, null, now()),
    ('adaptive-circle-area-1', 'S=pi*4^2', 'evaluate', false, null, now()),
    ('adaptive-circle-area-2', 'S=pi*6^2', 'evaluate', false, null, now()),
    ('adaptive-arithmetic-sequence-term-1', 'u_n=3+(8-1)*4', 'evaluate', false, null, now()),
    ('adaptive-arithmetic-sequence-term-2', 'u_n=5+(9-1)*2', 'evaluate', false, null, now()),
    ('adaptive-fraction-arithmetic-1', '1/3+1/4', 'evaluate', false, null, now()),
    ('adaptive-fraction-arithmetic-2', '1/2+1/5', 'evaluate', false, null, now()),
    ('adaptive-greatest-common-divisor-1', 'gcd(18,30)', 'evaluate', false, null, now()),
    ('adaptive-greatest-common-divisor-2', 'gcd(28,42)', 'evaluate', false, null, now()),
    ('adaptive-least-common-multiple-1', 'lcm(18,30)', 'evaluate', false, null, now()),
    ('adaptive-least-common-multiple-2', 'lcm(28,42)', 'evaluate', false, null, now()),
    ('adaptive-radical-simplification-1', 'sqrt(12)', 'evaluate', false, null, now()),
    ('adaptive-radical-simplification-2', 'sqrt(18)', 'evaluate', false, null, now()),
    ('adaptive-radical-rationalization-1', '1/sqrt(3)', 'evaluate', false, null, now()),
    ('adaptive-radical-rationalization-2', '1/sqrt(5)', 'evaluate', false, null, now()),
    ('adaptive-radical-combination-1', 'sqrt(12)+sqrt(3)', 'evaluate', false, null, now()),
    ('adaptive-radical-combination-2', 'sqrt(18)+sqrt(2)', 'evaluate', false, null, now()),
    ('adaptive-combination-count-1', 'binomial(8,3)', 'evaluate', false, null, now()),
    ('adaptive-combination-count-2', 'binomial(9,4)', 'evaluate', false, null, now()),
    ('adaptive-factorial-evaluation-1', '6!', 'evaluate', false, null, now()),
    ('adaptive-factorial-evaluation-2', '7!', 'evaluate', false, null, now()),
    ('adaptive-combination-probability-1', 'binomial(4,2)/binomial(8,2)', 'evaluate', false, null, now()),
    ('adaptive-combination-probability-2', 'binomial(6,2)/binomial(10,2)', 'evaluate', false, null, now()),
    ('adaptive-prime-factorization-1', '180', 'prime_factor', false, null, now()),
    ('adaptive-prime-factorization-2', '540', 'prime_factor', false, null, now()),
    ('adaptive-polynomial-derivative-1', 'x^4+2*x^2-3', 'derivative', false, null, now()),
    ('adaptive-polynomial-derivative-2', '2*x^3-4*x+1', 'derivative', false, null, now()),
    ('adaptive-product-rule-derivative-1', 'x^3*sin(x)', 'derivative', false, null, now()),
    ('adaptive-product-rule-derivative-2', 'x^2*cos(x)', 'derivative', false, null, now()),
    ('adaptive-polynomial-antiderivative-1', 'x^3', 'integral', false, null, now()),
    ('adaptive-polynomial-antiderivative-2', '3*x^2+2*x', 'integral', false, null, now()),
    ('adaptive-trigonometric-antiderivative-1', '4*x+cos(x)', 'integral', false, null, now()),
    ('adaptive-trigonometric-antiderivative-2', '2*x+sin(x)', 'integral', false, null, now()),
    ('adaptive-vector-addition-1', '[2,3]+[4,5]', 'vector', false, null, now()),
    ('adaptive-vector-addition-2', '[3,1]+[2,6]', 'vector', false, null, now()),
    ('adaptive-vector-dot-product-1', '[2,3] . [4,5]', 'vector', false, null, now()),
    ('adaptive-vector-dot-product-2', '[3,1] . [2,6]', 'vector', false, null, now()),
    ('adaptive-set-union-1', 'union({2,4},{4,6})', 'set', false, null, now()),
    ('adaptive-set-union-2', 'union({1,3,5},{3,4})', 'set', false, null, now()),
    ('adaptive-set-intersection-1', 'intersection({2,4,6},{4,6,8})', 'set', false, null, now()),
    ('adaptive-set-intersection-2', 'intersection({1,3,5},{3,5,7})', 'set', false, null, now())
on conflict (exercise_key) do nothing;

-- Additional practice for exercise types with fewer than ten seed exercises.
insert into exercises (exercise_key, equation_text, problem_kind, assume_pos, statement, reviewed_at)
values
    ('poly-expand-square-5', '(x + 5)^2', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-conjugates-7', '(x - 7)*(x + 7)', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-linear-product', '(x + 2)*(x + 6)', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-distribute-negative', '-3*(x - 4)', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-quadratic-distribution', '2*x*(x + 3)', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-cube-plus-one', '(x + 1)^3', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-expand-scaled-binomial', '(3*x - 2)*(x + 4)', 'expand', false, 'Khai triển và rút gọn đa thức.', now()),
    ('poly-factor-diff-squares-49', 'x^2 - 49', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-monic-plus', 'x^2 + 8*x + 12', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-monic-mixed', 'x^2 - 3*x - 10', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-square-minus', 'x^2 - 6*x + 9', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-common-variable', '2*x^2 + 6*x', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-nonmonic-mixed', '3*x^2 + 10*x - 8', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('poly-factor-cubic-diff-squares', 'x^3 - 4*x', 'factor', false, 'Phân tích đa thức thành nhân tử.', now()),
    ('num-prime-factor-84', '84', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('num-prime-factor-96', '96', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('num-prime-factor-105', '105', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('num-prime-factor-144', '144', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('num-prime-factor-225', '225', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('num-prime-factor-343', '343', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('num-prime-factor-420', '420', 'prime_factor', false, 'Phân tích số đã cho thành tích các thừa số nguyên tố.', now()),
    ('calc-diff-linear-y', '7*y - 4', 'derivative', false, 'Tính đạo hàm của biểu thức theo biến xuất hiện trong đề.', now()),
    ('calc-diff-quadratic', '4*x^2 - 3*x + 8', 'derivative', false, 'Tính đạo hàm của biểu thức theo biến xuất hiện trong đề.', now()),
    ('calc-diff-quartic', 'x^4 - 2*x^3 + 5*x', 'derivative', false, 'Tính đạo hàm của biểu thức theo biến xuất hiện trong đề.', now()),
    ('calc-diff-negative-leading', '-2*x^5 + 3*x^2', 'derivative', false, 'Tính đạo hàm của biểu thức theo biến xuất hiện trong đề.', now()),
    ('calc-int-linear-y', '6*y + 2', 'integral', false, 'Tìm nguyên hàm theo biến xuất hiện trong đề và cộng hằng số c.', now()),
    ('calc-int-quadratic', '3*x^2 - 4*x + 1', 'integral', false, 'Tìm nguyên hàm theo biến xuất hiện trong đề và cộng hằng số c.', now()),
    ('calc-int-quartic', '5*x^4 + 2*x', 'integral', false, 'Tìm nguyên hàm theo biến xuất hiện trong đề và cộng hằng số c.', now()),
    ('calc-int-shifted-power', '2*(x + 1)^3', 'integral', false, 'Tìm nguyên hàm theo biến xuất hiện trong đề và cộng hằng số c.', now()),
    ('vec-add-3d', '[2, -3, 4] + [5, 1, -2]', 'vector', false, 'Tính kết quả của phép toán vectơ đã cho.', now()),
    ('vec-add-negatives', '[-2, -5] + [-3, 4]', 'vector', false, 'Tính kết quả của phép toán vectơ đã cho.', now()),
    ('vec-add-cancellation', '[3, 0, -2] + [-3, 4, 2]', 'vector', false, 'Tính kết quả của phép toán vectơ đã cho.', now()),
    ('vec-dot-orthogonal', '[2, 3] . [3, -2]', 'vector', false, 'Tính kết quả của phép toán vectơ đã cho.', now()),
    ('set-union-disjoint', 'union({1, 4}, {2, 6})', 'set', false, 'Tìm tập hợp kết quả của phép toán đã cho.', now()),
    ('set-union-subset', 'union({-2, 0, 2}, {0, 2})', 'set', false, 'Tìm tập hợp kết quả của phép toán đã cho.', now()),
    ('set-intersection-disjoint', 'intersection({1, 3}, {2, 4})', 'set', false, 'Tìm tập hợp kết quả của phép toán đã cho.', now()),
    ('set-intersection-subset', 'intersection({0, 1, 2, 3}, {1, 3})', 'set', false, 'Tìm tập hợp kết quả của phép toán đã cho.', now())
on conflict (exercise_key) do nothing;

-- Difficulty anchors for the AI batch assignment demo (docs/practice/difficulty-anchor-proposals.md)
insert into exercises (exercise_key, equation_text, problem_kind, assume_pos, statement, reviewed_at)
values
    ('anchor-linear-equation-both-sides-1', '2*x=x+5', 'equation', false, null, now()),
    ('anchor-linear-equation-both-sides-2', '3*x=x+8', 'equation', false, null, now()),
    ('anchor-linear-equation-distribution-1', '3*(x+1)=9', 'equation', false, null, now()),
    ('anchor-linear-equation-distribution-2', '2*(x-1)=6', 'equation', false, null, now()),
    ('anchor-linear-equation-solution-cases-1', 'x+1=x+3', 'equation', false, null, now()),
    ('anchor-linear-equation-solution-cases-2', 'x+5=x+2', 'equation', false, null, now()),
    ('anchor-prime-factorization-1', '12', 'prime_factor', false, null, now()),
    ('anchor-prime-factorization-2', '30', 'prime_factor', false, null, now()),
    ('anchor-fraction-arithmetic-1', '2/7 + 3/7', 'evaluate', false, null, now()),
    ('anchor-fraction-arithmetic-2', '5/9 - 2/9', 'evaluate', false, null, now()),
    ('anchor-polynomial-antiderivative-1', '6*x^5-4*x^3+3*x^2-7', 'integral', false, null, now()),
    ('anchor-polynomial-antiderivative-2', '2*x^3-x^2/3+5*x-4', 'integral', false, null, now()),
    ('anchor-product-rule-derivative-1', '(x^2+3*x)*cos(x)', 'derivative', false, null, now()),
    ('anchor-product-rule-derivative-2', 'x^2*ln(x)', 'derivative', false, null, now()),
    ('anchor-set-intersection-1', 'intersection(union({1,2,3},{4,5}),{2,4,6,8})', 'set', false, null, now()),
    ('anchor-set-intersection-2', 'intersection(setdifference({1,2,3,4,5,6},{1,3}),union({4,6},{7,8}))', 'set', false, null, now()),
    ('anchor-vector-dot-product-1', '[2, -1, 3] . [4, 5, -2]', 'vector', false, null, now()),
    ('anchor-vector-dot-product-2', '[1, 2, 3] . [4, -5, 6]', 'vector', false, null, now())
on conflict (exercise_key) do nothing;

commit;
