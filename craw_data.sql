BEGIN;

-- ===== DỮ LIỆU CỐ ĐỊNH =====
INSERT INTO skill (code, name_vi, sort_order) VALUES
  ('EXPAND_BRACKETS',    'Phá ngoặc', 1),
  ('TRANSPOSE_TERM',     'Chuyển vế', 2),
  ('COMBINE_LIKE_TERMS', 'Gộp hạng tử đồng dạng', 3),
  ('DIVIDE_BOTH_SIDES',  'Chia hai vế cho cùng một số', 4)
ON CONFLICT (code) DO NOTHING;

INSERT INTO error_type (code, skill_id, name_vi, explanation_vi)
SELECT v.code, s.skill_id, v.name_vi, v.expl
FROM (VALUES
  ('DISTRIBUTE_PARTIAL', 'EXPAND_BRACKETS', 'Nhân phân phối thiếu hạng tử',
   'Số đứng trước ngoặc phải nhân với mọi hạng tử trong ngoặc.'),
  ('DISTRIBUTE_SIGN', 'EXPAND_BRACKETS', 'Sai dấu khi phá ngoặc',
   'Nhân số âm vào ngoặc thì dấu của mọi hạng tử trong ngoặc đều đổi.'),
  ('SIGN_ON_TRANSPOSE', 'TRANSPOSE_TERM', 'Sai dấu khi chuyển vế',
   'Chuyển một hạng tử sang vế kia thì phải đổi dấu hạng tử đó.'),
  ('COMBINE_ARITHMETIC', 'COMBINE_LIKE_TERMS', 'Tính sai khi gộp hạng tử',
   'Gộp hạng tử đồng dạng bằng cách cộng hoặc trừ các hệ số của chúng.'),
  ('DIVIDE_WRONG_OP', 'DIVIDE_BOTH_SIDES', 'Trừ thay vì chia',
   'Để tìm x từ ax = b, chia hai vế cho a chứ không trừ a.'),
  ('DIVIDE_SIGN', 'DIVIDE_BOTH_SIDES', 'Sai dấu khi chia cho số âm',
   'Chia hai vế cho số âm thì dấu của kết quả đổi theo.')
) v(code, skill_code, name_vi, expl)
JOIN skill s ON s.code = v.skill_code
ON CONFLICT (code) DO NOTHING;

INSERT INTO reviewed_hint (error_type_id, level, content_vi, status, reviewed_by, reviewed_at)
SELECT et.error_type_id, v.level, v.content, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'
FROM (VALUES
  ('DISTRIBUTE_PARTIAL', 2, 'Em kiểm tra xem số trước ngoặc đã nhân với những hạng tử nào.'),
  ('DISTRIBUTE_SIGN',    2, 'Khi nhân một số âm với hạng tử âm, kết quả mang dấu gì?'),
  ('SIGN_ON_TRANSPOSE',  2, 'Khi chuyển một hạng tử sang vế kia, dấu của nó thay đổi thế nào?'),
  ('COMBINE_ARITHMETIC', 2, 'Em tính lại phép cộng, trừ các hệ số ở bước này.'),
  ('DIVIDE_WRONG_OP',    2, 'Từ ax = b, phép nào làm hệ số a biến mất?'),
  ('DIVIDE_SIGN',        2, 'Chia cho một số âm thì dấu của kết quả ra sao?')
) v(et_code, level, content)
JOIN error_type et ON et.code = v.et_code
WHERE NOT EXISTS (SELECT 1 FROM reviewed_hint h
                  WHERE h.error_type_id = et.error_type_id AND h.level = v.level);
-- ===== HẾT DỮ LIỆU CỐ ĐỊNH =====

