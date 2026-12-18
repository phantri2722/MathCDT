import { expect, test } from "@playwright/test";
import { NextRequest } from "next/server";
import { POST } from "../../src/app/api/[...path]/route";
import { applyBatchRefine, generateBatchRows, refineBatchDraft } from "../../src/features/teacher/batch-refine";
import type { BatchDraft, BatchDraftRow } from "../../src/features/teacher/batch-refine";

const REFINE = "/api/v1/exercises/ai-refine-batch";
const GENERATE = "/api/v1/exercises/ai-generate-batch";
const scope = { type: "all" } as const;
const instruction = "bỏ nhóm Giỏi ra khỏi bài cơ bản, tạo riêng 3 bài độ khó 3";

type Spec = BatchDraftRow["spec"];
type Rank = Spec["target_difficulty"];

function exercise(eq: string, rank: Rank) {
  return {
    equation_text: eq, problem_kind: "equation" as const, assume_pos: false, statement: null,
    primary_skill_key: "linear-equation-distribution", target_difficulty: rank, difficulty_rank: rank,
    estimated_difficulty: rank, anchored_difficulty: null, has_difficulty_anchor: false,
    preview: { status: "ok" as const, reason: null, solution: null },
  };
}

function draftRow(student_id: string, slot: Spec["slot"] = 1, rank: Rank = 1): BatchDraftRow {
  return {
    spec: {
      student_id, row_id: `${student_id}:${slot}`, slot, skill_key: "linear-equation-distribution",
      problem_kind: "equation", target_difficulty: rank, assume_pos: false, allow_no_solution: false,
    },
    segment: "advanced", confidence: "low", rationale: "fixture", has_difficulty_anchor: false,
    evidence: { skill_key: null, sample_count: 0, reason_code: "fixture", error_code: null, error_label: null },
    exercise: exercise(`x+${student_id}=${slot}`, rank),
  };
}

function draft(rows: BatchDraftRow[]): BatchDraft {
  return { draft_revision: "revision-1", rows, history: [] };
}

function generateEdit(op: "regenerate" | "add", student: string, slot: Spec["slot"] = 1, rank: Rank = 3) {
  const { segment, exercise, ...proposal } = draftRow(student, slot, rank);
  return { ...proposal, op, spec: { ...proposal.spec, hint: "" } };
}

function remove(row_id: string) {
  return { op: "remove", row_id };
}

function patchFor(operations: unknown[], draft_revision = "revision-1") {
  return { draft_revision, operations, history_turn: { scope, instruction } };
}

function ready(row: Spec) {
  return { row_id: row.row_id, status: "ready", exercise: exercise(`2*(x+${row.student_id})=3*(x-${row.slot})`, row.target_difficulty) };
}

function fail(row_id: string) {
  return { row_id, status: "error", code: "stack_invalid", reason: "fixture rejected", retryable: true };
}

function stubFetch(handler: (path: string, body: { rows: Spec[]; draft_rows: Spec[] }) => unknown) {
  const original = globalThis.fetch;
  globalThis.fetch = async (path, init) => Response.json(await handler(String(path), JSON.parse(String(init?.body))));
  return () => { globalThis.fetch = original; };
}

test("keeps failed regenerations and failed replacement packages while applying successful local edits", async () => {
  const snapshot = draft(["11", "12", "13", "14", "15"].map(student => draftRow(student)));
  const operations = [
    remove("11:1"), remove("12:1"), remove("15:1"),
    ...(["11", "12"].flatMap(student => ([1, 2, 3] as const).map(slot => generateEdit("add", student, slot)))),
    generateEdit("regenerate", "13"), generateEdit("regenerate", "14"),
  ];
  const calls: string[] = [];
  const restore = stubFetch((path, body) => {
    calls.push(path);
    if (path === REFINE) {
      expect(JSON.stringify(body)).not.toContain("preview");
      return patchFor(operations);
    }
    expect(path).toBe(GENERATE);
    expect(body.draft_rows.map(row => row.row_id)).not.toContain("15:1");
    return { rows: body.rows.map(row => ["11:2", "13:1"].includes(row.row_id) ? fail(row.row_id) : ready(row)) };
  });
  try {
    const result = await refineBatchDraft(snapshot, instruction, scope, () => snapshot.draft_revision);
    const current = applyBatchRefine(snapshot, result);
    expect(calls).toEqual([REFINE, GENERATE]);
    expect(current.rows.filter(row => row.spec.student_id === "11")).toEqual([snapshot.rows[0]]);
    expect(current.rows.filter(row => row.spec.student_id === "12").map(row => row.exercise?.difficulty_rank))
      .toEqual([3, 3, 3]);
    expect(current.rows.find(row => row.spec.row_id === "13:1")).toBe(snapshot.rows[2]);
    expect(current.rows.find(row => row.spec.row_id === "14:1")?.exercise?.difficulty_rank).toBe(3);
    expect(current.rows.some(row => row.spec.row_id === "15:1")).toBe(false);
    expect(result?.failures.map(row => row.code).sort()).toEqual([
      "replacement_incomplete", "replacement_incomplete", "stack_invalid", "stack_invalid",
    ]);
    expect(current.draft_revision).not.toBe(snapshot.draft_revision);
    expect(current.history).toEqual([{ scope, instruction, outcome: { regenerated: 1, added: 3, removed: 2, failed: 4 } }]);
  } finally {
    restore();
  }
});

