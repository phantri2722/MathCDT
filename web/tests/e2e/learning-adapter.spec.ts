import { test, expect } from "@playwright/test";
import {
  adaptAttempt,
  adaptExercise,
  adaptSummary,
  canonicalizeEquationInput,
  exerciseCoverGroup,
  formatDifficultyRank,
  formatRelativeTimeVi,
  resolveExerciseTitle,
  STEP_STATUS_LABELS,
} from "../../src/shared/learning/adapter";
import { mathliveToMaxima, maximaToTex } from "../../src/shared/math/maxima";
import type { AttemptResponse, CheckResponse } from "../../src/shared/learning/types";

const exerciseId = "9223372036854775806";
const attemptId = "9007199254740993";

function savedAttempt(): AttemptResponse {
  return {
    id: attemptId,
    original_equation: "2(x+3)=10",
    state_version: "9007199254740995",
    completed: true,
    // Deliberately out of order: display order comes from current_path, not this array.
    steps: [
      { id: "102", position: 2, revision_number: 1, equation_text: "2x=4" },
      { id: "101", position: 1, revision_number: 1, equation_text: "2x+3=10" },
      { id: "104", position: 3, revision_number: 1, equation_text: "x=2" },
      { id: "103", position: 1, revision_number: 2, equation_text: "2x+6=10" },
    ],
    checks: [
      { id: "1004", step_id: "102", predecessor_step_id: "103", outcome: "valid", feedback: "Current predecessor checked." },
      { id: "1001", step_id: "101", predecessor_step_id: null, outcome: "invalid", feedback: "The earlier revision was invalid." },
      { id: "1005", step_id: "104", predecessor_step_id: "102", outcome: "valid", feedback: "Final transition checked." },
      { id: "1002", step_id: "102", predecessor_step_id: "101", outcome: "invalid", feedback: "Old predecessor checked." },
      { id: "1003", step_id: "103", predecessor_step_id: null, outcome: "valid", feedback: "Corrected revision checked." },
    ],
    current_path: { step_ids: ["103", "102", "104"], check_ids: ["1003", "1004", "1005"] },
  };
}

test("current revisions and checks follow server path IDs without discarding history", () => {
  const response = savedAttempt();
  const original = JSON.stringify(response);
  const attempt = adaptAttempt(response, exerciseId);
  expect(attempt.steps.map(step => step.id)).toEqual(["103", "102", "104"]);
  expect(attempt.steps.map(step => step.equation)).toEqual(["2x+6=10", "2x=4", "x=2"]);
  expect(attempt.steps.map(step => step.checkId)).toEqual(["1003", "1004", "1005"]);
  expect(attempt.steps.every(step => step.status === "valid")).toBe(true);
  expect(attempt.steps[0].revisions.map(revision => [revision.id, revision.status, revision.feedback])).toEqual([
    ["101", "invalid", "The earlier revision was invalid."],
    ["103", "valid", "Corrected revision checked."],
  ]);
  expect(attempt.steps[1].checks).toHaveLength(2);
  expect(attempt.allRevisions).toHaveLength(4);
  expect(attempt.allChecks).toHaveLength(5);
  expect(JSON.stringify(response)).toBe(original);
});

test("a check for an obsolete predecessor cannot become current feedback", () => {
  const response = savedAttempt();
  response.current_path.check_ids[1] = "1002";
  response.checks.find(check => check.id === "1002")!.outcome = "valid";
  const step = adaptAttempt(response, exerciseId).steps[1];
  expect(step.status).toBe("outdated");
  expect(step.checkId).toBeNull();
  expect(step.predecessorStepId).toBe("103");
  expect(step.feedback).not.toContain("Old predecessor checked.");
  expect(step.checks.some(check => check.id === "1002" && check.predecessor_step_id === "101")).toBe(true);
});

test("a check bound to another revision cannot validate the visible step", () => {
  const response = savedAttempt();
  response.current_path.check_ids[0] = "1001";
  response.checks.find(check => check.id === "1001")!.outcome = "valid";
  const first = adaptAttempt(response, exerciseId).steps[0];
  expect(first.id).toBe("103");
  expect(first.status).toBe("outdated");
  expect(first.checkId).toBeNull();
  expect(first.revisions[0].checkId).toBe("1001");
});