-- ===== exercise[cite: 1] =====
INSERT INTO exercise (code, equation_text, equation_canonical, solution_kind, solution_value,
                      difficulty, status, reviewed_by, reviewed_at) VALUES
  ('LE-1001', '2x + 5 = 13',                     'Eq(2*x + 5, 13)',                     'unique',   '4',  1, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1002', 'x - 7 = 12',                      'Eq(x - 7, 12)',                       'unique',   '19', 1, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1003', '4x - 3 = x + 9',                  'Eq(4*x - 3, x + 9)',                  'unique',   '4',  2, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1004', '5x + 2 = 4x - 6',                 'Eq(5*x + 2, 4*x - 6)',                'unique',   '-8', 2, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1005', '2(x + 4) = 14',                   'Eq(2*(x + 4), 14)',                   'unique',   '3',  2, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1006', '-3(x - 2) = 15',                  'Eq(-3*(x - 2), 15)',                  'unique',   '-3', 2, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1007', '3(x - 1) = x + 7',                'Eq(3*(x - 1), x + 7)',                'unique',   '5',  3, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1008', '4(x + 2) = 2x + 2',               'Eq(4*(x + 2), 2*x + 2)',              'unique',   '-3', 3, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1009', '10 - 2(x - 3) = x + 1',           'Eq(10 - 2*(x - 3), x + 1)',           'unique',   '5',  3, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1010', '2(x + 5) = 3(x - 1)',             'Eq(2*(x + 5), 3*(x - 1))',            'unique',   '13', 4, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1011', '5(x - 2) - 4 = 2(x + 1) + 2',     'Eq(5*(x - 2) - 4, 2*(x + 1) + 2)',    'unique',   '6',  4, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1012', '3(x + 1) + 2(x - 2) = 2(x + 4) + 3', 'Eq(3*(x + 1) + 2*(x - 2), 2*(x + 4) + 3)', 'unique', '4', 5, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1013', '3(x + 2) = 3x + 1',               'Eq(3*(x + 2), 3*x + 1)',              'none',     NULL, 3, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1014', '2(x - 4) = 2(x + 1)',             'Eq(2*(x - 4), 2*(x + 1))',            'none',     NULL, 4, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07'),
  ('LE-1015', '4(x - 2) = 4x - 8',               'Eq(4*(x - 2), 4*x - 8)',              'infinite', NULL, 3, 'reviewed', 'seed.gemini', '2026-10-18 23:00+07')
ON CONFLICT (code) DO NOTHING;

-- ===== exercise_skill[cite: 1] =====
INSERT INTO exercise_skill (exercise_id, skill_id)
SELECT e.exercise_id, s.skill_id
FROM (VALUES
  ('LE-1001', 'TRANSPOSE_TERM'), ('LE-1001', 'COMBINE_LIKE_TERMS'), ('LE-1001', 'DIVIDE_BOTH_SIDES'),
  ('LE-1002', 'TRANSPOSE_TERM'), ('LE-1002', 'COMBINE_LIKE_TERMS'),
  ('LE-1003', 'TRANSPOSE_TERM'), ('LE-1003', 'COMBINE_LIKE_TERMS'), ('LE-1003', 'DIVIDE_BOTH_SIDES'),
  ('LE-1004', 'TRANSPOSE_TERM'), ('LE-1004', 'COMBINE_LIKE_TERMS'),
  ('LE-1005', 'EXPAND_BRACKETS'), ('LE-1005', 'TRANSPOSE_TERM'), ('LE-1005', 'COMBINE_LIKE_TERMS'), ('LE-1005', 'DIVIDE_BOTH_SIDES'),
  ('LE-1006', 'EXPAND_BRACKETS'), ('LE-1006', 'TRANSPOSE_TERM'), ('LE-1006', 'COMBINE_LIKE_TERMS'), ('LE-1006', 'DIVIDE_BOTH_SIDES'),
  ('LE-1007', 'EXPAND_BRACKETS'), ('LE-1007', 'TRANSPOSE_TERM'), ('LE-1007', 'COMBINE_LIKE_TERMS'), ('LE-1007', 'DIVIDE_BOTH_SIDES'),
  ('LE-1008', 'EXPAND_BRACKETS'), ('LE-1008', 'TRANSPOSE_TERM'), ('LE-1008', 'COMBINE_LIKE_TERMS'), ('LE-1008', 'DIVIDE_BOTH_SIDES'),
  ('LE-1009', 'EXPAND_BRACKETS'), ('LE-1009', 'TRANSPOSE_TERM'), ('LE-1009', 'COMBINE_LIKE_TERMS'), ('LE-1009', 'DIVIDE_BOTH_SIDES'),
  ('LE-1010', 'EXPAND_BRACKETS'), ('LE-1010', 'TRANSPOSE_TERM'), ('LE-1010', 'COMBINE_LIKE_TERMS'), ('LE-1010', 'DIVIDE_BOTH_SIDES'),
  ('LE-1011', 'EXPAND_BRACKETS'), ('LE-1011', 'TRANSPOSE_TERM'), ('LE-1011', 'COMBINE_LIKE_TERMS'), ('LE-1011', 'DIVIDE_BOTH_SIDES'),
  ('LE-1012', 'EXPAND_BRACKETS'), ('LE-1012', 'TRANSPOSE_TERM'), ('LE-1012', 'COMBINE_LIKE_TERMS'), ('LE-1012', 'DIVIDE_BOTH_SIDES'),
  ('LE-1013', 'EXPAND_BRACKETS'), ('LE-1013', 'TRANSPOSE_TERM'), ('LE-1013', 'COMBINE_LIKE_TERMS'),
  ('LE-1014', 'EXPAND_BRACKETS'), ('LE-1014', 'TRANSPOSE_TERM'), ('LE-1014', 'COMBINE_LIKE_TERMS'),
  ('LE-1015', 'EXPAND_BRACKETS'), ('LE-1015', 'TRANSPOSE_TERM'), ('LE-1015', 'COMBINE_LIKE_TERMS')
) v(ex_code, skill_code)
JOIN exercise e ON e.code = v.ex_code
JOIN skill s    ON s.code = v.skill_code
ON CONFLICT DO NOTHING;

