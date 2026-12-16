---
title: Kế hoạch chuyển đổi Recommendation sang Digital Twin + AI Embeddings (Plan v6)
date: 2026-12-16
status: Phase A, Phase B0 (Steps 0–1 with LLM reviewers; see evaluation/adaptation/b0_step1_report.md), and Phase B1 implemented & verified on feat/recommendation-digital-twin (`ADAPTATION_RECOMMENDATIONS=baseline` remains default); formal human DEC03 sign-off pending
---

# Kế hoạch chuyển đổi Recommendation sang Digital Twin + AI Embeddings

Tài liệu liên quan: [Recommendation baseline v1](./v1.md) · [Adaptation design](../project/Adaptation.md) · [Tutoring assistance policy](../tutoring/assistance-policy.md) · [Tutoring contract](../tutoring/implementation-contract.md) · [Held-out evaluation report](../../evaluation/adaptation/heldout_report.md)

---

## 1. Bối cảnh & Chẩn đoán hiện trạng

1. **Mặc định hệ thống đang ở chế độ `baseline`**:
   - Trong [`.env.example`](../../.env.example) và [`server/src/app/dev.py`](../../server/src/app/dev.py), `ADAPTATION_RECOMMENDATIONS` mặc định là `"baseline"`.
   - [`RecommendationService`](../../server/src/modules/recommendations/service.py) ở chế độ `baseline` chỉ duyệt 4 bài cố định trong `PRACTICE_ORDER` (`linear-two-step`, `linear-distribute`, `linear-both-sides`, `linear-fraction`), sau đó chọn bài chưa làm theo thứ tự ID với mã `fallback_not_attempted`.

