# Báo cáo Phase B0 — Bước 0 (Offline Embedding Spike)

- **Model**: `gemini-embedding-001` (`SEMANTIC_SIMILARITY`, `256` chiều, L2-normalized)
- **Kho bài**: 170 bài seed công khai (`server/seeds/adaptation_catalog.json`)
- **Độ trễ scoring (`170 × 256` bằng `math.sumprod`, 500 lượt)**: mean `0.142 ms`, p95 `0.1955 ms` (ngân sách Plan v6: `<= +1.0 ms`)

## 1. Tóm tắt cổng dừng Bước 0

| Kiểm chứng | Kết quả | Ngưỡng Plan v6 | Kết luận |
| --- | ---: | ---: | --- |
| Khác biệt `Emb_A3_same_kind` vs `Control_same_kind` (22 kỹ năng 3-bài) | 21/22 (95.5%) | >= 20% | ĐẠT |
| Khác biệt `Emb_A3_same_kind` vs `Control_same_kind` (26 kỹ năng đa kỹ năng) | 26/26 (100.0%) | >= 20% | ĐẠT |
| Khác biệt `A2` vs `A3` (22 kỹ năng 3-bài, trace đa kỹ năng) | 21/22 (95.5%) | Tạo khác biệt rõ | Giữ A3 |
| Tác động `is_mastered_skill` (26 ca, phủ 15 kỹ năng >= 4 bài) | 7/26 (26.9%) | >= 10% | Giữ is_mastered_skill |
| Ablation `Emb_A3_cross_kind` đổi `problem_kind` (22 kỹ năng) | 5/22 (rủi ro vượt cấp: 0) | Theo dõi định tính | Tách bảng ablation riêng |

## 2. Chi tiết 22 kỹ năng 3-bài (`same_kind` vs `Control_same_kind` & `cross_kind` ablation)

| Kỹ năng nguồn | Kind | `Control_same_kind` | `Emb_A3_same_kind` (cos) | Khác Control? | `Emb_A3_cross_kind` (cos) | Ghi chú cross-kind |
| --- | --- | --- | --- | :---: | --- | --- |
| `absolute-value-equation` | `equation` | `linear-distribute` | `adaptive-quadratic-equation-2` (0.9057) | Có | `adaptive-quadratic-equation-2` (0.9057) | cùng kind |
| `arithmetic-sequence-system` | `equation` | `linear-distribute` | `stack-system-2` (0.8908) | Có | `seq-arithmetic-term` (0.8989) | đổi kind |
| `arithmetic-sequence-term` | `evaluate` | `geom-circle-area` | `num-fraction-add` (0.8771) | Có | `adaptive-arithmetic-sequence-system-2` (0.9021) | đổi kind |
| `circle-area` | `evaluate` | `seq-arithmetic-term` | `comb-factorial-5` (0.8683) | Có | `adaptive-pythagorean-length-1` (0.8872) | đổi kind |
| `combination-count` | `evaluate` | `geom-circle-area` | `adaptive-combination-probability-2` (0.9285) | Có | `adaptive-combination-probability-2` (0.9285) | cùng kind |
| `combination-probability` | `evaluate` | `geom-circle-area` | `comb-choose-10-3` (0.9007) | Có | `comb-choose-10-3` (0.9007) | cùng kind |
| `exponential-equation` | `equation` | `linear-distribute` | `log-base2-1` (0.9584) | Có | `log-base2-1` (0.9584) | cùng kind |
| `factorial-evaluation` | `evaluate` | `geom-circle-area` | `adaptive-combination-count-2` (0.8983) | Có | `adaptive-combination-count-2` (0.8983) | cùng kind |
| `fraction-arithmetic` | `evaluate` | `geom-circle-area` | `adaptive-radical-rationalization-1` (0.8973) | Có | `linear-fraction-two-terms` (0.9366) | đổi kind |
| `greatest-common-divisor` | `evaluate` | `geom-circle-area` | `num-lcm-basic` (0.9192) | Có | `num-lcm-basic` (0.9192) | cùng kind |
| `inequality-solution-set` | `equation` | `linear-distribute` | `adaptive-quadratic-equation-1` (0.8922) | Có | `adaptive-quadratic-equation-1` (0.8922) | cùng kind |
| `least-common-multiple` | `evaluate` | `geom-circle-area` | `adaptive-greatest-common-divisor-1` (0.926) | Có | `adaptive-greatest-common-divisor-1` (0.926) | cùng kind |
| `linear-system` | `equation` | `linear-distribute` | `linear-multistep-fraction-result` (0.9098) | Có | `linear-multistep-fraction-result` (0.9098) | cùng kind |
| `logarithmic-equation` | `equation` | `linear-distribute` | `exp-basic-1` (0.9178) | Có | `exp-basic-1` (0.9178) | cùng kind |
| `product-rule-derivative` | `derivative` | `calc-diff-poly` | `calc-diff-negative-leading` (0.9095) | Có | `adaptive-trigonometric-antiderivative-2` (0.9169) | đổi kind |
| `pythagorean-length` | `equation` | `linear-distribute` | `adaptive-quadratic-equation-2` (0.8696) | Có | `adaptive-quadratic-equation-2` (0.8696) | cùng kind |
| `quadratic-equation` | `equation` | `linear-distribute` | `stack-rational-1` (0.9322) | Có | `stack-rational-1` (0.9322) | cùng kind |
| `radical-combination` | `evaluate` | `geom-circle-area` | `rad-simplify-8` (0.943) | Có | `rad-simplify-8` (0.943) | cùng kind |
| `radical-rationalization` | `evaluate` | `geom-circle-area` | `adaptive-radical-simplification-1` (0.9065) | Có | `adaptive-radical-simplification-1` (0.9065) | cùng kind |
| `radical-simplification` | `evaluate` | `geom-circle-area` | `rad-combine-basic` (0.943) | Có | `rad-combine-basic` (0.943) | cùng kind |
| `rational-equation` | `equation` | `linear-distribute` | `stack-quad-irrational` (0.9322) | Có | `stack-quad-irrational` (0.9322) | cùng kind |
| `trigonometric-antiderivative` | `integral` | `calc-int-poly` | `calc-int-poly` (0.9351) | Không | `calc-int-poly` (0.9351) | cùng kind |