-- ===== learner[cite: 1] =====
INSERT INTO learner (learner_id, username, password_hash, display_name, grade)
OVERRIDING SYSTEM VALUE VALUES
  (1001, 'mock.khanh', '$argon2id$v=19$m=65536,t=3,p=4$bW9jaw$bW9jaw', 'Nguyễn Quốc Khánh', 8),
  (1002, 'mock.linh',  '$argon2id$v=19$m=65536,t=3,p=4$bW9jaw$bW9jaw', 'Phạm Phương Linh',  8),
  (1003, 'mock.minh',  '$argon2id$v=19$m=65536,t=3,p=4$bW9jaw$bW9jaw', 'Hoàng Tuấn Minh',   8);

-- ===== attempt[cite: 1] =====
INSERT INTO attempt (attempt_id, learner_id, exercise_id, status, created_at, ended_at)
OVERRIDING SYSTEM VALUE
SELECT v.id, v.learner_id, e.exercise_id, v.status, v.created_at::timestamptz, v.ended_at::timestamptz
FROM (VALUES
  (1001, 1001, 'LE-1001', 'completed',   '2026-10-18 08:00:00+07', '2026-10-18 08:05:00+07'),
  (1002, 1001, 'LE-1002', 'completed',   '2026-10-18 08:10:00+07', '2026-10-18 08:13:00+07'),
  (1003, 1001, 'LE-1005', 'completed',   '2026-10-18 08:20:00+07', '2026-10-18 08:26:00+07'),
  (1004, 1001, 'LE-1006', 'completed',   '2026-10-18 08:30:00+07', '2026-10-18 08:37:00+07'),
  (1005, 1002, 'LE-1003', 'completed',   '2026-10-18 09:00:00+07', '2026-10-18 09:05:00+07'),
  (1006, 1002, 'LE-1004', 'completed',   '2026-10-18 09:10:00+07', '2026-10-18 09:15:00+07'),
  (1007, 1002, 'LE-1013', 'completed',   '2026-10-18 09:20:00+07', '2026-10-18 09:24:00+07'),
  (1008, 1003, 'LE-1015', 'completed',   '2026-10-18 10:00:00+07', '2026-10-18 10:04:00+07'),
  (1009, 1003, 'LE-1007', 'completed',   '2026-10-18 10:10:00+07', '2026-10-18 10:16:00+07'),
  (1010, 1002, 'LE-1008', 'in_progress', '2026-10-18 10:20:00+07', NULL),
  (1011, 1003, 'LE-1009', 'in_progress', '2026-10-18 10:30:00+07', NULL),
  (1012, 1001, 'LE-1010', 'abandoned',   '2026-10-18 10:40:00+07', '2026-10-18 10:45:00+07')
) v(id, learner_id, ex_code, status, created_at, ended_at)
JOIN exercise e ON e.code = v.ex_code;

