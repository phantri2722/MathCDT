import { expect, type Page } from "@playwright/test";
import type { BatchDraftRow, DraftSpec, Rank } from "../../src/features/teacher/batch-refine";
import type { AssignmentResponse } from "../../src/shared/learning/types";

const SKILL = "linear-equation-balance";
export const LOWER_DIFFICULTY = "hạ độ khó xuống 1";
export const REPLACE_ADVANCED = "bỏ nhóm Giỏi ra khỏi bài cơ bản, tạo riêng 3 bài độ khó 3";
export const DRAFT_RATIONALE = "Có hai lượt làm nhất quán ở kỹ năng này.";

function proposal(student: string, rank: Rank = 2, slot: DraftSpec["slot"] = 1) {
  return {
    spec: {
      row_id: `${student}:${slot}`, student_id: student, slot, skill_key: SKILL,
      problem_kind: "equation", target_difficulty: rank, assume_pos: false, allow_no_solution: false,
    },
    has_difficulty_anchor: student !== "101",
    confidence: "medium",
    rationale: DRAFT_RATIONALE,
    evidence: { skill_key: SKILL, sample_count: 2, reason_code: "independent_completion", error_code: null, error_label: null },
  } satisfies Omit<BatchDraftRow, "segment" | "exercise">;
}

type PublishBody = {
  batch_key: string; due_at: string; note: string | null;
  rows: (Pick<AssignmentResponse, "student_id" | "equation_text" | "statement" | "problem_kind" | "assume_pos"> & { row_id: string })[];
};