test("missing explicit current checks stay outdated even when other valid checks exist", () => {
  for (const checkId of [null, "999999999999999999"] as const) {
    const response = savedAttempt();
    response.current_path.check_ids[1] = checkId;
    const second = adaptAttempt(response, exerciseId).steps[1];
    expect(second.status).toBe("outdated");
    expect(second.checkId).toBeNull();
    expect(second.checks.some(check => check.outcome === "valid")).toBe(true);
  }
});

test("unsupported, checker failure, and invalid feedback remain distinct server outcomes", () => {
  for (const outcome of ["unsupported", "check_failed", "invalid"] as const) {
    const response = savedAttempt();
    response.completed = false;
    Object.assign(response.checks.find(check => check.id === "1004")!, { outcome, feedback: `${outcome} server feedback` });
    const attempt = adaptAttempt(response, exerciseId);
    expect(attempt.steps[1].status).toBe(outcome);
    expect(attempt.steps[1].feedback).toBe(`${outcome} server feedback`);
    expect(attempt.steps[1].checkId).toBe("1004");
    expect(attempt.completed).toBe(false);
  }
  const response = savedAttempt();
  response.checks.find(check => check.id === "1004")!.outcome = "unrecognized_future_outcome";
  expect(adaptAttempt(response, exerciseId).steps[1].status).toBe("outdated");
});

test("revision history chooses its latest check using exact decimal BIGINT ordering", () => {
  const response = savedAttempt();
  const checks: CheckResponse[] = [
    { id: "9007199254740993", step_id: "101", predecessor_step_id: null, outcome: "unsupported", feedback: "Earlier check." },
    { id: "9007199254740994", step_id: "101", predecessor_step_id: null, outcome: "invalid", feedback: "Later check." },
  ];
  response.checks.push(...checks.reverse());
  const attempt = adaptAttempt(response, exerciseId);
  expect(attempt.id).toBe(attemptId);
  expect(attempt.exerciseId).toBe(exerciseId);
  expect(attempt.stateVersion).toBe("9007199254740995");
  const earlierRevision = attempt.steps[0].revisions[0];
  expect(earlierRevision.checkId).toBe("9007199254740994");
  expect(earlierRevision.feedback).toBe("Later check.");
  expect(earlierRevision.checks).toHaveLength(3);
  const summary = adaptSummary({ id: attemptId, exercise_id: exerciseId, original_equation: "2(x+3)=10", state_version: "9007199254740995", completed: false });
  expect(summary.id).toBe(attemptId);
  expect(summary.exerciseId).toBe(exerciseId);
  expect(summary.stateVersion).toBe("9007199254740995");
});

test("an incomplete or noncontiguous server path is rejected instead of guessed", () => {
  const mismatched = savedAttempt();
  mismatched.current_path.check_ids.pop();
  expect(() => adaptAttempt(mismatched, exerciseId)).toThrow();
  const missingStep = savedAttempt();
  missingStep.current_path.step_ids[1] = "999";
  expect(() => adaptAttempt(missingStep, exerciseId)).toThrow();
  const wrongOrder = savedAttempt();
  wrongOrder.current_path.step_ids = ["102", "103", "104"];
  expect(() => adaptAttempt(wrongOrder, exerciseId)).toThrow();
});

test("exercise metadata uses the reviewed server equation and supports unknown bank keys", () => {
  const summaries = [{ id: attemptId, exercise_id: exerciseId, original_equation: "2(x+3)=10", state_version: "0", completed: false }];
  const known = adaptExercise({ id: exerciseId, exercise_key: "linear-distribute", equation_text: "2(x+3)=12", has_attempt: true, completed: false }, summaries);
  expect(known.equation).toBe("2(x+3)=12");
  expect(known.kind).toBe("Giải phương trình");
  expect(known.title).toBe("Phương trình có dấu ngoặc");
  expect(known.status).toBe("in_progress");
  expect(known.openAttemptId).toBe(attemptId);
  expect(known.completedAttemptId).toBeUndefined();
  const unknown = adaptExercise({ id: exerciseId, exercise_key: "constructor", equation_text: "7x=21", has_attempt: false, completed: false });
  expect(unknown.title).toContain("constructor");
  expect(unknown.equation).toBe("7x=21");
  expect(unknown.status).toBe("not_started");
  expect(unknown.openAttemptId).toBeUndefined();
  expect(unknown.completedAttemptId).toBeUndefined();
  const multiple = adaptExercise({ id: exerciseId, exercise_key: "linear-distribute", equation_text: "2(x+3)=12", has_attempt: true, completed: false }, [
    { id: "30", exercise_id: exerciseId, original_equation: "2(x+3)=10", state_version: "0", completed: false },
    { id: "20", exercise_id: exerciseId, original_equation: "2(x+3)=10", state_version: "0", completed: true },
  ]);
  expect(multiple.openAttemptId).toBe("30");
  expect(multiple.completedAttemptId).toBe("20");
  expect(resolveExerciseTitle("linear-distribute")).toBe("Phương trình có dấu ngoặc");
  expect(resolveExerciseTitle("adaptive-quadratic-equation-3")).toBe("Luyện tập: Phương trình bậc hai #3");
  expect(resolveExerciseTitle("custom-equation-abcd1234", "equation")).toBe("Bài tập tự tạo · Giải phương trình");
  expect(resolveExerciseTitle("custom-prime_factor-00ff1122", "prime_factor")).toBe("Bài tập tự tạo · Phân tích thừa số nguyên tố");
  expect(resolveExerciseTitle("constructor")).toBe("Bài tập constructor");
});

