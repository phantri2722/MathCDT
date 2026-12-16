# Bước 1 — Chấm mù theo cặp (Nhánh chính cùng `problem_kind`)

- **Đơn vị phân tích độc lập**: Kỹ năng nguồn (26 cặp bất đồng từ tập 26 kỹ năng `equation`/`evaluate`; các cặp trùng nhau được loại trước khi chấm).
- **Thang chấm 3 mức**: `A tốt hơn` | `B tốt hơn` | `Ngang nhau`
- **Rubric chấm "tốt hơn"**:
  1. Cùng chủ đề / mạch kiến thức toán học liên quan trực tiếp với kỹ năng nguồn.
  2. Không nhảy vượt cấp kiến thức một cách đột ngột.
  3. Phù hợp để học sinh luyện nối tiếp ngay sau khi làm hết bài của kỹ năng nguồn.
- **Quy tắc gộp 2 reviewer**: Cả 2 cùng chọn một phương án → tính thắng; 2 người chọn ngược nhau hoặc 1 thắng + 1 hòa → chuyển reviewer thứ 3 phân xử (hoặc tính hòa để bảo thủ).
- **Ngưỡng kiểm định dấu có hướng ($p < 0.05$, phương án thắng > đối chứng trên `n` cặp không hòa)**: `n=12: >=10`, `n=15: >=12`, `n=20: >=15`, `n=22: >=17`, `n=26: >=19`.

## Cặp 1: Kỹ năng nguồn `absolute-value-equation`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `stack-abs-1` · **Kỹ năng**: Giải phương trình trị tuyệt đối (`absolute-value-equation`) · **Dạng**: `equation`
- **Biểu thức**: `abs(x - 3) = 5`