2. **Khoảng trống đã được kiểm chứng của chế độ `profile` hiện tại** (đối chiếu từ [`evaluation/adaptation/heldout_report.md`](../../evaluation/adaptation/heldout_report.md), [`server/seeds/adaptation_catalog.json`](../../server/seeds/adaptation_catalog.json) và [`server/src/modules/adaptation/service.py`](../../server/src/modules/adaptation/service.py)):
   - **Ngưỡng `count >= 3` đụng đúng kích thước kho bài**: **22/37 kỹ năng (59.5%)** chỉ có đúng 3 bài tập (`min = 3`, `median = 3`, `max = 10`). Khi học sinh vừa làm đủ 3 bài để đạt ngưỡng `summary.count >= 3` trong [`select_next_exercise`](../../server/src/modules/adaptation/policy.py), các bài cùng kỹ năng cũng vừa hết → `comparable()` rỗng → rơi về `fallback_not_attempted`.
   - **Kịch bản làm đúng với lịch sử ngắn (`Corrected without tutoring and with limited history`)**: `Profile` chỉ đạt **1/37**, trong khi quy tắc đối chứng `Last skill` trong [`evaluate_heldout.py`](../../evaluation/adaptation/evaluate_heldout.py) đạt **37/37**.
   - **Kịch bản hết bài cùng kỹ năng (`Comparable exercises already attempted`)**: cả `Targeted` và `Profile` đạt **0/37**. Đây là ca cố ý không có ứng viên cùng kỹ năng trong báo cáo gốc (*deliberate absence*), đồng thời là tình huống thực tế xảy ra ngay khi học sinh làm hết 3 bài của một trong 22 kỹ năng.
   - **Lỗ hổng mù mastery đối với kỹ năng phụ thuộc trợ giúp** ([`adaptation/service.py`](../../server/src/modules/adaptation/service.py#L72)): điều kiện `if not attempt.help` loại toàn bộ lượt làm có trợ giúp đã xuất bản khỏi mastery $\mathbf{m}$. Một kỹ năng mà học sinh luôn cần trợ giúp từ AI Tutor sẽ có `0` quan sát mastery (`count < 3`) và bị `skill_practice` bỏ qua hoàn toàn.
   - **Phân bố kỹ năng theo `problem_kind` & ranh giới tương tác**: `equation` (15 kỹ năng), `evaluate` (11), `derivative`/`integral`/`vector`/`set` (mỗi kind 2 kỹ năng), `expand`/`factor`/`prime_factor` (mỗi kind 1 kỹ năng). Kiểm tra trực tiếp `adaptation_catalog.json` cho thấy 22 kỹ năng 3-bài gồm `evaluate` (11), `equation` (9), `derivative` (1), `integral` (1) — cả 4 `problem_kind` này đều có nhiều kỹ năng khác cùng `problem_kind`, còn các kind đơn kỹ năng (`expand`, `factor`, `prime_factor`) đều có `>= 4` bài nên không cạn sớm. Ngoài ra, [`web/src/shared/learning/adapter.ts`](../../web/src/shared/learning/adapter.ts#L99-L101) (`isFinalAnswerKind`) tách chế độ nhập từng bước (`equation`, `evaluate`, `expand`, `factor`, `prime_factor`) với chế độ nhập đáp án cuối (`derivative`, `integral`, `vector`, `set`), và bảng `skills` chưa có metadata cấp lớp hay prerequisite. Vì vậy, **mặc định Tầng 3 chỉ xét ứng viên cùng `problem_kind`** (nhất quán với `Adaptation.md:56`); chuyển giao xuyên `problem_kind` được tách thành một nhánh ablation riêng ở Phase B0.
   - **Phân bố `difficulty_rank` hiện tại rất lệch**: **160/170 bài** ở mức `2`, 5 bài ở mức `1`, 5 bài ở mức `3`. Các quy tắc dựa trên chênh lệch độ khó hầu như không tạo khác biệt trên dữ liệu hiện có.
   - **Kỹ năng phụ (`secondary_skill_keys`) rất thưa**: chỉ **9/170 bài** có kỹ năng phụ, không đủ làm cầu nối cross-skill cho 161 bài còn lại.
   - **Phạm vi thực tế của Tầng 3 trên dữ liệu hiện tại**: trong `adaptation_catalog.json`, **0/170 bài seed thiếu tag** (chỉ có 2 bài legacy local bị loại khi import dev). Vì vậy trên dữ liệu hiện tại, giá trị tức thời của Tầng 3 là **chuyển giao liên kỹ năng (cross-skill transfer)** khi hết bài của một kỹ năng; còn hỗ trợ bài thiếu tag (`primary_skill_key = null`) là lớp phòng ngừa cho bài tập do giảng viên tự tạo về sau.
   - **Ngữ cảnh văn bản & schema**: **70/170 bài (41.2%)** có đề bài lời văn (`statement`). Bảng `exercises` không có cột `updated_at`, còn nhãn kỹ năng nằm ở các bảng `exercise_skills` và `skills`. Lưu ý cột `skills.description_vi` tồn tại trong [`006_add_adaptation_metadata.sql`](../../server/migrations/006_add_adaptation_metadata.sql#L11), nhưng `adaptation_catalog.json` không nạp giá trị cho cột này và `load_metadata` trong [`adaptation/repository.py`](../../server/src/modules/adaptation/repository.py#L50-L63) hiện mới select `skill_key, name_vi`.

3. **Tính tương thích của API & hiệu năng tính toán**:
   - **Schema không bị breaking change**: `reason_code` trong [`openapi.yaml`](../../openapi.yaml) (`RecommendationResponse`) và [`web/src/shared/learning/types.ts`](../../web/src/shared/learning/types.ts) chỉ là `type: string` (không dùng enum); frontend xử lý đủ 9 `problem_kind` qua `PROBLEM_KIND_*` trong `adapter.ts` và hiển thị `explanation`.
   - **Micro-benchmark trên Python 3.12 (`.venv`) với `math.sumprod`**:
     - `170 × 256` chiều: **0.13 ms** (`170 × 768`: **0.39 ms**)
     - `5.000 × 256` chiều: **3.91 ms** (`5.000 × 768`: **11.38 ms**)
     - Nút thắt thực sự nếu không cache đúng cách là chi phí I/O đọc & parse mảng `real[]` từ PostgreSQL ở mỗi lần `GET /api/v1/recommendations`.

---

## 2. Kiến trúc Digital Twin 5 tầng xác định + Semantic Fit

Cả 3 nguồn dữ liệu Digital Twin của học sinh đều đi vào hệ thống một cách tường minh, không dùng trọng số tự đặt (`α`, `λ`) và không dùng khái niệm chưa định nghĩa (bỏ khái niệm "bỏ dở" theo `RISK-003` và `derive_attempt_facts.eligible`):

- **Nguồn 1 — Các bài làm gần đây**: Tầng 1 (`recognized_error`, `invalid_attempt_practice`, `follow_up_after_help`) + Tầng 2b (`continue_recent_skill`).
- **Nguồn 2 — Lịch sử làm bài tích lũy**: Tầng 1 (`skill_practice` từ $\mathbf{m}, \mathbf{p}$) + chọn bài nguồn theo kỹ năng đích ở Tầng 3 (`A3`) + tránh vùng đã vững theo thứ tự từ điển không dùng `λ` (`positive >= 3` và `negative == 0`).
- **Nguồn 3 — Lịch sử hỏi AI Tutor**: Tầng 2a (`support_dependent_skill`) dùng **chặt chẽ `published_assistance`** (`status = 'published'`, loại `'clarification'`, **không dùng `help_level`** theo `CON-002`). Ngưỡng kích hoạt **`>= 3` trao đổi giảng dạy đã xuất bản** là **giá trị mặc định thiết kế (`ASSUMPTION-001`, `DEP-003`) cần DEC03 duyệt** (không phải tái sử dụng `MIN_SUPPORT_EPISODES = 3` ở `policy.py:181` vốn đếm `follow_ups.eligible.count`; đồng thời không đổi sang đếm theo attempt phân biệt vì sẽ làm Tầng 2a vô hiệu ở toàn bộ 22 kỹ năng 3-bài; Phase A sẽ đo tần suất kích hoạt thực tế trên `traces.json` và các kịch bản tổng hợp trước khi chốt).

Giữ nguyên 100% hành vi của `baseline`, `targeted` và `profile` hiện có. Tách rõ hai chế độ opt-in tương ứng với Phase A và Phase B:

- **`ADAPTATION_RECOMMENDATIONS=profile_continue` (Phase A)**: Tầng 1 (`profile`) → Tầng 2a (`support_dependent_skill`) → Tầng 2b (`continue_recent_skill`) → Tầng 4 (`_baseline`). Không cần migration, không gọi API ngoài.
- **`ADAPTATION_RECOMMENDATIONS=embedding` (Phase B1, chỉ triển khai sau khi Phase B0 qua cổng DEC03)**: Tầng 1 → Tầng 2a → Tầng 2b → Tầng 3 (`embedding_similar_practice`) → Tầng 4 (`_baseline`).

### Thứ tự ưu tiên xác định (`Adaptation.md:54` — nếu một tầng kích hoạt nhưng không có ứng viên hợp lệ thì chuyển xuống tầng sau)

| Thứ tự | Tầng | Điều kiện & Logic chọn | `reason_code` |
| :---: | --- | --- | --- |
| **1** | **Rule-based `profile`** (`select_next_exercise(..., use_profile=True)`) | Lỗi nhận diện / bước `invalid` / vừa hoàn thành có trợ giúp / kỹ năng mastery thấp (`count >= 3`) | `recognized_error`, `invalid_attempt_practice`, `follow_up_after_help`, `skill_practice` |
| **2a** | **`support_dependent_skill`** (Tín hiệu lịch sử AI Tutor) | Kỹ năng có tổng `>= 3` trao đổi giảng dạy đã xuất bản (`published_assistance in ('concept', 'hint', 'worked_step', 'full_solution')`, `status = 'published'` — đã lọc sẵn tại loader `repository.py:126` với `TEACHING_ASSISTANCE`, Phase A viết test khẳng định) và `0` quan sát mastery độc lập (`mastery.count == 0`), đồng thời còn ứng viên `comparable` cùng `(skill_key, problem_kind, assume_pos)` chưa làm. Xếp hạng kỹ năng theo **tổng `offered` giảm dần, hòa theo `skill_key`**. Chọn bài có độ khó gần nhất với attempt có trợ giúp gần nhất của kỹ năng đó, tie-break `(PRACTICE_ORDER, exercise.id)`. | `support_dependent_skill` |
| **2b** | **`continue_recent_skill`** (`Last skill`) | Bài hợp lệ gần nhất có `primary_skill` và còn ứng viên cùng `(skill_key, problem_kind, assume_pos)` chưa làm (độ khó gần nhất, tie-break `(PRACTICE_ORDER, exercise.id)`). | `continue_recent_skill` |
| **3** | **AI Embedding Heuristic** (Cross-skill & Untagged) | Tầng 1–2b trả về `None` **và** có bài hợp lệ gần nhất. So cosine (`math.sumprod`) từ **1 bài nguồn duy nhất** với các ứng viên chưa làm **cùng `problem_kind`** có embedding hợp lệ (nhánh xuyên `problem_kind` được tách thành ablation riêng ở Phase B0). | `embedding_similar_practice` |
| **4** | **Baseline fallback** (`_baseline`) | Cold-start (chưa có attempt hợp lệ), bài nguồn không có embedding hợp lệ, hoặc không có ứng viên nào có embedding hợp lệ. | `not_attempted`, `fallback_not_attempted`, `all_attempted`, `empty_bank` |

### Quy tắc chi tiết cho Tầng 2a, 2b, Tầng 3 và Bookkeeping

1. **Giải thích tiếng Việt cho Tầng 2a (`support_dependent_skill`)** — bám sát `CON-002` và `RISK-002` (chỉ khẳng định trợ giúp đã được gửi, trích đúng số đếm thực từ `DecisionTrace`, đồng nhất với `follow_up_after_help` ở `policy.py:103`):
   - `"MathCDT đã gửi {offered_count} lượt trợ giúp ở kỹ năng «{skill.name_vi}» và chưa có bài hoàn thành không cần trợ giúp. Bạn có thể luyện thêm một bài cùng kỹ năng này."`
2. **Giải thích tiếng Việt cho Tầng 2b (`continue_recent_skill`)** — trung tính, không khẳng định mastery/weakness:
   - `"Bạn vừa luyện tập kỹ năng «{primary.name_vi}». Đây là một bài tập khác cùng kỹ năng để bạn tiếp tục luyện thêm."`
3. **`DecisionTrace` dùng chung từ Phase A**:
   - Lưu cấu trúc nội bộ `DecisionTrace` phía server gồm `intent`, các số đếm quan sát thực (`offered_count`, `mastery_count`), và `source_exercise_id` / nhãn bài nguồn duy nhất (cho Tầng 3).
   - Sinh câu giải thích tiếng Việt từ template; viết unit test ngay từ **Phase A** để kiểm chứng mọi con số trong `explanation` khớp đúng giá trị trong `DecisionTrace`.
4. **Chi tiết Tầng 3 (`embedding_similar_practice`)**:
   - **Mặc định lọc cùng `problem_kind`**: Nhất quán với `Adaptation.md:56` và giữ nguyên chế độ nhập liệu UI (`adapter.ts`). Nếu mở rộng sang xuyên `problem_kind` về sau (dựa trên kết quả ablation ở Phase B0), phải ghi rõ đây là **ngoại lệ có chủ đích** (không gọi các bài này là "so sánh được" / *comparable*) và ưu tiên dùng allowlist cặp kỹ năng/kind do giáo viên duyệt thay vì trọng số tự đặt.
   - **Chọn 1 bài nguồn truy vấn (`A3` fallback `A2`)**: Dựng một lượt xếp hạng kỹ năng đích **không loại bỏ kỹ năng đã cạn ứng viên** (tách khỏi khối `eligible` hiện tại ở `policy.py:109-119`), lấy attempt hợp lệ gần nhất thuộc kỹ năng đích có độ ưu tiên cao nhất (kỹ năng lỗi/invalid/trợ giúp ở bài gần nhất → kỹ năng `skill_practice` có mastery thấp nhất → kỹ năng `support_dependent_skill`); nếu không có kỹ năng đích nào thì lấy attempt hợp lệ gần nhất toàn cục (`A2`). Không cộng trung bình đa bài, không dùng trọng số `α`.
   - **Xếp hạng từ điển (không dùng `λ`)**: Sắp xếp các ứng viên chưa làm có embedding hợp lệ theo:
     `(is_mastered_skill(candidate), -cosine_similarity, practice_order_rank, exercise.id)`
     trong đó `is_mastered_skill` là `True` khi `primary_skill` của ứng viên có `positive >= 3` và `negative == 0` trong $\mathbf{m}$. Nếu Bước 0 cho thấy `is_mastered_skill` hiếm khi làm thay đổi top-1 (dưới ngưỡng ở Mục 6.3) thì rút gọn về `(-cosine_similarity, practice_order_rank, exercise.id)`.
   - **Hành vi bài `visibility='assigned'` và bài `retired`**: Bài `visibility = 'assigned'` không được nhúng và **không bao giờ tham gia Tầng 3** (cả vai trò bài nguồn lẫn ứng viên, nhất quán `SPEC30` trong [`Scope.md`](../project/Scope.md#L46)). Tải metadata/vector cho `[source_exercise_id, *unattempted_candidate_ids]` (không chỉ `list_exercises`). Nếu bài nguồn đã bị `retired` hoặc chuyển sang `visibility='assigned'`, nó không có embedding hợp lệ → Tầng 3 trả về `None` và rơi sạch về Tầng 4 (`_baseline`).
   - **Giải thích trung tính cho Tầng 3**: Tuyệt đối **không** dựa vào cosine để khẳng định học sinh yếu, **không** trích nội dung câu hỏi Tutor vào `explanation`, và **không** khẳng định "gần về nội dung" trước khi qua chấm mù (dùng diễn đạt trung tính: *"Bài này có liên hệ với bài «{source_label}» bạn đã luyện tập. Đây là gợi ý tham khảo khi chưa có bài cùng kỹ năng chưa làm."*).
5. **Bookkeeping chính sách bắt buộc**:
   - Nâng `POLICY_VERSION = 2` → `3` trong [`server/src/modules/adaptation/policy.py`](../../server/src/modules/adaptation/policy.py#L14).
   - Cập nhật [`docs/project/Adaptation.md`](../project/Adaptation.md#L54-L61) để bổ sung 2 luật mới (`support_dependent_skill`, `continue_recent_skill`, và `embedding_similar_practice` khi Phase B1 kích hoạt) kèm cập nhật trạng thái `TASK-008`.

---

## 3. Thiết kế kỹ thuật chi tiết (Hạ tầng Phase B1 — chỉ triển khai sau khi qua cổng DEC03)

> [!IMPORTANT]
> Toàn bộ phần migration, repository, cache và backfill CLI dưới đây thuộc **Phase B1** và **chỉ được triển khai sau khi Phase B0 (Offline Spike) vượt qua cổng phê duyệt DEC03**.

### 3.1. Cơ sở dữ liệu (`server/migrations/012_add_exercise_embeddings.sql`)

Giữ nguyên image `postgres:17-alpine` trong [`compose.yaml`](../../compose.yaml) (không đổi sang `pgvector` để tránh ảnh hưởng hạ tầng dev/test). Thêm bảng `exercise_embeddings`:

- `exercise_id bigint primary key` — `references exercises(id) on delete cascade`
- `model_id text not null` — ghim tên model tạo vector (vd: `gemini-embedding-001`)
- `dimensions integer not null` — mặc định `256`
- `content_hash text not null` — SHA-256 của Pedagogical Document
- `embedding real[] not null` — vector L2-normalized (`cardinality(embedding) = dimensions`)
- `source_text text not null` — văn bản đã nhúng phục vụ audit/debug
- `updated_at timestamptz not null default now()`

### 3.2. Embedding Provider & Pedagogical Document (`server/src/modules/recommendations/embeddings.py`)

- **Protocol `EmbeddingProvider`**:
  - `embed_texts(texts: Sequence[str], *, task_type: str) -> list[tuple[float, ...]]`
  - Cho phép inject fake deterministic provider trong toàn bộ unit & integration tests.
- **`GeminiEmbeddingProvider`**:
  - Dùng `google-genai` (`client.models.embed_content`) với model mặc định `gemini-embedding-001` (override qua `GEMINI_EMBEDDING_MODEL`), **`task_type="SEMANTIC_SIMILARITY"`**, **`output_dimensionality=256`** (MRL), chuẩn hóa L2 trước khi lưu.
  - Áp dụng timeout, xử lý lỗi an toàn tương tự [`authoring_ai.py`](../../server/src/modules/practice/authoring_ai.py) (không leak `GEMINI_API_KEY` hay nội dung request).
- **Pedagogical Document Builder**:
  - Ưu tiên mô tả khái niệm toán học (`primary_skill` & `secondary_skills` với `name_vi`, `description_vi` nếu có, đề bài lời văn `statement`, `equation_text`, đặc trưng cấu trúc toán học nhẹ như biến, phân số, căn thức, lũy thừa, lượng giác, logarit…) và **không nhấn mạnh lặp lại nhãn `problem_kind`** để dùng chung được cho cả nhánh chính (`same_kind`) và nhánh ablation (`cross_kind`).
  - **Chịu được `description_vi` rỗng/`None`**: Không sinh chuỗi `"None"` hay dòng trống khi `description_vi` chưa được nạp; chỉ mở rộng `load_metadata` / `Skill` để đọc `s.description_vi` khi DB có dữ liệu dùng đến.
  - Tính `content_hash = sha256(document.encode("utf-8")).hexdigest()` bao gồm cả metadata kỹ năng đang hoạt động (`exercise_skills`/`skills`).

### 3.3. Truy vấn Cache & Kiểm tra Trạng thái/Hash lúc đọc ([`embedding_store.py`](../../server/src/modules/recommendations/embedding_store.py) & [`repository.py`](../../server/src/modules/adaptation/repository.py))

1. **Đường đọc production gộp trong `AdaptationRepository.recommendation_snapshot`**:
   - Khi `mode="embedding"`, truy vấn `load_metadata` được gộp sẵn `LEFT JOIN exercise_embeddings` kèm bộ lọc trạng thái công khai/active tại DB (`e.reviewed_at IS NOT NULL AND e.retired_at IS NULL AND e.visibility = 'public'`), truyền `stored_hashes` và `cursor` đang mở vào `EmbeddingStore.load(...)`.
   - Điều kiện `JOIN` + `CASE WHEN` này chặn triệt để lỗi logic khi một bài từng `public` đã được backfill nhưng sau đó bị `update_exercise` ([`practice/service.py`](../../server/src/modules/practice/service.py#L414-L477)) đổi sang `visibility = 'assigned'` hoặc bị `retire` (vốn không làm đổi `content_hash`).
   - Lọc các dòng thỏa `stored_hashes[exercise_id] == expected_hash[exercise_id]`; mọi dòng lệch `content_hash` bị bỏ qua ngay và ghi log có cấu trúc (`embedding_hash_mismatch skipped=%d`, không PII).
   - Ở trạng thái cache hit: **0 kết nối DB phụ, 0 SQL round-trip phụ, 0 mảng `real[]` phải đọc/parse, và 0 cuộc gọi Gemini API**. Chỉ khi `missing` khác rỗng mới chạy `_VECTOR_QUERY` trên cùng `cursor` đang mở.
2. **Đường đọc 2 bước độc lập trong `EmbeddingStore.load(expected_hashes)`**:
   - Khi gọi độc lập không có `stored_hashes`, `EmbeddingStore.load` vẫn hỗ trợ truy vấn 2 bước (`_METADATA_QUERY` nhẹ với `JOIN exercises` → `_VECTOR_QUERY` chỉ cho `missing_ids`).

### 3.4. Backfill CLI & Phạm vi bảo mật (`server/backfill_exercise_embeddings.py`)

- Chạy độc lập: `uv run --locked python -m server.backfill_exercise_embeddings [--dry-run] [--force] [--prune]`.
- **Phạm vi lọc nghiêm ngặt**: Chỉ đọc các bài thỏa `WHERE reviewed_at IS NOT NULL AND retired_at IS NULL AND visibility = 'public'` (khớp bộ lọc công khai của `list_exercises`). Không gửi bài nháp chưa duyệt hoặc bài giao riêng (`visibility = 'assigned'`) ra Gemini API.
- **Upsert theo từng batch (`BATCH_SIZE = 80`)**: gọi Gemini theo từng batch khi không có DB transaction mở, sau đó mở transaction ngắn để upsert ngay batch đó vào `exercise_embeddings`, giúp chạy lại tiếp tục được nếu gặp giới hạn quota 429.
- Cờ `--prune`: xóa các dòng trong `exercise_embeddings` thuộc về bài không còn thỏa `reviewed_at IS NOT NULL AND retired_at IS NULL AND visibility = 'public'`.
- Idempotent theo `content_hash`, `model_id` và `dimensions`.
- **Không gọi Gemini đồng bộ bên trong DB transaction** của `PracticeService.create_exercise` / `update_exercise`.

### 3.5. Cấu hình, Whitelist chế độ & Rollout

- `create_app(..., adaptation_recommendations="baseline")` và `.env.example` **giữ mặc định `"baseline"`** cho đến khi qua DEC03.
- Cập nhật whitelist chế độ và cờ trong [`server/src/modules/recommendations/service.py`](../../server/src/modules/recommendations/service.py):
  - Whitelist thêm `"profile_continue"` (Phase A) và `"embedding"` (Phase B1).
  - `use_profile=self.mode in ("profile", "profile_continue", "embedding")` và `use_continue=self.mode in ("profile_continue", "embedding")`.
- Cập nhật `MODES` trong [`evaluation/adaptation/replay.py`](../../evaluation/adaptation/replay.py), [`evaluation/adaptation/expanded_replay.py`](../../evaluation/adaptation/expanded_replay.py) và [`evaluation/adaptation/evaluate_heldout.py`](../../evaluation/adaptation/evaluate_heldout.py) (dùng `B0EmbeddingStore` đọc `b0_embeddings.json` cho replay/heldout không có DB) mà vẫn khóa nguyên kết quả 3 chế độ cũ.
- Thêm `GEMINI_EMBEDDING_MODEL` (tùy chọn, mặc định `gemini-embedding-001`) vào `.env.example` và `server/src/app/dev.py`.

---

## 4. Hạng mục loại trừ & Thiết kế tương lai (Future Design)

1. **Các hạng mục loại trừ trong phạm vi hiện tại**:
   - Không tự đặt hằng số sư phạm (`ZPD`, `α`, `λ`, tăng/giảm độ khó).
   - Không dùng khái niệm "bỏ dở" (`RISK-003`).
   - Không mở rộng scope API/UI (giữ nguyên 1 đề xuất `{exercise, reason_code, explanation}`, không Top-3, không `alternatives`, không badge UI).

2. **Embedding văn bản câu hỏi AI Tutor (`question` / `student_reasoning`) — No-go hiện tại (chỉ giữ mức tài liệu thiết kế)**:
   - Dù dữ liệu vốn được gửi Gemini lúc tutoring, việc nhúng câu hỏi thành hồ sơ dài hạn vấp phải các rào cản đã kiểm chứng:
     1. **Mục đích thứ cấp ngoài hợp đồng từng lượt**: [`docs/tutoring/implementation-contract.md`](../tutoring/implementation-contract.md#L157-L160) giới hạn ngữ cảnh gửi đi theo từng lượt và loại bỏ hồ sơ không liên quan; chưa có thông báo/consent trên UI cho mục đích tái sử dụng dữ liệu chat vào recommendation (lưu ý: `DEC11` trong [`Scope.md`](../project/Scope.md#L56) là cổng phân quyền lớp học cho giáo viên, còn yêu cầu consent cho người dưới tuổi nằm trong nhóm `DEC10–DEC13` tại [`Specifications.md`](../project/Specifications.md#L368)).
     2. **Tuân thủ ẩn/xóa dữ liệu (`BR33`, `SPEC29`, `Adaptation.md:49`)**: nếu triển khai về sau, bảng vector bắt buộc phải `ON DELETE CASCADE` khi xóa tài khoản/attempt, tự loại bỏ ngay khi attempt bị ẩn (`hidden_at IS NOT NULL`), và **tuyệt đối không lưu bản sao `source_text`** của câu hỏi học sinh.
     3. **Tranh chấp quota với live tutoring**: dùng chung `GEMINI_API_KEY` với tutoring vốn bị cấm fallback ([`implementation-contract.md`](../tutoring/implementation-contract.md#L228-L231)); nếu làm về sau phải chạy batch CLI/cron định kỳ với cột `embedded_at` (kiểm tra lại `hidden_at` trước khi lưu) thay vì chạy inline hay `BackgroundTasks`, và lọc bỏ các lượt `published_assistance = 'clarification'` để giảm câu chat chung chung.
     4. **Chưa có log câu hỏi thật để benchmark**: bộ 29 ca của `llm_test` là dữ liệu tổng hợp, chưa đại diện cho câu hỏi tự nhiên của học sinh.

3. **Lưu ý về gốc rễ kho bài**: Bổ sung thêm bài tập bằng tính năng AI authoring cho 22 kỹ năng hiện chỉ có 3 bài vẫn là đòn bẩy nội dung bổ trợ trực tiếp cho mọi chính sách recommendation.

---

## 5. Lộ trình triển khai (Phase A → Phase B0 Offline Spike → Cổng DEC03 → Phase B1)

### Phase A — Tín hiệu Digital Twin xác định `[Đã hoàn thành]`
1. Tách helper dùng chung và nâng `POLICY_VERSION = 3` trong [`server/src/modules/adaptation/policy.py`](../../server/src/modules/adaptation/policy.py). Thêm `select_support_dependent_skill` (xếp hạng theo tổng `offered` giảm dần, câu giải thích tuân `CON-002`) và `select_recent_skill_exercise` (`continue_recent_skill`), kèm `DecisionTrace`.
2. Cập nhật `RecommendationService` ([`server/src/modules/recommendations/service.py`](../../server/src/modules/recommendations/service.py)) cho `mode="profile_continue"`.
3. Cập nhật [`docs/project/Adaptation.md`](../project/Adaptation.md) và [`docs/recommendations/v1.md`](./v1.md).
4. Viết unit/integration tests và chạy xác minh trên `replay.py`, `expanded_replay.py`, `evaluate_heldout.py`.

### Phase B0 — Offline Embedding Spike & Đánh giá DEC03 `[Đã hoàn thành]`
1. Nhúng offline 170 bài seed công khai từ [`server/seeds/adaptation_catalog.json`](../../server/seeds/adaptation_catalog.json) bằng `gemini-embedding-001` (`SEMANTIC_SIMILARITY`, 256 chiều, chuẩn hóa L2) ra [`b0_embeddings.json`](../../evaluation/adaptation/b0_embeddings.json) qua [`embedding_spike.py`](../../evaluation/adaptation/embedding_spike.py).
2. Chạy **Bước 0** (tự động) → [`b0_step0_report.md`](../../evaluation/adaptation/b0_step0_report.md) (ĐẠT cổng `>= 20%`).
3. Chạy **Bước 1** (chấm mù 2 reviewer LLM + kiểm định dấu có hướng) → [`b0_step1_report.md`](../../evaluation/adaptation/b0_step1_report.md) (ĐẠT: 15 thắng / 1 thua / 10 hòa, $p = 0.0005$).

### Phase B1 — Hạ tầng Production AI Embeddings `[Đã hoàn thành — chờ DEC03 sign-off để đổi mặc định]`
1. Tạo [`server/migrations/012_add_exercise_embeddings.sql`](../../server/migrations/012_add_exercise_embeddings.sql) và áp lên `mathcdt_dev`.
2. Tạo [`server/src/modules/recommendations/embeddings.py`](../../server/src/modules/recommendations/embeddings.py) (`EmbeddingProvider`, `GeminiEmbeddingProvider`, `build_document`, `content_hash`) và [`server/src/modules/recommendations/embedding_store.py`](../../server/src/modules/recommendations/embedding_store.py) (`EmbeddingStore` kèm cache in-process).
3. Tạo [`server/backfill_exercise_embeddings.py`](../../server/backfill_exercise_embeddings.py) (lọc `public`/active, upsert từng batch, `--dry-run`, `--force`, `--prune`).
4. Cập nhật [`AdaptationRepository`](../../server/src/modules/adaptation/repository.py) (`recommendation_snapshot` gộp `LEFT JOIN exercise_embeddings`) và [`RecommendationService`](../../server/src/modules/recommendations/service.py) (`mode="embedding"` với `A3` fallback `A2`).
5. Cập nhật `server/src/app/main.py`, `server/src/app/dev.py`, `.env.example`, `README.md`, [`docs/recommendations/v1.md`](./v1.md), và [`docs/project/Specifications.md`](../project/Specifications.md).
6. Viết unit & integration tests, chạy backfill 170/170 trên `mathcdt_dev`, đo độ trễ cache-hit và chạy lại `replay.py` / `evaluate_heldout.py`. Hạng mục mở duy nhất còn lại là **phê duyệt chính thức của người cho cổng DEC03** trước khi đổi mặc định khỏi `baseline`.

---

## 6. Kiểm thử, Tiêu chí nghiệm thu & Đánh giá DEC03

### 6.1. Tiêu chí nghiệm thu Phase A
- **Không hồi quy 3 chế độ cũ**: Diff kết quả của `baseline`, `targeted`, `profile` trên `evaluation/adaptation/traces.json`, `expanded_replay.py` và `heldout_results.json` **trước/sau bằng 0**.
- **Độ phủ trên bộ held-out**: `profile_continue` đạt **37/37 trên cả 5 kịch bản comparable** của `evaluate_heldout.py` (nâng *Corrected without tutoring and with limited history* từ `1/37` → `37/37`, đồng thời giữ `37/37` ở *Weaker skill needs practice...*).
- **Unit tests offline**: Kiểm tra thứ tự ưu tiên, điều kiện Tầng 2a (chỉ đếm `status='published'` thuộc `TEACHING_ASSISTANCE`, không dùng `help_level`, loại `'clarification'`, `mastery.count == 0`, xếp hạng theo tổng `offered` giảm dần, câu giải thích tuân `CON-002`), và **khớp mọi con số giữa `explanation` và `DecisionTrace`**.
- **Đo tần suất kích hoạt Tầng 2a**: Báo cáo tỷ lệ kích hoạt Tầng 2a trên `traces.json` + các kịch bản tổng hợp để trình DEC03 duyệt ngưỡng mặc định `3`.

### 6.2. Unit & Integration tests Phase B1
- **Unit tests offline** (`server/src/modules/recommendations/tests/`):
  - Thứ tự ưu tiên 5 tầng: `profile` → `support_dependent_skill` → `continue_recent_skill` → `embedding_similar_practice` → `_baseline`.
  - Tầng 3 lọc cùng `problem_kind` mặc định, chọn bài nguồn `A3` (lượt xếp hạng không lọc cạn) vs `A2` (bài gần nhất toàn cục), sắp xếp `is_mastered_skill` (`positive >= 3, negative == 0`), bỏ qua dòng lệch `content_hash`/`model_id`/`dimensions` có ghi log hash mismatch, cache hit thực hiện 0 lần đọc mảng `embedding`, bài nguồn bị `retired` hoặc `visibility='assigned'` rơi sạch về `_baseline`.
- **Integration tests PostgreSQL (`mathcdt_test`)** (`tests/integration/`):
  - Áp dụng migration `012`, lưu/cập nhật/đọc `exercise_embeddings`, kiểm tra chuyển `visibility` từ `public → assigned` và `retire` khiến Tầng 3 trả `None` (rơi sạch về `_baseline`), và kiểm tra `--prune`.
  - Kiểm tra owner isolation trên `GET /api/v1/recommendations` (`Cache-Control: no-store`, tài khoản khác nhau nhận kết quả tách biệt).

### 6.3. Benchmark Ablation & Cổng phê duyệt DEC03 (Chạy ở Phase B0)
- **Các nhánh so sánh công bằng (cùng kho ứng viên)**:
  - `Control_same_kind`: chọn bài chưa làm có `id` nhỏ nhất cùng `problem_kind` (fallback `_baseline` nếu kind chỉ có 1 skill).
  - `Emb_A2_same_kind`: Tầng 3 cùng `problem_kind`, bài nguồn gần nhất toàn cục.
  - `Emb_A3_same_kind`: Tầng 3 cùng `problem_kind`, bài nguồn gần nhất của kỹ năng đích (xếp hạng không lọc cạn).
  - `Emb_A3_mastered_same_kind`: `Emb_A3_same_kind` kèm sắp xếp từ điển `is_mastered_skill` (`positive >= 3, negative == 0`).
  - `Emb_A3_cross_kind` (ablation tách riêng): Tầng 3 xuyên `problem_kind`, so trực tiếp với `Emb_A3_same_kind` và kiểm tra lỗi nhảy vượt cấp.
- **Bước 0 (Tự động trên dữ liệu Phase B0)**:
  - Đo trên tập ca chuyển mạch: tập lõi **22 kỹ năng 3-bài** và tập mở rộng **26 kỹ năng thuộc các kind đa kỹ năng (`equation` 15 + `evaluate` 11)** (lưu ý `derivative`/`integral`/`vector`/`set` chỉ có 2 kỹ năng/kind nên cùng-kind chỉ còn 1 kỹ năng đích).
  - Bổ sung bộ trace tổng hợp **chủ động phủ `is_mastered_skill`** (học sinh có `>= 3` quan sát đúng không lỗi ở kỹ năng có `>= 4` bài — 15/37 kỹ năng — và vẫn còn bài chưa làm ở kỹ năng đó).
  - **Ngưỡng dừng định lượng**:
    - So `Emb_A3_same_kind` với `Control_same_kind` (không so với `A1` vì ở ca chuyển mạch `A1` luôn rơi về `_baseline`): nếu tỷ lệ khác biệt **`< 20%`** số ca → **dừng**, không tổ chức chấm mù.
    - Nếu `is_mastered_skill` làm đổi top-1 **`< 10%`** trên tập trace phủ `is_mastered_skill` → rút gọn công thức bỏ `is_mastered_skill`.
    - So `A2` vs `A3`: chỉ giữ `A3` nếu tạo khác biệt trên các trace đa kỹ năng; ngược lại rút gọn về `A2`.
    - Kiểm tra định tính nhanh nhánh `cross_kind`: ghi nhận tỷ lệ ca nhảy vượt cấp (vd `linear-equation-*` → `derivative`/`integral`).
- **Bước 1 — Chấm mù theo cặp & Kiểm định dấu có hướng (Cổng DEC03)**:
  - **Đơn vị phân tích độc lập**: ghi trước là **kỹ năng nguồn** (1 cặp độc lập / kỹ năng nguồn: tối đa `22` cặp trên tập 3-bài hoặc `26` cặp trên tập `equation` + `evaluate`).
  - **Cặp so sánh chính (cùng kho ứng viên)**: cấu hình embedding thắng Bước 0 (mặc định `same_kind`) vs `Control_same_kind`, xáo trộn ngẫu nhiên thứ tự A/B từng cặp. (Nếu đánh giá `cross_kind`, chấm bảng tách riêng so với `same_kind`.)
  - **Thang chấm 3 mức**: `A tốt hơn` / `B tốt hơn` / `Ngang nhau`.
  - **Rubric ghi trước cho "tốt hơn"**: (1) cùng chủ đề/mạch kiến thức liên quan trực tiếp, (2) không nhảy vượt cấp kiến thức, (3) phù hợp để luyện nối tiếp sau khi cạn kỹ năng nguồn.
  - **Quy tắc gộp 2 reviewer độc lập ghi trước**: báo cáo tỷ lệ đồng thuận (và Cohen's kappa). Cả 2 cùng chọn một phương án → tính thắng; 2 người chọn ngược nhau → tính hòa (hoặc chuyển reviewer thứ 3 độc lập phân xử); 1 thắng + 1 hòa → chuyển reviewer thứ 3 phân xử (nếu không có reviewer thứ 3 thì tính hòa để bảo thủ).
  - **Kiểm định dấu có hướng (Directional two-sided sign test, $p < 0.05$)**: tính trên `n` cặp không hòa, yêu cầu **embedding thắng > đối chứng** VÀ vượt ngưỡng nhị thức hai phía $p < 0.05$: `n=12: >=10`, `n=15: >=12`, `n=20: >=15`, `n=22: >=17`, `n=26: >=19` (nếu `n < 6` thì không đủ lực thống kê → không đạt cổng).
  - **Ngưỡng độ trễ & quyền riêng tư**: dùng `mean_policy_ms_by_attempt_count` từ [`evaluation/adaptation/replay.py`](../../evaluation/adaptation/replay.py) (mốc 10 và 1.000 attempts) làm baseline; độ trễ chế độ `embedding` (trạng thái cache hit) tăng **không quá `+1 ms`** so với `profile_continue`, giữ `Cache-Control: no-store` và 0 dữ liệu học sinh gửi ra ngoài.

### 6.4. Kết quả kiểm chứng thực tế (đã đo trên `feat/recommendation-digital-twin`)
- **Phase A (`profile_continue`)**:
  - `baseline`, `targeted`, `profile` có `0` diff trên `replay.py` và `evaluate_heldout.py`.
  - `profile_continue` đạt **37/37 comparable** trên cả 5 kịch bản comparable của `evaluate_heldout.py` (nâng `correction_without_help` từ `1/37` → `37/37` bằng `continue_recent_skill`; giữ `37/37` ở `weaker_skill_is_not_latest`).
  - Tần suất kích hoạt Tầng 2a (`support_dependent_skill`): `0/6` trên `traces.json` và `37/74` trên `phase_a_skill_replays`.
- **Phase B0 (`gemini-embedding-001`, 256 chiều)**:
  - **Bước 0** ([`b0_step0_report.md`](../../evaluation/adaptation/b0_step0_report.md)): `Emb_A3_same_kind` khác `Control_same_kind` **21/22 (95.5%)** trên 22 kỹ năng 3-bài và **26/26 (100.0%)** trên 26 kỹ năng đa kỹ năng; `A2` vs `A3` khác **21/22 (95.5%)**; `is_mastered_skill` đổi top-1 **7/26 (26.9%)**; ablation `cross_kind` đổi kind **5/22** với **0** ca nhảy vượt cấp.
  - **Bước 1** ([`b0_step1_report.md`](../../evaluation/adaptation/b0_step1_report.md)): sau khi gộp 2 reviewer LLM, `embedding` thắng **15**, `Control` thắng **1**, hòa **10** ($p = 0.0005$).
- **Phase B1 (`embedding`)**:
  - **Backfill & đối chiếu B0 trên `mathcdt_dev`**: nhúng **170/170** bài public đã duyệt (chạy lại lần 2: `embedded: 0`); **0/170** lệch `content_hash` so với `b0_embeddings.json`, cosine `0.99999998–1.00000002` (**0** bài lệch quá `1e-3`).
  - **Độ trễ HTTP cache-hit `GET /api/v1/recommendations`** (100 cặp xen kẽ đảo chiều, `GEMINI_API_KEY=""`, `Cache-Control: no-store`, tài khoản cạn 3/3 bài `exponential-equation`): `embedding` `mean = 14.646 ms` (`median = 14.405 ms`, `p95 = 16.455 ms`) vs `profile_continue` `mean = 14.335 ms` (`median = 14.029 ms`, `p95 = 16.273 ms`) → chênh lệch **`+0.311 ms`** (đạt `<= +1.0 ms`).
  - **Replay & Held-out với `B0EmbeddingStore`**: `replay.py` (`30` quyết định traces + `1.110` quyết định expanded_skill) và `evaluate_heldout.py` đều đạt `"failures": []`; pytest bộ liên quan đạt **115 passed, 170 subtests passed**.