test("equation input accepts capital X without lowercasing other identifiers or rewriting mathematics", () => {
  expect(canonicalizeEquationInput("  2(X + 3) = 10  ")).toBe("2(x + 3) = 10");
  expect(canonicalizeEquationInput("X / 2 + 1 = 4")).toBe("x / 2 + 1 = 4");
  expect(canonicalizeEquationInput("2*X = 4")).toBe("2*x = 4");
  expect(canonicalizeEquationInput("Y + X = 2")).toBe("Y + x = 2");
  expect(canonicalizeEquationInput("x² − 2 = 0")).toBe("x² − 2 = 0");
  // Server response content is not input: the adapter preserves the exact committed text.
  const response = savedAttempt();
  response.steps.find(step => step.id === "103")!.equation_text = "2X+6=10";
  expect(adaptAttempt(response, exerciseId).steps[0].equation).toBe("2X+6=10");
});

test("maxima helpers render pi and factorials, strip quoted MathLive functions, and unify step labels", () => {
  expect(maximaToTex("S = pi*5^2")).toContain("\\pi");
  expect(maximaToTex("5!")).toBe("5!");
  expect(mathliveToMaxima('"logbase"(x, 2)')).toBe("logbase(x, 2)");
  expect(mathliveToMaxima('"union"({1}, {2})')).toBe("union({1}, {2})");
  expect(STEP_STATUS_LABELS.invalid).toBe("Chưa tương đương");
  expect(STEP_STATUS_LABELS.unsupported).toBe("Chưa hỗ trợ");
  expect(formatDifficultyRank(1)).toBe("Rất cơ bản");
  expect(formatDifficultyRank(5)).toBe("Nâng cao");
  expect(formatDifficultyRank(null)).toBeNull();
  expect(exerciseCoverGroup("equation")).toBe("algebra");
  expect(exerciseCoverGroup("integral")).toBe("calculus");
  expect(exerciseCoverGroup("prime_factor")).toBe("arithmetic");
});

test("adaptSummary maps updatedAt and formatRelativeTimeVi handles relative ranges and hydration fallback", () => {
  const summary = adaptSummary({
    id: "11",
    exercise_id: "1",
    original_equation: "2*(x+3)=10",
    state_version: "1",
    completed: false,
    updated_at: "2026-12-16T09:30:00.000Z",
  });
  expect(summary.updatedAt).toBe("2026-12-16T09:30:00.000Z");

  const base = Date.parse("2026-12-16T10:00:00.000Z");
  expect(formatRelativeTimeVi(null, base)).toBeNull();
  expect(formatRelativeTimeVi("not-a-date", base)).toBeNull();
  expect(formatRelativeTimeVi("2026-12-16T09:59:45.000Z", base)?.label).toBe("Vừa xong");
  expect(formatRelativeTimeVi("2026-12-16T09:45:00.000Z", base)?.label).toBe("15 phút trước");
  expect(formatRelativeTimeVi("2026-12-16T08:00:00.000Z", base)?.label).toBe("2 giờ trước");
  expect(formatRelativeTimeVi("2026-12-14T10:00:00.000Z", base)?.label).toBe("2 ngày trước");

  const ssrFallback = formatRelativeTimeVi("2026-12-16T09:45:00.000Z", null);
  expect(ssrFallback).not.toBeNull();
  expect(ssrFallback?.label).toBe(ssrFallback?.title);
});