**Phương án A:**
- **Mã bài**: `adaptive-quadratic-equation-2` · **Kỹ năng**: Giải phương trình bậc hai (`quadratic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `x^2-5=0`

**Phương án B:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: A cũng cho nghiệm ±; B chỉ là phương trình tuyến tính một nghiệm

---

## Cặp 2: Kỹ năng nguồn `arithmetic-sequence-system`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `seq-arithmetic-system` · **Kỹ năng**: Tìm số hạng đầu và công sai (`arithmetic-sequence-system`) · **Dạng**: `equation`
- **Biểu thức**: `u_1 + 4*d = 14 and u_1 + d = 5`
- **Đề bài lời văn**: Tìm số hạng đầu u_1 và công sai d của cấp số cộng biết u_5 = 14 và u_2 = 5.

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `stack-system-2` · **Kỹ năng**: Giải hệ phương trình bậc nhất (`linear-system`) · **Dạng**: `equation`
- **Biểu thức**: `x + y = 5 and x - y = 1`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: B là hệ hai ẩn, đúng mạch kiến thức

---

## Cặp 3: Kỹ năng nguồn `arithmetic-sequence-term`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `seq-arithmetic-term` · **Kỹ năng**: Tính số hạng cấp số cộng (`arithmetic-sequence-term`) · **Dạng**: `evaluate`
- **Biểu thức**: `u_n = 2 + (10 - 1)*3`
- **Đề bài lời văn**: Cho cấp số cộng có u_1 = 2 và công sai d = 3. Tính số hạng thứ 10 (u_n).

**Phương án A:**
- **Mã bài**: `num-fraction-add` · **Kỹ năng**: Tính toán với phân số (`fraction-arithmetic`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/2 + 1/3`
- **Đề bài lời văn**: Tính giá trị biểu thức phân số và đưa về phân số tối giản.

**Phương án B:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: Cả hai đều không liên quan trực tiếp đến cấp số cộng

---

## Cặp 4: Kỹ năng nguồn `circle-area`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

**Phương án A:**
- **Mã bài**: `seq-arithmetic-term` · **Kỹ năng**: Tính số hạng cấp số cộng (`arithmetic-sequence-term`) · **Dạng**: `evaluate`
- **Biểu thức**: `u_n = 2 + (10 - 1)*3`
- **Đề bài lời văn**: Cho cấp số cộng có u_1 = 2 và công sai d = 3. Tính số hạng thứ 10 (u_n).

**Phương án B:**
- **Mã bài**: `comb-factorial-5` · **Kỹ năng**: Tính giai thừa (`factorial-evaluation`) · **Dạng**: `evaluate`
- **Biểu thức**: `5!`
- **Đề bài lời văn**: Tính giá trị của 5!.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: A cùng kiểu thay số vào công thức; B không liên quan

---

## Cặp 5: Kỹ năng nguồn `combination-count`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `comb-choose-10-3` · **Kỹ năng**: Tính số tổ hợp (`combination-count`) · **Dạng**: `evaluate`
- **Biểu thức**: `binomial(10, 3)`
- **Đề bài lời văn**: Tính tổ hợp chập 3 của 10.

**Phương án A:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

**Phương án B:**
- **Mã bài**: `adaptive-combination-probability-2` · **Kỹ năng**: Tính xác suất bằng tổ hợp (`combination-probability`) · **Dạng**: `evaluate`
- **Biểu thức**: `binomial(6,2)/binomial(10,2)`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: B dùng tổ hợp trực tiếp

---

## Cặp 6: Kỹ năng nguồn `combination-probability`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `comb-prob-basic` · **Kỹ năng**: Tính xác suất bằng tổ hợp (`combination-probability`) · **Dạng**: `evaluate`
- **Biểu thức**: `binomial(5, 2)/binomial(10, 2)`
- **Đề bài lời văn**: Tính xác suất rút được 2 bi đỏ từ 5 bi đỏ và 5 bi xanh.

**Phương án A:**
- **Mã bài**: `comb-choose-10-3` · **Kỹ năng**: Tính số tổ hợp (`combination-count`) · **Dạng**: `evaluate`
- **Biểu thức**: `binomial(10, 3)`
- **Đề bài lời văn**: Tính tổ hợp chập 3 của 10.

**Phương án B:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: A là tổ hợp, điều kiện tiên quyết của xác suất tổ hợp

---

## Cặp 7: Kỹ năng nguồn `exponential-equation`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `exp-basic-1` · **Kỹ năng**: Giải phương trình mũ (`exponential-equation`) · **Dạng**: `equation`
- **Biểu thức**: `2^x = 8`
- **Đề bài lời văn**: Giải phương trình mũ cơ bản.

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `log-base2-1` · **Kỹ năng**: Giải phương trình logarit (`logarithmic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `logbase(x, 2) = 3`
- **Đề bài lời văn**: Giải phương trình logarit cơ số 2.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: Logarit là phép ngược của mũ

---

## Cặp 8: Kỹ năng nguồn `factorial-evaluation`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `comb-factorial-5` · **Kỹ năng**: Tính giai thừa (`factorial-evaluation`) · **Dạng**: `evaluate`
- **Biểu thức**: `5!`
- **Đề bài lời văn**: Tính giá trị của 5!.

**Phương án A:**
- **Mã bài**: `adaptive-combination-count-2` · **Kỹ năng**: Tính số tổ hợp (`combination-count`) · **Dạng**: `evaluate`
- **Biểu thức**: `binomial(9,4)`

**Phương án B:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: Tổ hợp dùng giai thừa

---

## Cặp 9: Kỹ năng nguồn `fraction-arithmetic`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `num-fraction-add` · **Kỹ năng**: Tính toán với phân số (`fraction-arithmetic`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/2 + 1/3`
- **Đề bài lời văn**: Tính giá trị biểu thức phân số và đưa về phân số tối giản.

**Phương án A:**
- **Mã bài**: `adaptive-radical-rationalization-1` · **Kỹ năng**: Trục căn thức ở mẫu (`radical-rationalization`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/sqrt(3)`

**Phương án B:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: A vẫn là phân số, B là hình học

---

## Cặp 10: Kỹ năng nguồn `greatest-common-divisor`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `num-gcd-basic` · **Kỹ năng**: Tìm ước chung lớn nhất (`greatest-common-divisor`) · **Dạng**: `evaluate`
- **Biểu thức**: `gcd(24, 36)`
- **Đề bài lời văn**: Tìm ước chung lớn nhất của 24 và 36.

**Phương án A:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

**Phương án B:**
- **Mã bài**: `num-lcm-basic` · **Kỹ năng**: Tìm bội chung nhỏ nhất (`least-common-multiple`) · **Dạng**: `evaluate`
- **Biểu thức**: `lcm(12, 18)`
- **Đề bài lời văn**: Tìm bội chung nhỏ nhất của 12 và 18.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: BCNN đi liền với ƯCLN

---

## Cặp 11: Kỹ năng nguồn `inequality-solution-set`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `stack-ineq-quad` · **Kỹ năng**: Tìm tập nghiệm bất phương trình (`inequality-solution-set`) · **Dạng**: `equation`
- **Biểu thức**: `x^2 - 4 <= 0`

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `adaptive-quadratic-equation-1` · **Kỹ năng**: Giải phương trình bậc hai (`quadratic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `x^2-3=0`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: B có x^2, cùng chủ đề bậc hai

---

## Cặp 12: Kỹ năng nguồn `least-common-multiple`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `num-lcm-basic` · **Kỹ năng**: Tìm bội chung nhỏ nhất (`least-common-multiple`) · **Dạng**: `evaluate`
- **Biểu thức**: `lcm(12, 18)`
- **Đề bài lời văn**: Tìm bội chung nhỏ nhất của 12 và 18.

**Phương án A:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

**Phương án B:**
- **Mã bài**: `adaptive-greatest-common-divisor-1` · **Kỹ năng**: Tìm ước chung lớn nhất (`greatest-common-divisor`) · **Dạng**: `evaluate`
- **Biểu thức**: `gcd(18,30)`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: ƯCLN đi liền với BCNN

---

## Cặp 13: Kỹ năng nguồn `linear-equation-balance`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `linear-two-step` · **Kỹ năng**: Thực hiện cùng một phép biến đổi ở hai vế (`linear-equation-balance`) · **Dạng**: `equation`
- **Biểu thức**: `3*x-5=7`

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `linear-multistep-fractions` · **Kỹ năng**: Giải phương trình có phân số (`linear-equation-fractions`) · **Dạng**: `equation`
- **Biểu thức**: `(x-1)/2+2*x=7`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: B nhảy sang nhiều bước kèm phân số

---

## Cặp 14: Kỹ năng nguồn `linear-equation-both-sides`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `linear-both-sides` · **Kỹ năng**: Thu gọn hạng tử chứa ẩn ở hai vế (`linear-equation-both-sides`) · **Dạng**: `equation`
- **Biểu thức**: `5*x+2=2*x+11`

**Phương án A:**
- **Mã bài**: `linear-two-step` · **Kỹ năng**: Thực hiện cùng một phép biến đổi ở hai vế (`linear-equation-balance`) · **Dạng**: `equation`
- **Biểu thức**: `3*x-5=7`

**Phương án B:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: Cả hai đều là phương trình bậc nhất, mức độ tương đương

---

## Cặp 15: Kỹ năng nguồn `linear-equation-decimals`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `linear-decimal-simple` · **Kỹ năng**: Giải phương trình có số thập phân (`linear-equation-decimals`) · **Dạng**: `equation`
- **Biểu thức**: `0.4*x+1.2=3.6`

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `linear-fraction` · **Kỹ năng**: Giải phương trình có phân số (`linear-equation-fractions`) · **Dạng**: `equation`
- **Biểu thức**: `x/2+1=4`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: B có hệ số không nguyên, gần với số thập phân

---

## Cặp 16: Kỹ năng nguồn `linear-equation-distribution`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án A:**
- **Mã bài**: `linear-two-step` · **Kỹ năng**: Thực hiện cùng một phép biến đổi ở hai vế (`linear-equation-balance`) · **Dạng**: `equation`
- **Biểu thức**: `3*x-5=7`

**Phương án B:**
- **Mã bài**: `linear-two-step-fraction-result` · **Kỹ năng**: Thực hiện cùng một phép biến đổi ở hai vế (`linear-equation-balance`) · **Dạng**: `equation`
- **Biểu thức**: `4*x+3=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: Hai phương án gần như cùng kiểu hai bước

---

## Cặp 17: Kỹ năng nguồn `linear-equation-fractions`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `linear-fraction` · **Kỹ năng**: Giải phương trình có phân số (`linear-equation-fractions`) · **Dạng**: `equation`
- **Biểu thức**: `x/2+1=4`

**Phương án A:**
- **Mã bài**: `linear-special-empty-fraction` · **Kỹ năng**: Phân biệt vô nghiệm và vô số nghiệm (`linear-equation-solution-cases`) · **Dạng**: `equation`
- **Biểu thức**: `(x+4)/2=x/2+1`

**Phương án B:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: A giữ phân số nhưng thêm ca đặc biệt; B mượt hơn nhưng bớt liên quan

---

## Cặp 18: Kỹ năng nguồn `linear-equation-solution-cases`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `linear-special-empty-simple` · **Kỹ năng**: Phân biệt vô nghiệm và vô số nghiệm (`linear-equation-solution-cases`) · **Dạng**: `equation`
- **Biểu thức**: `2*x+3=2*x+7`

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `linear-two-step` · **Kỹ năng**: Thực hiện cùng một phép biến đổi ở hai vế (`linear-equation-balance`) · **Dạng**: `equation`
- **Biểu thức**: `3*x-5=7`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: Cả hai đều là phương trình tuyến tính chuẩn, không có ca đặc biệt

---

## Cặp 19: Kỹ năng nguồn `linear-system`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `stack-system-2` · **Kỹ năng**: Giải hệ phương trình bậc nhất (`linear-system`) · **Dạng**: `equation`
- **Biểu thức**: `x + y = 5 and x - y = 1`

**Phương án A:**
- **Mã bài**: `linear-multistep-fraction-result` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `5*(x-1)=2*(x+1)`

**Phương án B:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: Cả hai đều là phương trình một ẩn, đều không phải hệ

---

## Cặp 20: Kỹ năng nguồn `logarithmic-equation`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `log-ln-1` · **Kỹ năng**: Giải phương trình logarit (`logarithmic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `ln(x) = 2`
- **Đề bài lời văn**: Giải phương trình logarit tự nhiên.

**Phương án A:**
- **Mã bài**: `exp-basic-1` · **Kỹ năng**: Giải phương trình mũ (`exponential-equation`) · **Dạng**: `equation`
- **Biểu thức**: `2^x = 8`
- **Đề bài lời văn**: Giải phương trình mũ cơ bản.

**Phương án B:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: Phương trình mũ là phép ngược của ln

---

## Cặp 21: Kỹ năng nguồn `pythagorean-length`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `geom-pythagoras-pos` · **Kỹ năng**: Tính độ dài theo định lý Pythagore (`pythagorean-length`) · **Dạng**: `equation`
- **Biểu thức**: `c^2 = 3^2 + 4^2`
- **Đề bài lời văn**: Tam giác vuông có hai cạnh góc vuông dài 3 và 4. Tìm độ dài cạnh huyền c (c > 0).

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `adaptive-quadratic-equation-2` · **Kỹ năng**: Giải phương trình bậc hai (`quadratic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `x^2-5=0`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: c^2 = ... gần với x^2 - 5 = 0

---

## Cặp 22: Kỹ năng nguồn `quadratic-equation`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `stack-quad-irrational` · **Kỹ năng**: Giải phương trình bậc hai (`quadratic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `x^2 - 2 = 0`

**Phương án A:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

**Phương án B:**
- **Mã bài**: `stack-rational-1` · **Kỹ năng**: Giải phương trình hữu tỉ (`rational-equation`) · **Dạng**: `equation`
- **Biểu thức**: `1/(x - 1) = 2`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `Ngang nhau`
- **Ghi chú ngắn (nếu có)**: Không bên nào nối tiếp trực tiếp bậc hai

---

## Cặp 23: Kỹ năng nguồn `radical-combination`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `rad-combine-basic` · **Kỹ năng**: Cộng trừ căn thức đồng dạng (`radical-combination`) · **Dạng**: `evaluate`
- **Biểu thức**: `sqrt(8) + sqrt(2)`
- **Đề bài lời văn**: Rút gọn tổng các căn thức đồng dạng.

**Phương án A:**
- **Mã bài**: `rad-simplify-8` · **Kỹ năng**: Rút gọn căn thức (`radical-simplification`) · **Dạng**: `evaluate`
- **Biểu thức**: `sqrt(8)`
- **Đề bài lời văn**: Rút gọn biểu thức căn bậc hai.

**Phương án B:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: Rút gọn căn là bước nền của cộng trừ căn

---

## Cặp 24: Kỹ năng nguồn `radical-rationalization`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `rad-rationalize-2` · **Kỹ năng**: Trục căn thức ở mẫu (`radical-rationalization`) · **Dạng**: `evaluate`
- **Biểu thức**: `1/sqrt(2)`
- **Đề bài lời văn**: Trục căn thức ở mẫu.

**Phương án A:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

**Phương án B:**
- **Mã bài**: `adaptive-radical-simplification-1` · **Kỹ năng**: Rút gọn căn thức (`radical-simplification`) · **Dạng**: `evaluate`
- **Biểu thức**: `sqrt(12)`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: Cùng chủ đề căn thức

---

## Cặp 25: Kỹ năng nguồn `radical-simplification`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `rad-simplify-8` · **Kỹ năng**: Rút gọn căn thức (`radical-simplification`) · **Dạng**: `evaluate`
- **Biểu thức**: `sqrt(8)`
- **Đề bài lời văn**: Rút gọn biểu thức căn bậc hai.

**Phương án A:**
- **Mã bài**: `rad-combine-basic` · **Kỹ năng**: Cộng trừ căn thức đồng dạng (`radical-combination`) · **Dạng**: `evaluate`
- **Biểu thức**: `sqrt(8) + sqrt(2)`
- **Đề bài lời văn**: Rút gọn tổng các căn thức đồng dạng.

**Phương án B:**
- **Mã bài**: `geom-circle-area` · **Kỹ năng**: Tính diện tích hình tròn (`circle-area`) · **Dạng**: `evaluate`
- **Biểu thức**: `S = pi*5^2`
- **Đề bài lời văn**: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn.

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `A tốt hơn`
- **Ghi chú ngắn (nếu có)**: Cùng chủ đề căn thức

---

## Cặp 26: Kỹ năng nguồn `rational-equation`

**Bài nguồn vừa luyện hết kho:**
- **Mã bài**: `stack-rational-1` · **Kỹ năng**: Giải phương trình hữu tỉ (`rational-equation`) · **Dạng**: `equation`
- **Biểu thức**: `1/(x - 1) = 2`

**Phương án A:**
- **Mã bài**: `stack-quad-irrational` · **Kỹ năng**: Giải phương trình bậc hai (`quadratic-equation`) · **Dạng**: `equation`
- **Biểu thức**: `x^2 - 2 = 0`

**Phương án B:**
- **Mã bài**: `linear-distribute` · **Kỹ năng**: Phân phối trong phương trình (`linear-equation-distribution`) · **Dạng**: `equation`
- **Biểu thức**: `2*(x+3)=10`

- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `B tốt hơn`
- **Ghi chú ngắn (nếu có)**: Phương trình hữu tỉ này đưa về dạng tuyến tính có phân phối

---