-- ===== solution_step[cite: 1] =====
INSERT INTO solution_step (solution_step_id, attempt_id, position) OVERRIDING SYSTEM VALUE VALUES
  (1001, 1001, 1), (1002, 1001, 2), (1003, 1001, 3),
  (1004, 1002, 1), (1005, 1002, 2),
  (1006, 1003, 1), (1007, 1003, 2), (1008, 1003, 3), (1009, 1003, 4),
  (1010, 1004, 1), (1011, 1004, 2), (1012, 1004, 3), (1013, 1004, 4),
  (1014, 1005, 1), (1015, 1005, 2), (1016, 1005, 3),
  (1017, 1006, 1), (1018, 1006, 2),
  (1019, 1007, 1), (1020, 1007, 2), (1021, 1007, 3),
  (1022, 1008, 1), (1023, 1008, 2), (1024, 1008, 3),
  (1025, 1009, 1), (1026, 1009, 2), (1027, 1009, 3), (1028, 1009, 4),
  (1029, 1010, 1), (1030, 1010, 2),
  (1031, 1011, 1), (1032, 1011, 2),
  (1033, 1012, 1), (1034, 1012, 2);

-- ===== step_revision[cite: 1] =====
INSERT INTO step_revision (step_revision_id, solution_step_id, revision_no, input_text, parsed_expr, created_at)
OVERRIDING SYSTEM VALUE VALUES
  -- Attempt 1001 (LE-1001: 2x + 5 = 13, x = 4). Bước 3 chèn DIVIDE_WRONG_OP.
  (1001, 1001, 1, '2x = 13 - 5',        'Eq(2*x, 13 - 5)',        '2026-10-18 08:01:00+07'),
  (1002, 1002, 1, '2x = 8',             'Eq(2*x, 8)',             '2026-10-18 08:02:00+07'),
  (1003, 1003, 1, 'x = 6',              'Eq(x, 6)',               '2026-10-18 08:03:00+07'),
  (1004, 1003, 2, 'x = 4',              'Eq(x, 4)',               '2026-10-18 08:04:00+07'),

  -- Attempt 1002 (LE-1002: x - 7 = 12, x = 19). Không có lỗi.
  (1005, 1004, 1, 'x = 12 + 7',         'Eq(x, 12 + 7)',          '2026-10-18 08:11:00+07'),
  (1006, 1005, 1, 'x = 19',             'Eq(x, 19)',              '2026-10-18 08:12:00+07'),

  -- Attempt 1003 (LE-1005: 2(x + 4) = 14, x = 3). Bước 1 chèn DISTRIBUTE_PARTIAL.
  (1007, 1006, 1, '2x + 4 = 14',        'Eq(2*x + 4, 14)',        '2026-10-18 08:21:00+07'),
  (1008, 1006, 2, '2x + 8 = 14',        'Eq(2*x + 8, 14)',        '2026-10-18 08:22:00+07'),
  (1009, 1007, 1, '2x = 14 - 8',        'Eq(2*x, 14 - 8)',        '2026-10-18 08:23:00+07'),
  (1010, 1008, 1, '2x = 6',             'Eq(2*x, 6)',             '2026-10-18 08:24:00+07'),
  (1011, 1009, 1, 'x = 3',              'Eq(x, 3)',               '2026-10-18 08:25:00+07'),

  -- Attempt 1004 (LE-1006: -3(x - 2) = 15, x = -3). Bước 1 chèn DISTRIBUTE_SIGN, bước 4 chèn DIVIDE_SIGN.
  (1012, 1010, 1, '-3x - 6 = 15',       'Eq(-3*x - 6, 15)',       '2026-10-18 08:31:00+07'),
  (1013, 1010, 2, '-3x + 6 = 15',       'Eq(-3*x + 6, 15)',       '2026-10-18 08:32:00+07'),
  (1014, 1011, 1, '-3x = 15 - 6',       'Eq(-3*x, 15 - 6)',       '2026-10-18 08:33:00+07'),
  (1015, 1012, 1, '-3x = 9',            'Eq(-3*x, 9)',            '2026-10-18 08:34:00+07'),
  (1016, 1013, 1, 'x = 3',              'Eq(x, 3)',               '2026-10-18 08:35:00+07'),
  (1017, 1013, 2, 'x = -3',             'Eq(x, -3)',              '2026-10-18 08:36:00+07'),

  -- Attempt 1005 (LE-1003: 4x - 3 = x + 9, x = 4). Bước 1 rev 1 là oversized_step (3 phép).
  (1018, 1014, 1, '3x = 12',            'Eq(3*x, 12)',            '2026-10-18 09:01:00+07'),
  (1019, 1014, 2, '4x - x = 9 + 3',     'Eq(4*x - x, 9 + 3)',     '2026-10-18 09:02:00+07'),
  (1020, 1015, 1, '3x = 12',            'Eq(3*x, 12)',            '2026-10-18 09:03:00+07'),
  (1021, 1016, 1, 'x = 4',              'Eq(x, 4)',               '2026-10-18 09:04:00+07'),

  -- Attempt 1006 (LE-1004: 5x + 2 = 4x - 6, x = -8). Bước 1 chèn SIGN_ON_TRANSPOSE, bước 2 chèn COMBINE_ARITHMETIC.
  (1022, 1017, 1, '5x - 4x = -6 + 2',   'Eq(5*x - 4*x, -6 + 2)',  '2026-10-18 09:11:00+07'),
  (1023, 1017, 2, '5x - 4x = -6 - 2',   'Eq(5*x - 4*x, -6 - 2)',  '2026-10-18 09:12:00+07'),
  (1024, 1018, 1, 'x = -7',             'Eq(x, -7)',              '2026-10-18 09:13:00+07'),
  (1025, 1018, 2, 'x = -8',             'Eq(x, -8)',              '2026-10-18 09:14:00+07'),

  -- Attempt 1007 (LE-1013: 3(x + 2) = 3x + 1, vô nghiệm). Không có lỗi.
  (1026, 1019, 1, '3x + 6 = 3x + 1',    'Eq(3*x + 6, 3*x + 1)',   '2026-10-18 09:21:00+07'),
  (1027, 1020, 1, '3x - 3x = 1 - 6',    'Eq(3*x - 3*x, 1 - 6)',   '2026-10-18 09:22:00+07'),
  (1028, 1021, 1, '0 = -5',             'Eq(0, -5)',              '2026-10-18 09:23:00+07'),

  -- Attempt 1008 (LE-1015: 4(x - 2) = 4x - 8, vô số nghiệm). Không có lỗi.
  (1029, 1022, 1, '4x - 8 = 4x - 8',    'Eq(4*x - 8, 4*x - 8)',   '2026-10-18 10:01:00+07'),
  (1030, 1023, 1, '4x - 4x = -8 + 8',   'Eq(4*x - 4*x, -8 + 8)',  '2026-10-18 10:02:00+07'),
  (1031, 1024, 1, '0 = 0',              'Eq(0, 0)',               '2026-10-18 10:03:00+07'),

  -- Attempt 1009 (LE-1007: 3(x - 1) = x + 7, x = 5). Bước 3 chèn COMBINE_ARITHMETIC.
  (1032, 1025, 1, '3x - 3 = x + 7',     'Eq(3*x - 3, x + 7)',     '2026-10-18 10:11:00+07'),
  (1033, 1026, 1, '3x - x = 7 + 3',     'Eq(3*x - x, 7 + 3)',     '2026-10-18 10:12:00+07'),
  (1034, 1027, 1, '2x = 11',            'Eq(2*x, 11)',            '2026-10-18 10:13:00+07'),
  (1035, 1027, 2, '2x = 10',            'Eq(2*x, 10)',            '2026-10-18 10:14:00+07'),
  (1036, 1028, 1, 'x = 5',              'Eq(x, 5)',               '2026-10-18 10:15:00+07'),

  -- Attempt 1010 (LE-1008: 4(x + 2) = 2x + 2, in_progress). Bước 1 chèn DISTRIBUTE_PARTIAL.
  (1037, 1029, 1, '4x + 2 = 2x + 2',    'Eq(4*x + 2, 2*x + 2)',   '2026-10-18 10:21:00+07'),
  (1038, 1029, 2, '4x + 8 = 2x + 2',    'Eq(4*x + 8, 2*x + 2)',   '2026-10-18 10:22:00+07'),
  (1039, 1030, 1, '4x - 2x = 2 - 8',    'Eq(4*x - 2*x, 2 - 8)',   '2026-10-18 10:23:00+07'),

  -- Attempt 1011 (LE-1009: 10 - 2(x - 3) = x + 1, in_progress). Bước 1 chèn DISTRIBUTE_SIGN.
  (1040, 1031, 1, '10 - 2x - 6 = x + 1', 'Eq(10 - 2*x - 6, x + 1)', '2026-10-18 10:31:00+07'),
  (1041, 1031, 2, '10 - 2x + 6 = x + 1', 'Eq(10 - 2*x + 6, x + 1)', '2026-10-18 10:32:00+07'),
  (1042, 1032, 1, '16 - 2x = x + 1',     'Eq(16 - 2*x, x + 1)',     '2026-10-18 10:33:00+07'),

  -- Attempt 1012 (LE-1010: 2(x + 5) = 3(x - 1), abandoned). Bước 2 chèn SIGN_ON_TRANSPOSE.
  (1043, 1033, 1, '2x + 10 = 3x - 3',   'Eq(2*x + 10, 3*x - 3)',  '2026-10-18 10:41:00+07'),
  (1044, 1034, 1, '2x - 3x = -3 + 10',  'Eq(2*x - 3*x, -3 + 10)', '2026-10-18 10:42:00+07'),
  (1045, 1034, 2, '2x - 3x = -3 - 10',  'Eq(2*x - 3*x, -3 - 10)', '2026-10-18 10:43:00+07');