## 3. Chi tiết 26 kỹ năng đa kỹ năng (`equation` + `evaluate`)

| Kỹ năng nguồn | Kind | `Control_same_kind` | `Emb_A3_same_kind` (cos) | Khác Control? |
| --- | --- | --- | --- | :---: |
| `absolute-value-equation` | `equation` | `linear-distribute` | `adaptive-quadratic-equation-2` (0.9057) | Có |
| `arithmetic-sequence-system` | `equation` | `linear-distribute` | `stack-system-2` (0.8908) | Có |
| `arithmetic-sequence-term` | `evaluate` | `geom-circle-area` | `num-fraction-add` (0.8771) | Có |
| `circle-area` | `evaluate` | `seq-arithmetic-term` | `comb-factorial-5` (0.8683) | Có |
| `combination-count` | `evaluate` | `geom-circle-area` | `adaptive-combination-probability-2` (0.9285) | Có |
| `combination-probability` | `evaluate` | `geom-circle-area` | `comb-choose-10-3` (0.9007) | Có |
| `exponential-equation` | `equation` | `linear-distribute` | `log-base2-1` (0.9584) | Có |
| `factorial-evaluation` | `evaluate` | `geom-circle-area` | `adaptive-combination-count-2` (0.8983) | Có |
| `fraction-arithmetic` | `evaluate` | `geom-circle-area` | `adaptive-radical-rationalization-1` (0.8973) | Có |
| `greatest-common-divisor` | `evaluate` | `geom-circle-area` | `num-lcm-basic` (0.9192) | Có |
| `inequality-solution-set` | `equation` | `linear-distribute` | `adaptive-quadratic-equation-1` (0.8922) | Có |
| `least-common-multiple` | `evaluate` | `geom-circle-area` | `adaptive-greatest-common-divisor-1` (0.926) | Có |
| `linear-equation-balance` | `equation` | `linear-distribute` | `linear-multistep-fractions` (0.9251) | Có |
| `linear-equation-both-sides` | `equation` | `linear-distribute` | `linear-two-step` (0.9251) | Có |
| `linear-equation-decimals` | `equation` | `linear-distribute` | `linear-fraction` (0.9261) | Có |
| `linear-equation-distribution` | `equation` | `linear-two-step` | `linear-two-step-fraction-result` (0.9279) | Có |
| `linear-equation-fractions` | `equation` | `linear-distribute` | `linear-special-empty-fraction` (0.967) | Có |
| `linear-equation-solution-cases` | `equation` | `linear-distribute` | `linear-two-step` (0.8999) | Có |
| `linear-system` | `equation` | `linear-distribute` | `linear-multistep-fraction-result` (0.9098) | Có |
| `logarithmic-equation` | `equation` | `linear-distribute` | `exp-basic-1` (0.9178) | Có |
| `pythagorean-length` | `equation` | `linear-distribute` | `adaptive-quadratic-equation-2` (0.8696) | Có |
| `quadratic-equation` | `equation` | `linear-distribute` | `stack-rational-1` (0.9322) | Có |
| `radical-combination` | `evaluate` | `geom-circle-area` | `rad-simplify-8` (0.943) | Có |
| `radical-rationalization` | `evaluate` | `geom-circle-area` | `adaptive-radical-simplification-1` (0.9065) | Có |
| `radical-simplification` | `evaluate` | `geom-circle-area` | `rad-combine-basic` (0.943) | Có |
| `rational-equation` | `equation` | `linear-distribute` | `stack-quad-irrational` (0.9322) | Có |