test("drops stale responses at interpretation, generation and final apply", async () => {
  const snapshot = draft([draftRow("11")]);
  const operations = [generateEdit("regenerate", "11")];
  let revision = snapshot.draft_revision;
  let responseRevision = "obsolete";
  let changeOnGenerate = false;
  const generationCalls: string[] = [];
  const restore = stubFetch((path, body) => {
    if (path === REFINE) return patchFor(operations, responseRevision);
    generationCalls.push(path);
    if (changeOnGenerate) revision = "changed-during-generation";
    return { rows: body.rows.map(ready) };
  });
  try {
    expect(await refineBatchDraft(snapshot, instruction, scope, () => revision)).toBeNull();
    expect(generationCalls).toEqual([]);
    responseRevision = snapshot.draft_revision;
    changeOnGenerate = true;
    expect(await refineBatchDraft(snapshot, instruction, scope, () => revision)).toBeNull();
    expect(generationCalls).toEqual([GENERATE]);
    revision = snapshot.draft_revision;
    changeOnGenerate = false;
    const result = await refineBatchDraft(snapshot, instruction, scope, () => revision);
    const newer = { ...snapshot, draft_revision: "changed-before-apply" };
    expect(result).not.toBeNull();
    expect(applyBatchRefine(newer, result)).toBe(newer);
  } finally {
    restore();
  }
});

test("batches five students and forwards earlier accepted exercises to the next generation request", async () => {
  const students = ["11", "12", "13", "14", "15", "16", "17"];
  const snapshot = draft(students.map(student => draftRow(student)));
  const operations = students.flatMap(student => [
    remove(`${student}:1`), ...([1, 2, 3] as const).map(slot => generateEdit("add", student, slot)),
  ]);
  const counts: number[] = [];
  const restore = stubFetch((path, body) => {
    if (path === REFINE) return patchFor(operations);
    counts.push(body.rows.length);
    if (counts.length === 2) {
      expect(body.draft_rows).toHaveLength(17);
      expect(body.draft_rows).toContainEqual(expect.objectContaining({
        row_id: "11:3", equation_text: "2*(x+11)=3*(x-3)",
      }));
    }
    return { rows: body.rows.map(ready) };
  });
  try {
    const result = await refineBatchDraft(snapshot, instruction, scope, () => snapshot.draft_revision);
    expect(counts).toEqual([15, 6]);
    expect(result?.draft.rows).toHaveLength(21);
    expect(result?.draft.rows.every(row => row.exercise?.difficulty_rank === 3)).toBe(true);
    expect(result?.failures).toEqual([]);
  } finally {
    restore();
  }
});

test("a failed shrinking package cannot free capacity for a later add", async () => {
  const snapshot = draft([
    draftRow("11"), draftRow("11", 2),
    ...Array.from({ length: 98 }, (_, index) => draftRow(String(index + 20))),
  ]);
  const operations = [
    remove("11:1"), remove("11:2"), generateEdit("add", "11"),
    generateEdit("add", "20", 2), generateEdit("regenerate", "20"),
  ];
  let calls = 0;
  const restore = stubFetch((path, body) => {
    if (path === REFINE) return patchFor(operations);
    calls++;
    if (calls === 1) {
      expect(body.rows.map(row => row.row_id)).toEqual(["11:1"]);
      return { rows: [fail("11:1")] };
    }
    expect(body.rows.map(row => row.row_id)).toEqual(["20:1"]);
    return { rows: body.rows.map(ready) };
  });
  try {
    const result = await refineBatchDraft(snapshot, instruction, scope, () => snapshot.draft_revision);
    expect(calls).toBe(2);
    expect(result?.draft.rows).toHaveLength(100);
    expect(result?.draft.rows.find(row => row.spec.row_id === "20:1")?.exercise?.difficulty_rank).toBe(3);
    expect(result?.failures.map(row => row.code)).toEqual(["stack_invalid", "draft_limit"]);
  } finally {
    restore();
  }
});

test("the proxy forwards refine to the versioned backend", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    expect(new URL(String(input)).pathname).toBe(REFINE);
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("x-csrf-token")).toBe("fixture");
    return Response.json({ draft_revision: "revision-1" });
  };
  const previous = process.env.MATHCDT_API_URL;
  process.env.MATHCDT_API_URL = "http://127.0.0.1:8000";
  try {
    const response = await POST(new NextRequest(`http://127.0.0.1:3100${REFINE}`, {
      method: "POST", headers: { "x-csrf-token": "fixture" }, body: "{}",
    }), { params: Promise.resolve({ path: ["v1", "exercises", "ai-refine-batch"] }) });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ draft_revision: "revision-1" });
  } finally {
    globalThis.fetch = original;
    if (previous === undefined) delete process.env.MATHCDT_API_URL;
    else process.env.MATHCDT_API_URL = previous;
  }
});

test("batch generation permits two requests and releases capacity when either finishes", async () => {
  const rows = ["11", "12", "13"].map(student => draftRow(student));
  const { promise, resolve } = Promise.withResolvers<void>();
  let inFlight = 0;
  const restore = stubFetch(async (path, body) => {
    expect(path).toBe(GENERATE);
    inFlight++;
    if (body.rows[0].student_id === "11") await promise;
    return { rows: body.rows.map(ready) };
  });
  try {
    const blocked = generateBatchRows([rows[0].spec], rows);
    const second = generateBatchRows([rows[1].spec], rows);
    const rejected = await generateBatchRows([rows[2].spec], rows);
    expect(rejected[0]).toMatchObject({ status: "error", retryable: true });
    expect(inFlight).toBe(2);
    expect((await second)[0].status).toBe("ready");
    expect((await generateBatchRows([rows[2].spec], rows))[0].status).toBe("ready");
    resolve();
    expect((await blocked)[0].status).toBe("ready");
  } finally {
    resolve();
    restore();
  }
});