export async function installTeacherAiRoutes(page: Page, { csrf, parallelDuplicates = false }: {
  csrf: string; parallelDuplicates?: boolean;
}) {
  const accounts = [
    ...Array.from({ length: 7 }, (_, index) => ({
      id: String(101 + index), email: `hoc-sinh-${index + 1}@example.com`, role: "student", verified: true,
    })),
    { id: "108", email: "chua-xac-thuc@example.com", role: "student", verified: false },
    ...Array.from({ length: 43 }, (_, index) => ({
      id: String(200 + index), email: `trang-${index + 1}@example.com`, role: "student", verified: true,
    })),
  ];
  const generateCalls: DraftSpec[][] = [];
  const publishCalls: PublishBody[] = [];
  const saved = new Map<string, AssignmentResponse[]>();
  const { promise: firstBatchHeld, resolve: releaseFirstBatch } = Promise.withResolvers<void>();
  let identity = "90";
  let verifyCount = 0;
  const student = () => identity === "106";

  await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
    account_id: identity, email: student() ? accounts[5].email : "teacher@example.com", role: student() ? "student" : "teacher",
    csrf_token: csrf,
  } }));
  await page.route("**/api/v1/accounts*", route => {
    const params = new URL(route.request().url()).searchParams;
    const query = params.get("q") ?? "";
    const offset = Number(params.get("offset") ?? 0);
    const limit = Number(params.get("limit"));
    const filtered = accounts.filter(account => account.email.includes(query));
    expect(params.get("role")).toBe("student");
    return route.fulfill({ json: { items: filtered.slice(offset, offset + limit), total: filtered.length } });
  });
  await page.route("**/api/v1/exercises/ai-plan-batch", route => {
    expect(route.request().headers()["x-csrf-token"]).toBe(csrf);
    const input = route.request().postDataJSON();
    expect(input).toMatchObject({
      student_ids: ["101", "102", "103", "104", "105", "106", "107"],
      count_per_student: 1, skill_key: SKILL, problem_kind: "equation", target_difficulty: 2,
    });
    return route.fulfill({ json: {
      intent: input.intent,
      specs: input.student_ids.slice(0, 6).map((id: string) => ({
        student_id: id, segment: id === "106" ? "advanced" : "weak", rows: [proposal(id)],
      })),
      excluded: [{ student_id: "107", exclusion: { status: "unverified", reason: "Chưa xác thực email" } }],
    } });
  });
  await page.route("**/api/v1/exercises/ai-generate-batch", async route => {
    const { rows, draft_rows } = route.request().postDataJSON() as {
      rows: DraftSpec[]; draft_rows: { row_id: string; equation_text?: string }[];
    };
    const initial = generateCalls.length < 2;
    generateCalls.push(rows);
    expect(new Set(rows.map(row => row.student_id)).size).toBeLessThanOrEqual(5);
    if (parallelDuplicates && initial) expect(draft_rows.every(row => row.equation_text === undefined)).toBe(true);
    if (initial && rows.some(row => row.student_id === "101")) await firstBatchHeld;
    await route.fulfill({ json: {
      rows: rows.map(row => initial && !parallelDuplicates && row.student_id === "101" ? {
        row_id: row.row_id, status: "error", code: "stack_invalid", reason: "STACK chưa kiểm tra được ô này.", retryable: true,
      } : {
        row_id: row.row_id, status: "ready", exercise: {
          equation_text: parallelDuplicates && row.student_id === "101" ? "x + 17 = 52"
            : parallelDuplicates && row.student_id === "106" ? "y + 17 = 52"
            : `${row.target_difficulty + 1}*x+${row.student_id}=${row.slot + 5}`,
          problem_kind: row.problem_kind, assume_pos: false, statement: "Giải phương trình.",
          primary_skill_key: SKILL, target_difficulty: row.target_difficulty, difficulty_rank: row.target_difficulty,
          estimated_difficulty: row.target_difficulty, anchored_difficulty: row.student_id === "101" ? null : row.target_difficulty,
          has_difficulty_anchor: row.student_id !== "101", preview: { status: "ok", reason: null, solution: null },
        },
      }),
    } });
  });
  await page.route("**/api/v1/exercises/preview", async route => {
    expect(route.request().postDataJSON()).toMatchObject({ equation_text: "4*x+102=20", problem_kind: "equation" });
    verifyCount++;
    await route.fulfill({ json: { status: "ok", reason: null, solution: null } });
  });
  await page.route("**/api/v1/exercises/ai-refine-batch", async route => {
    const input = route.request().postDataJSON();
    expect(JSON.stringify(input)).not.toMatch(/@example\.com|rationale|evidence|preview/);
    let operations;
    if (input.instruction === LOWER_DIFFICULTY) {
      expect(input.scope).toEqual({ type: "row_ids", row_ids: ["101:1"] });
      operations = [{ op: "regenerate", ...proposal("101", 1) }];
    } else {
      expect(input.instruction).toBe(REPLACE_ADVANCED);
      expect(input.scope).toEqual({ type: "all" });
      expect(input.history[0].instruction).toBe(LOWER_DIFFICULTY);
      expect(input.draft.find((row: DraftSpec) => row.student_id === "106")?.segment).toBe("advanced");
      operations = [
        { op: "remove", row_id: "106:1" },
        ...([1, 2, 3] as const).map(slot => ({ op: "add", ...proposal("106", 3, slot) })),
      ];
    }
    await route.fulfill({ json: {
      draft_revision: input.draft_revision, operations, history_turn: { instruction: input.instruction, scope: input.scope },
    } });
  });

  await page.route("**/api/v1/assignments/batch", async route => {
    expect(route.request().headers()["x-csrf-token"]).toBe(csrf);
    const body = route.request().postDataJSON() as PublishBody;
    publishCalls.push(body);
    expect(body.batch_key).toMatch(/^[a-f0-9-]{36}$/);
    expect(JSON.stringify(body)).not.toMatch(/confidence|rationale|evidence|segment|preview|@example\.com/);
    let assignments = saved.get(body.batch_key);
    if (!assignments) {
      assignments = body.rows.map((row, index) => ({
        id: String(501 + index), exercise_id: String(601 + index), exercise_key: `ai-${body.batch_key}-${row.row_id}`,
        equation_text: row.equation_text, problem_kind: row.problem_kind, assume_pos: row.assume_pos, statement: row.statement,
        visibility: "assigned", student_id: row.student_id, student_email: accounts.find(account => account.id === row.student_id)!.email,
        assigned_by: "90", assigned_by_email: "teacher@example.com", note: body.note, due_at: body.due_at, assigned_at: "2026-12-18T01:00:00Z",
        has_attempt: false, completed: false, open_attempt_id: null, completed_attempt_id: null,
      }));
      saved.set(body.batch_key, assignments);
      await route.fulfill({ status: 504, json: { detail: "Gateway chưa nhận được phản hồi." } });
      return;
    }
    expect(body).toEqual(publishCalls[0]);
    if (publishCalls.length === 2) {
      await route.fulfill({ status: 201, json: [] });
    } else {
      await route.fulfill({ status: 201, json: assignments });
    }
  });
  await page.route("**/api/v1/assignments", route => {
    const assignments = [...saved.values()].flat();
    return route.fulfill({ json: student() ? assignments.filter(item => item.student_id === identity) : assignments });
  });

  return {
    generateCalls, publishCalls, saved,
    releaseFirstBatch,
    switchToStudent: () => { identity = "106"; },
    verifiedEdits: () => verifyCount,
  };
}
