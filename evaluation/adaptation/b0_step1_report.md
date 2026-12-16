# Báo cáo Phase B0 — Bước 1 (Chấm mù theo cặp, nhánh chính `same_kind`)

- **Cặp so sánh**: `Emb_A3_same_kind` vs `Control_same_kind`, 26 kỹ năng nguồn (`equation` + `evaluate`), thứ tự A/B xáo trộn theo `b0_step1_answer_key.json` (seed `20261216`).
- **Reviewer 1**: Claude (điền trong `b0_step1_blind_pairs.md`). **Reviewer 2**: agy/Gemini, chấm trên bản trống riêng (`b0_step1_reviewer2_agy.txt`). Cả hai đều là LLM, không phải giáo viên.
- **Gộp**: cùng chọn một phương án → thắng; ngược nhau hoặc 1 thắng + 1 hòa → hòa (không có reviewer thứ 3).

| Nguồn | Embedding thắng | Control thắng | Hòa | n không hòa | p hai phía | Cổng |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Claude | 16 | 3 | 7 | 19 | 0.0044 | ĐẠT |
| agy | 20 | 3 | 3 | 23 | 0.0005 | ĐẠT |
| **Gộp** | **15** | **1** | **10** | **16** | **0.0005** | **ĐẠT** |

- Đồng thuận 17/26 (65.4%), Cohen's kappa = 0.463.
- Cặp Control thắng sau gộp: 13 (`linear-equation-balance`). Hai cặp Control thắng ở từng reviewer riêng nhưng bị hòa khi gộp: 4, 26 (Claude), 14, 18 (agy).
- Ngưỡng bảng Plan v6 không có `n=16`; dùng nhị thức chính xác (15/16 → p = 0.0005 < 0.05).

## Hạn chế khi trình DEC03

- Hai reviewer đều là LLM; kappa chỉ ở mức vừa. Nên có ít nhất một reviewer giáo viên xác nhận trước khi coi DEC03 là đã duyệt.
- 10/26 cặp hòa; kết luận dựa trên 16 cặp không hòa.
- Ghi chú lý do của agy ở một số cặp (14, 16, 18, 19) dựa vào độ khó hơn là chủ đề, nên chấm hơi lệch rubric.
