# Bước 1 (Ablation tách riêng) — Cùng `problem_kind` vs Xuyên `problem_kind`

- Số cặp bất đồng trên 22 kỹ năng 3-bài: 5.
- Thang chấm 3 mức: `A tốt hơn` | `B tốt hơn` | `Ngang nhau` (cùng rubric ở bảng chính).

## Cặp 1: Kỹ năng nguồn `arithmetic-sequence-system`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `seq-arithmetic-system` · **Kỹ năng**: Tìm số hạng đầu và công sai (`arithmetic-sequence-system`) · **Dạng**: `equation`
- **Biểu thức**: `u_1 + 4*d = 14 and u_1 + d = 5`
- **Đề bài lời văn**: Tìm số hạng đầu u_1 và công sai d của cấp số cộng biết u_5 = 14 và u_2 = 5.

**Phương án A:**
- **Mã bài**: `seq-arithmetic-term` · **Kỹ năng**: Tính số hạng cấp số cộng (`arithmetic-sequence-term`) · **Dạng**: `evaluate`
- **Biểu thức**: `u_n = 2 + (10 - 1)*3`
- **Đề bài lời văn**: Cho cấp số cộng có u_1 = 2 và công sai d = 3. Tính số hạng thứ 10 (u_n).

**Phương án B:**
- **Mã bài**: `stack-system-2` · **Kỹ năng**: Giải hệ phương trình bậc nhất (`linear-system`) · **Dạng**: `equation`
- **Biểu thức**: `x + y = 5 and x - y = 1`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`

---

## Cặp 2: Kỹ năng nguồn `arithmetic-sequence-term`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `seq-arithmetic-term` · **Kỹ năng**: Tính số hạng cấp số cộng (`arithmetic-sequence-term`) · **Dạng**: `evaluate`
- **Biểu thức**: `u_n = 2 + (10 - 1)*3`
- **Đề bài lời văn**: Cho cấp số cộng có u_1 = 2 và công sai d = 3. Tính số hạng thứ 10 (u_n).

**Phương án A:**
- **Mã bài**: `num-fraction-add` · **Kỹ năng**: Tính toán với phân số (`fraction-arithmetic`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/2 + 1/3`
- **Đề bài lời văn**: Tính giá trị biểu thức phân số và đưa về phân số tối giản.

**Phương án B:**
- **Mã bài**: `adaptive-arithmetic-sequence-system-2` · **Kỹ năng**: Tìm số hạng đầu và công sai (`arithmetic-sequence-system`) · **Dạng**: `equation`
- **Biểu thức**: `u_1+4*d=19 and u_1+d=7`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`

---

## Cặp 3: Kỹ năng nguồn `circle-area`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

**Phương án A:**
- **Mã bài**: `adaptive-pythagorean-length-1` · **Kỹ năng**: Tính độ dài theo định lý Pythagore (`pythagorean-length`) · **Dạng**: `equation`
- **Biểu thức**: `c^2=5^2+12^2`

**Phương án B:**
- **Mã bài**: `comb-factorial-5` · **Kỹ năng**: Tính giai thừa (`factorial-evaluation`) · **Dạng**: `evaluate`
- **Biểu thức**: `5!`
- **Đề bài lời văn**: Tính giá trị của 5!.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`

---

## Cặp 4: Kỹ năng nguồn `fraction-arithmetic`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `num-fraction-add` · **Kỹ năng**: Tính toán với phân số (`fraction-arithmetic`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/2 + 1/3`
- **Đề bài lời văn**: Tính giá trị biểu thức phân số và đưa về phân số tối giản.

**Phương án A:**
- **Mã bài**: `linear-fraction-two-terms` · **Kỹ năng**: Giải phương trình có phân số (`linear-equation-fractions`) · **Dạng**: `equation`
- **Biểu thức**: `x/3+1/2=1`

**Phương án B:**
- **Mã bài**: `adaptive-radical-rationalization-1` · **Kỹ năng**: Trục căn thức ở mẫu (`radical-rationalization`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/sqrt(3)`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`

---

## Cặp 5: Kỹ năng nguồn `product-rule-derivative`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `calc-diff-product` · **Kỹ năng**: Tính đạo hàm của tích (`product-rule-derivative`) · **Dạng**: `derivative`
- **Biểu thức**: `x^2*sin(x)`
- **Đề bài lời văn**: Tính đạo hàm của tích x^2*sin(x) theo biến x.

**Phương án A:**
- **Mã bài**: `calc-diff-negative-leading` · **Kỹ năng**: Tính đạo hàm đa thức (`polynomial-derivative`) · **Dạng**: `derivative`
- **Biểu thức**: `-2*x^5 + 3*x^2`
- **Đề bài lời văn**: Tính đạo hàm của biểu thức theo biến xuất hiện trong đề.

**Phương án B:**
- **Mã bài**: `adaptive-trigonometric-antiderivative-2` · **Kỹ năng**: Tìm nguyên hàm lượng giác (`trigonometric-antiderivative`) · **Dạng**: `integral`
- **Biểu thức**: `2*x+sin(x)`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`

---