-- ===== step_check[cite: 1] =====
INSERT INTO step_check (step_check_id, step_revision_id, previous_revision_id, result, error_type_id,
                        feedback_vi, details, is_final_answer, checker_version, checked_at)
OVERRIDING SYSTEM VALUE
SELECT v.id, v.rev, v.prev, v.result, et.error_type_id, v.feedback, v.details::jsonb,
       v.is_final, 'mock', v.checked_at::timestamptz
FROM (VALUES
  -- Attempt 1001
  (1001, 1001, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:5"]}', false, '2026-10-18 08:01:05+07'),
  (1002, 1002, 1001,         'valid',   NULL, 'Hợp lệ', '{"ops":["combine_like_terms"]}', false, '2026-10-18 08:02:05+07'),
  (1003, 1003, 1002,         'invalid', 'DIVIDE_WRONG_OP',
     'Bước 3 chưa đúng: cần chia hai vế cho 2 thay vì lấy 8 trừ 2.',
     '{"injected_error":"DIVIDE_WRONG_OP","correct_step":"x = 4"}', false, '2026-10-18 08:03:05+07'),
  (1004, 1004, 1002,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["divide_both_sides:2"]}', true, '2026-10-18 08:04:05+07'),

  -- Attempt 1002
  (1005, 1005, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["add_both_sides:7"]}', false, '2026-10-18 08:11:05+07'),
  (1006, 1006, 1005,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["combine_like_terms"]}', true, '2026-10-18 08:12:05+07'),

  -- Attempt 1003
  (1007, 1007, NULL::bigint, 'invalid', 'DISTRIBUTE_PARTIAL',
     'Bước 1 chưa đúng: chưa nhân 2 với hạng tử 4 trong ngoặc.',
     '{"injected_error":"DISTRIBUTE_PARTIAL","correct_step":"2x + 8 = 14"}', false, '2026-10-18 08:21:05+07'),
  (1008, 1008, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 08:22:05+07'),
  (1009, 1009, 1008,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:8"]}', false, '2026-10-18 08:23:05+07'),
  (1010, 1010, 1009,         'valid',   NULL, 'Hợp lệ', '{"ops":["combine_like_terms"]}', false, '2026-10-18 08:24:05+07'),
  (1011, 1011, 1010,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["divide_both_sides:2"]}', true, '2026-10-18 08:25:05+07'),

  -- Attempt 1004
  (1012, 1012, NULL::bigint, 'invalid', 'DISTRIBUTE_SIGN',
     'Bước 1 chưa đúng: nhân -3 với -2 phải đổi dấu thành +6.',
     '{"injected_error":"DISTRIBUTE_SIGN","correct_step":"-3x + 6 = 15"}', false, '2026-10-18 08:31:05+07'),
  (1013, 1013, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 08:32:05+07'),
  (1014, 1014, 1013,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:6"]}', false, '2026-10-18 08:33:05+07'),
  (1015, 1015, 1014,         'valid',   NULL, 'Hợp lệ', '{"ops":["combine_like_terms"]}', false, '2026-10-18 08:34:05+07'),
  (1016, 1016, 1015,         'invalid', 'DIVIDE_SIGN',
     'Bước 4 chưa đúng: chia hai vế cho -3 thì kết quả phải đổi dấu.',
     '{"injected_error":"DIVIDE_SIGN","correct_step":"x = -3"}', false, '2026-10-18 08:35:05+07'),
  (1017, 1017, 1015,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["divide_both_sides:-3"]}', true, '2026-10-18 08:36:05+07'),

  -- Attempt 1005
  (1018, 1018, NULL::bigint, 'oversized_step', NULL,
     'Bước quá dài: em hãy viết từng bước, mỗi bước tối đa 2 phép biến đổi.',
     '{"ops_needed":3}', false, '2026-10-18 09:01:05+07'),
  (1019, 1019, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:x","add_both_sides:3"]}', false, '2026-10-18 09:02:05+07'),
  (1020, 1020, 1019,         'valid',   NULL, 'Hợp lệ', '{"ops":["combine_like_terms"]}', false, '2026-10-18 09:03:05+07'),
  (1021, 1021, 1020,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["divide_both_sides:3"]}', true, '2026-10-18 09:04:05+07'),

  -- Attempt 1006
  (1022, 1022, NULL::bigint, 'invalid', 'SIGN_ON_TRANSPOSE',
     'Bước 1 chưa đúng: khi chuyển +2 sang vế phải cần đổi dấu thành -2.',
     '{"injected_error":"SIGN_ON_TRANSPOSE","correct_step":"5x - 4x = -6 - 2"}', false, '2026-10-18 09:11:05+07'),
  (1023, 1023, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:4*x","subtract_both_sides:2"]}', false, '2026-10-18 09:12:05+07'),
  (1024, 1024, 1023,         'invalid', 'COMBINE_ARITHMETIC',
     'Bước 2 chưa đúng: -6 trừ 2 bằng -8 chứ không bằng -7.',
     '{"injected_error":"COMBINE_ARITHMETIC","correct_step":"x = -8"}', false, '2026-10-18 09:13:05+07'),
  (1025, 1025, 1023,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["combine_like_terms"]}', true, '2026-10-18 09:14:05+07'),

  -- Attempt 1007
  (1026, 1026, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 09:21:05+07'),
  (1027, 1027, 1026,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:3*x","subtract_both_sides:6"]}', false, '2026-10-18 09:22:05+07'),
  (1028, 1028, 1027,         'valid',   NULL, 'Hợp lệ, phương trình vô nghiệm', '{"ops":["combine_like_terms"]}', true, '2026-10-18 09:23:05+07'),

  -- Attempt 1008
  (1029, 1029, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 10:01:05+07'),
  (1030, 1030, 1029,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:4*x","add_both_sides:8"]}', false, '2026-10-18 10:02:05+07'),
  (1031, 1031, 1030,         'valid',   NULL, 'Hợp lệ, phương trình có vô số nghiệm', '{"ops":["combine_like_terms"]}', true, '2026-10-18 10:03:05+07'),

  -- Attempt 1009
  (1032, 1032, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 10:11:05+07'),
  (1033, 1033, 1032,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:x","add_both_sides:3"]}', false, '2026-10-18 10:12:05+07'),
  (1034, 1034, 1033,         'invalid', 'COMBINE_ARITHMETIC',
     'Bước 3 chưa đúng: 7 cộng 3 bằng 10 chứ không bằng 11.',
     '{"injected_error":"COMBINE_ARITHMETIC","correct_step":"2x = 10"}', false, '2026-10-18 10:13:05+07'),
  (1035, 1035, 1033,         'valid',   NULL, 'Hợp lệ', '{"ops":["combine_like_terms"]}', false, '2026-10-18 10:14:05+07'),
  (1036, 1036, 1035,         'valid',   NULL, 'Hợp lệ, đã tìm được nghiệm', '{"ops":["divide_both_sides:2"]}', true, '2026-10-18 10:15:05+07'),

  -- Attempt 1010
  (1037, 1037, NULL::bigint, 'invalid', 'DISTRIBUTE_PARTIAL',
     'Bước 1 chưa đúng: số 4 ngoài ngoặc phải nhân với cả hạng tử 2.',
     '{"injected_error":"DISTRIBUTE_PARTIAL","correct_step":"4x + 8 = 2x + 2"}', false, '2026-10-18 10:21:05+07'),
  (1038, 1038, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 10:22:05+07'),
  (1039, 1039, 1038,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:2*x","subtract_both_sides:8"]}', false, '2026-10-18 10:23:05+07'),

  -- Attempt 1011
  (1040, 1040, NULL::bigint, 'invalid', 'DISTRIBUTE_SIGN',
     'Bước 1 chưa đúng: nhân -2 với -3 phải được +6.',
     '{"injected_error":"DISTRIBUTE_SIGN","correct_step":"10 - 2x + 6 = x + 1"}', false, '2026-10-18 10:31:05+07'),
  (1041, 1041, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand"]}', false, '2026-10-18 10:32:05+07'),
  (1042, 1042, 1041,         'valid',   NULL, 'Hợp lệ', '{"ops":["combine_like_terms"]}', false, '2026-10-18 10:33:05+07'),

  -- Attempt 1012
  (1043, 1043, NULL::bigint, 'valid',   NULL, 'Hợp lệ', '{"ops":["expand","expand"]}', false, '2026-10-18 10:41:05+07'),
  (1044, 1044, 1043,         'invalid', 'SIGN_ON_TRANSPOSE',
     'Bước 2 chưa đúng: khi chuyển +10 sang vế phải cần đổi dấu thành -10.',
     '{"injected_error":"SIGN_ON_TRANSPOSE","correct_step":"2x - 3x = -3 - 10"}', false, '2026-10-18 10:42:05+07'),
  (1045, 1045, 1043,         'valid',   NULL, 'Hợp lệ', '{"ops":["subtract_both_sides:3*x","subtract_both_sides:10"]}', false, '2026-10-18 10:43:05+07')
) v(id, rev, prev, result, et_code, feedback, details, is_final, checked_at)
LEFT JOIN error_type et ON et.code = v.et_code;

-- ===== đồng bộ sequence =====
SELECT setval(pg_get_serial_sequence('learner', 'learner_id'),               (SELECT MAX(learner_id) FROM learner));
SELECT setval(pg_get_serial_sequence('attempt', 'attempt_id'),               (SELECT MAX(attempt_id) FROM attempt));
SELECT setval(pg_get_serial_sequence('solution_step', 'solution_step_id'),   (SELECT MAX(solution_step_id) FROM solution_step));
SELECT setval(pg_get_serial_sequence('step_revision', 'step_revision_id'),   (SELECT MAX(step_revision_id) FROM step_revision));
SELECT setval(pg_get_serial_sequence('step_check', 'step_check_id'),         (SELECT MAX(step_check_id) FROM step_check));

COMMIT;