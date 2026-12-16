import type { Page, Route } from "@playwright/test";
import type { AttemptResponse, ExerciseResponse, StepStatus, TutorExchange, PublishedTutorResponse } from "../../src/shared/learning/types";

export type ApiAttempt = AttemptResponse;
export type ApiExchange = TutorExchange;
export type ApiRequestRecord = { method: string; path: string; url: string; postData: Record<string, unknown>; headers: Record<string, string> };
export const VERIFICATION_TOKEN = `7.${"a".repeat(64)}`;
export const RESET_TOKEN = `7.1793926800.${"b".repeat(64)}`;
export const FIXTURE_PASSWORD = "password123";

export type ApiFixtureState = {
  authenticated: boolean;
  verified: boolean;
  user: { account_id: string; email: string; csrf_token: string };
  password: string;
  resetConsumed: boolean;
  exercises: ExerciseResponse[];
  attempts: Record<string, ApiAttempt>;
  attemptExercises: Record<string, string>;
  exchanges: Record<string, ApiExchange[]>;
  nextCheckOutcome?: StepStatus;
  nextTutorStatus?: ApiExchange["status"];
  publishPending: boolean;
  sessionStatus?: number;
};

const originalEquations = ["2(x+3)=10", "3x-5=7", "5x+2=2x+11", "x/2+1=4"];
const keys = ["linear-distribute", "linear-two-step", "linear-both-sides", "linear-fraction"];
const solutionPaths: Record<string, string[]> = {
  "1": ["2x+6=10", "2x=4", "x=2"],
  "2": ["3x=12", "x=4"],
  "3": ["3x+2=11", "3x=9", "x=3"],
  "4": ["x/2=3", "x=6"],
};
const normalize = (equation: string) => equation.toLowerCase().replace(/\s+/g, "").replace(/[−–]/g, "-").replace(/[×·]/g, "*").replace(/÷/g, "/").replace(/(\d)\*(?=x|\()/g, "$1");
const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value));

function initialAttempts(): Record<string, ApiAttempt> {
  return {
    "11": { id: "11", original_equation: originalEquations[0], state_version: "1", completed: false, steps: [{ id: "101", position: 1, revision_number: 1, equation_text: "2x+6=10" }], checks: [{ id: "201", step_id: "101", predecessor_step_id: null, outcome: "valid", feedback: "Phép biến đổi tương đương hợp lệ." }], current_path: { step_ids: ["101"], check_ids: ["201"] } },
    "12": { id: "12", original_equation: originalEquations[2], state_version: "3", completed: true, steps: solutionPaths["3"].map((equation_text, index) => ({ id: String(102 + index), position: index + 1, revision_number: 1, equation_text })), checks: solutionPaths["3"].map((_, index) => ({ id: String(202 + index), step_id: String(102 + index), predecessor_step_id: index ? String(101 + index) : null, outcome: "valid", feedback: "Phép biến đổi tương đương hợp lệ." })), current_path: { step_ids: ["102", "103", "104"], check_ids: ["202", "203", "204"] } },
  };
}

/** Browser-facing HTTP contract fixture; the curated arithmetic below is test data only. */
export async function installApi(page: Page, options: { authenticated?: boolean; verified?: boolean; emptyBank?: boolean; emptyAttempts?: boolean } = {}) {
  const state: ApiFixtureState = {
    authenticated: options.authenticated ?? true, verified: options.verified ?? true,
    user: { account_id: "7", email: "learner@example.com", csrf_token: "fixture-csrf-token" },
    password: FIXTURE_PASSWORD, resetConsumed: false,
    exercises: options.emptyBank ? [] : keys.map((exercise_key, index) => ({ id: String(index + 1), exercise_key, equation_text: originalEquations[index], has_attempt: index === 0 || index === 2, completed: index === 2 })),
    attempts: options.emptyAttempts || options.emptyBank ? {} : initialAttempts(),
    attemptExercises: options.emptyAttempts || options.emptyBank ? {} : { "11": "1", "12": "3" },
    exchanges: {}, publishPending: true,
  };
  const requests: ApiRequestRecord[] = [];
  const failures: { method: string; path: string | RegExp; status: number; body?: unknown; delayMs?: number }[] = [];
  const created = new Map<string, string>();
  const submissions = new Map<string, ApiAttempt>();
  const hiddenAttempts = new Map<string, { attempt: ApiAttempt; exerciseId: string; updatedAt: string }>();
  const attemptUpdatedAt: Record<string, string> = {
    "11": "2026-12-16T09:30:00.000Z",
    "12": "2026-12-15T14:00:00.000Z",
  };
  let nextAttempt = 13, nextStep = 500, nextCheck = 700, nextExchange = 900;

  function syncProgress() {
    for (const exercise of state.exercises) {
      const attempts = Object.values(state.attempts).filter(attempt => state.attemptExercises[attempt.id] === exercise.id);
      exercise.has_attempt = attempts.length > 0;
      exercise.completed = attempts.some(attempt => attempt.completed);
    }
  }

  function summaries() {
    return Object.values(state.attempts).sort((left, right) => Number(right.id) - Number(left.id)).map(attempt => {
      const exercise = state.exercises.find(item => item.id === state.attemptExercises[attempt.id]);
      return {
        id: attempt.id,
        exercise_id: state.attemptExercises[attempt.id],
        original_equation: attempt.original_equation,
        problem_kind: exercise?.problem_kind ?? "equation",
        assume_pos: exercise?.assume_pos ?? false,
        statement: exercise?.statement ?? null,
        state_version: attempt.state_version,
        completed: attempt.completed,
        updated_at: attemptUpdatedAt[attempt.id] ?? "2026-12-16T10:00:00.000Z",
      };
    });
  }

  function equationGroup(exerciseId: string, equation: string) {
    const value = normalize(equation);
    const original = state.exercises.find(exercise => exercise.id === exerciseId)?.equation_text ?? "";
    if ([original, ...(solutionPaths[exerciseId] ?? [])].some(item => normalize(item) === value)) return "correct";
    if (exerciseId === "1" && ["2x+3=10", "2x=7", "x=3.5"].some(item => normalize(item) === value)) return "incorrect-distribution";
    if (exerciseId === "2" && ["3x=2", "x=2/3"].some(item => normalize(item) === value)) return "incorrect-sign";
    return null;
  }

  function saveCheck(attempt: ApiAttempt, item: ApiAttempt["steps"][number], before: ApiAttempt["steps"][number] | null, override?: string) {
    const exerciseId = state.attemptExercises[attempt.id];
    const previousGroup = equationGroup(exerciseId, before?.equation_text ?? attempt.original_equation);
    const group = equationGroup(exerciseId, item.equation_text);
    const outcome = override || (!group || !previousGroup ? "unsupported" : group === previousGroup ? "valid" : "invalid");
    const feedback = outcome === "valid" ? "Phép biến đổi tương đương hợp lệ." : outcome === "unsupported" ? "Dạng nhập này chưa được hỗ trợ; không khẳng định phương trình sai." : outcome === "check_failed" ? "Chưa kiểm tra được bước này. Bạn có thể gửi lại để thử lại." : "Phép biến đổi chưa tương đương. Hãy kiểm tra lại phép tính trên hai vế.";
    const check = { id: String(nextCheck++), step_id: item.id, predecessor_step_id: before?.id ?? null, outcome, feedback };
    attempt.checks.push(check);
    return check;
  }

  function applyStep(attempt: ApiAttempt, body: Record<string, unknown>) {
    const exerciseId = state.attemptExercises[attempt.id];
    const position = Number(body.position);
    const active = attempt.current_path.step_ids.map(id => attempt.steps.find(step => step.id === id)!).filter(Boolean);
    const step = { id: String(nextStep++), position, revision_number: Math.max(0, ...attempt.steps.filter(item => item.position === position).map(item => item.revision_number)) + 1, equation_text: String(body.equation_text) };
    attempt.steps.push(step);
    const path = [...active.filter(item => item.position !== position), step].sort((left, right) => left.position - right.position);
    const outcomes: string[] = [];
    const checkIds = path.map((item, index) => {
      const before = index ? path[index - 1] : null;
      const check = saveCheck(attempt, item, before, item.id === step.id ? state.nextCheckOutcome : undefined);
      outcomes.push(check.outcome); return check.id;
    });
    state.nextCheckOutcome = undefined;
    attempt.current_path = { step_ids: path.map(item => item.id), check_ids: checkIds };
    attempt.state_version = String(BigInt(attempt.state_version) + BigInt(1));
    attempt.completed = outcomes.every(outcome => outcome === "valid") && normalize(path.at(-1)?.equation_text ?? "") === normalize(solutionPaths[exerciseId]?.at(-1) ?? "no-final-answer");
    for (const exchange of state.exchanges[attempt.id] ?? []) exchange.historical = exchange.attempt_state_version !== attempt.state_version;
    syncProgress();
    return attempt;
  }

  function publishedResponse(exchange: ApiExchange): PublishedTutorResponse {
    if (exchange.presentation === "example" && (exchange.help_level === "concept" || exchange.help_level === "hint")) return { kind: "answer", assistance_type: exchange.help_level, message: "Ví dụ tương tự: thực hiện cùng phép toán trên cả hai vế để tách ẩn.", worked_sequences: [{ target: "example", root: "3(x+2)=18", equations: ["x+2=6", "x=4"] }] };
    const attempt = state.attempts[exchange.attempt_id];
    const selected = attempt.steps.find(step => step.id === exchange.selected_step_id)?.equation_text ?? attempt.original_equation;
    const path = solutionPaths[state.attemptExercises[attempt.id]] ?? [];
    const index = path.findIndex(equation => normalize(equation) === normalize(selected));
    const equations = exchange.help_level === "full_solution" ? path : exchange.help_level === "worked_step" ? path.slice(index + 1, index + 2) : [];
    return { kind: "answer", assistance_type: exchange.help_level, message: equations.length ? "Thực hiện cùng một phép biến đổi trên cả hai vế của phương trình." : "Hãy kiểm tra phép biến đổi trên cả hai vế và chú ý các số hạng chứa ẩn.", worked_sequences: equations.length ? [{ target: "current", root: exchange.help_level === "full_solution" ? attempt.original_equation : selected, equations }] : [] };
  }

  function publish(exchange: ApiExchange) {
    exchange.status = "published";
    exchange.published_response = publishedResponse(exchange);
    exchange.published_assistance = exchange.help_level;
    exchange.failure_code = null;
    exchange.finished_at = "2026-11-06T00:00:02.000Z";
    exchange.published_at = exchange.finished_at;
    return exchange;
  }

  async function respond(route: Route, status: number, body?: unknown, headers?: Record<string, string>) {
    await route.fulfill({ status, headers: { "Cache-Control": "no-store", ...headers }, ...(status === 204 ? {} : { contentType: "application/json", body: JSON.stringify(body ?? { detail: "Lỗi dịch vụ kiểm thử." }) }) });
  }

  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const method = request.method();
    let body: Record<string, unknown> = {};
    try { body = request.postDataJSON() ?? {}; } catch { /* GET requests have no JSON body. */ }
    const record = { method, path, url: request.url(), postData: body, headers: request.headers() };
    requests.push(record);
    const forcedIndex = failures.findIndex(failure => failure.method === method && (typeof failure.path === "string" ? failure.path.replace(/^\/api\/v1/, "") === path : failure.path.test(path)));
    if (forcedIndex >= 0) {
      const forced = failures.splice(forcedIndex, 1)[0];
      if (forced.delayMs) await new Promise(resolve => setTimeout(resolve, forced.delayMs));
      const tutorMatch = /^\/practice\/attempts\/(\d+)\/tutoring\/exchanges$/.exec(path);
      if (method === "POST" && tutorMatch && forced.status >= 200 && forced.status < 300 && forced.body && typeof forced.body === "object" && "exchange_id" in forced.body) {
        const exchange = copy(forced.body as ApiExchange);
        state.exchanges[tutorMatch[1]] = [...(state.exchanges[tutorMatch[1]] ?? []), exchange];
      }
      await respond(route, forced.status, forced.body); return;
    }

    if (path === "/auth/me" && method === "GET") { if (state.sessionStatus) { await respond(route, state.sessionStatus, { detail: "Session service unavailable" }); return; } await respond(route, state.authenticated ? 200 : 401, state.authenticated ? state.user : { detail: "Authentication required" }); return; }
    if (path === "/auth/login" && method === "POST") {
      if (String(body.email).trim().toLowerCase() !== state.user.email.toLowerCase() || body.password !== state.password) { await respond(route, 401, { detail: "Email hoặc mật khẩu không đúng." }); return; }
      if (!state.verified) { await respond(route, 403, { detail: "Email chưa được xác thực. Liên kết xác thực mới đã được gửi." }); return; }
      state.authenticated = true; await respond(route, 200, { csrf_token: state.user.csrf_token }, { "Set-Cookie": "mathcdt_session=fixture-session; HttpOnly; SameSite=Lax; Path=/" }); return;
    }
    if (path === "/auth/register" && method === "POST") {
      state.user.email = String(body.email); state.password = String(body.password); state.verified = false;
      await respond(route, 202, { detail: "Nếu email hợp lệ và chưa được đăng ký, hãy kiểm tra hộp thư để xác thực tài khoản." }); return;
    }
    if (path === "/auth/verify" && method === "GET") {
      if (url.searchParams.get("token") !== VERIFICATION_TOKEN) { await respond(route, 400, { detail: "Liên kết không hợp lệ hoặc đã hết hạn." }); return; }
      state.verified = true; await respond(route, 200, { detail: "Email đã được xác thực. Hãy đăng nhập." }); return;
    }
    if (path === "/auth/forgot" && method === "POST") { state.resetConsumed = false; await respond(route, 202, { detail: "Nếu email đã được xác thực, hướng dẫn đặt lại mật khẩu sẽ được gửi tới hộp thư." }); return; }
    if (path === "/auth/reset" && method === "POST") {
      if (body.token !== RESET_TOKEN || state.resetConsumed) { await respond(route, 400, { detail: "Liên kết không hợp lệ hoặc đã hết hạn." }); return; }
      state.password = String(body.new_password); state.resetConsumed = true; state.authenticated = false; await respond(route, 204); return;
    }
    if (!state.authenticated) { await respond(route, 401, { detail: "Authentication required" }); return; }
    if (method !== "GET" && record.headers["x-csrf-token"] !== state.user.csrf_token) { await respond(route, 403, { detail: "Verified session required" }); return; }
    if (path === "/auth/logout" && method === "POST") { state.authenticated = false; await respond(route, 204, undefined, { "Set-Cookie": "mathcdt_session=; HttpOnly; Max-Age=0; SameSite=Lax; Path=/" }); return; }
    syncProgress();
    if (path === "/exercises" && method === "GET") { await respond(route, 200, state.exercises); return; }
    if (path === "/attempts" && method === "GET") { await respond(route, 200, summaries()); return; }
    if (path === "/recommendations" && method === "GET") {
      const recommended = ["2", "1", "3", "4"].map(id => state.exercises.find(exercise => exercise.id === id && !exercise.has_attempt)).find(Boolean) ?? state.exercises.find(exercise => !exercise.has_attempt);
      await respond(route, 200, { exercise: recommended ? { id: recommended.id, exercise_key: recommended.exercise_key, equation_text: recommended.equation_text } : null, reason_code: recommended ? "not_attempted" : state.exercises.length ? "all_attempted" : "empty_bank", explanation: recommended ? "Theo thứ tự luyện tập đã thiết lập, đây là bài tiếp theo bạn chưa bắt đầu." : state.exercises.length ? "Bạn đã bắt đầu tất cả bài hiện có. Bạn có thể mở danh sách để tiếp tục hoặc luyện lại." : "Hiện chưa có bài tập khả dụng để đề xuất." }); return;
    }
    if (path === "/attempts" && method === "POST") {
      const exercise = state.exercises.find(item => item.id === body.exercise_id);
      if (!exercise) { await respond(route, 404, { detail: "Practice resource not found" }); return; }
      const existing = created.get(String(body.client_attempt_key));
      if (existing) { await respond(route, 201, state.attempts[existing]); return; }
      const id = String(nextAttempt++);
      const attempt: ApiAttempt = { id, original_equation: exercise.equation_text, state_version: "0", completed: false, steps: [], checks: [], current_path: { step_ids: [], check_ids: [] } };
      state.attempts[id] = attempt; state.attemptExercises[id] = exercise.id; attemptUpdatedAt[id] = new Date().toISOString(); created.set(String(body.client_attempt_key), id); syncProgress();
      await respond(route, 201, attempt); return;
    }
    const restoreMatch = /^\/attempts\/(\d+)\/restore$/.exec(path);
    if (restoreMatch && method === "POST") {
      const hidden = hiddenAttempts.get(restoreMatch[1]);
      if (!hidden) { await respond(route, 404, { detail: "Practice resource not found" }); return; }
      state.attempts[restoreMatch[1]] = hidden.attempt;
      state.attemptExercises[restoreMatch[1]] = hidden.exerciseId;
      attemptUpdatedAt[restoreMatch[1]] = hidden.updatedAt;
      hiddenAttempts.delete(restoreMatch[1]);
      syncProgress();
      const summary = summaries().find(item => item.id === restoreMatch[1]);
      await respond(route, 200, summary); return;
    }
    const retryMatch = /^\/attempts\/(\d+)\/steps\/(\d+)\/retry-check$/.exec(path);
    if (retryMatch && method === "POST") {
      const attempt = state.attempts[retryMatch[1]];
      if (!attempt) { await respond(route, 404, { detail: "Practice resource not found" }); return; }
      const index = attempt.current_path.step_ids.indexOf(retryMatch[2]);
      const step = attempt.steps.find(item => item.id === retryMatch[2]);
      const existing = attempt.checks.find(check => check.id === attempt.current_path.check_ids[index]);
      if (body.expected_state_version !== attempt.state_version || !step || existing?.outcome !== "check_failed") {
        await respond(route, 409, { detail: "failed check is no longer current" }); return;
      }
      const predecessor = attempt.steps.find(item => item.id === existing.predecessor_step_id) ?? null;
      const check = saveCheck(attempt, step, predecessor, state.nextCheckOutcome);
      state.nextCheckOutcome = undefined;
      attempt.current_path.check_ids[index] = check.id;
      attempt.state_version = String(BigInt(attempt.state_version) + 1n);
      await respond(route, 200, attempt); return;
    }
    const attemptMatch = /^\/attempts\/(\d+)(\/steps(?:\/remove-last)?)?$/.exec(path);
    if (attemptMatch) {
      const attempt = state.attempts[attemptMatch[1]];
      if (!attempt) { await respond(route, 404, { detail: "Practice resource not found" }); return; }
      if (method === "GET" && !attemptMatch[2]) { await respond(route, 200, attempt); return; }
      if (method === "DELETE" && !attemptMatch[2]) {
        if ((state.exchanges[attempt.id] ?? []).some(exchange => exchange.status === "pending")) { await respond(route, 409, { detail: "a tutoring request is still pending" }); return; }
        hiddenAttempts.set(attempt.id, {
          attempt: copy(attempt),
          exerciseId: state.attemptExercises[attempt.id],
          updatedAt: attemptUpdatedAt[attempt.id] ?? "2026-12-16T10:00:00.000Z",
        });
        delete state.attempts[attempt.id]; delete state.attemptExercises[attempt.id]; syncProgress();
        await respond(route, 204); return;
      }
      if (method === "POST" && attemptMatch[2] === "/steps/remove-last") {
        const key = `${attempt.id}:${body.client_submission_key}`;
        if (submissions.has(key)) { await respond(route, 200, submissions.get(key)); return; }
        if (body.expected_state_version !== attempt.state_version) { await respond(route, 409, { detail: "attempt state version is stale" }); return; }
        const last = attempt.steps.find(step => step.id === attempt.current_path.step_ids.at(-1));
        if (!last) { await respond(route, 409, { detail: "there is no step to remove" }); return; }
        const revision = Math.max(...attempt.steps.filter(step => step.position === last.position).map(step => step.revision_number)) + 1;
        attempt.steps.push({ id: String(nextStep++), position: last.position, revision_number: revision, equation_text: last.equation_text, removed: true });
        attempt.current_path = { step_ids: attempt.current_path.step_ids.slice(0, -1), check_ids: attempt.current_path.check_ids.slice(0, -1) };
        attempt.state_version = String(BigInt(attempt.state_version) + BigInt(1));
        const tail = attempt.steps.find(step => step.id === attempt.current_path.step_ids.at(-1));
        attempt.completed = Boolean(tail) && attempt.current_path.check_ids.every(id => attempt.checks.find(check => check.id === id)?.outcome === "valid") && normalize(tail?.equation_text ?? "") === normalize(solutionPaths[state.attemptExercises[attempt.id]]?.at(-1) ?? "no-final-answer");
        for (const exchange of state.exchanges[attempt.id] ?? []) exchange.historical = exchange.attempt_state_version !== attempt.state_version;
        syncProgress(); submissions.set(key, copy(attempt));
        await respond(route, 200, attempt); return;
      }
      if (method === "POST" && attemptMatch[2] === "/steps") {
        const key = `${attempt.id}:${body.client_submission_key}`;
        if (submissions.has(key)) { await respond(route, 201, submissions.get(key)); return; }
        if (body.expected_state_version !== attempt.state_version) { await respond(route, 409, { detail: "Attempt state version conflict" }); return; }
        const result = applyStep(attempt, body); submissions.set(key, copy(result)); await respond(route, 201, result); return;
      }
    }
    const tutorMatch = /^\/practice\/attempts\/(\d+)\/tutoring\/exchanges(?:\/(\d+))?$/.exec(path);
    if (tutorMatch) {
      const attempt = state.attempts[tutorMatch[1]];
      if (!attempt) { await respond(route, 404, { detail: "Practice resource not found" }); return; }
      const exchanges = state.exchanges[attempt.id] ?? (state.exchanges[attempt.id] = []);
      if (method === "GET" && tutorMatch[2]) {
        const exchange = exchanges.find(item => item.exchange_id === tutorMatch[2]);
        if (!exchange) { await respond(route, 404, { detail: "Không tìm thấy dữ liệu gia sư." }); return; }
        if (exchange.status === "pending" && state.publishPending) publish(exchange);
        await respond(route, 200, exchange); return;
      }
      if (method === "GET") { await respond(route, 200, { attempt_id: attempt.id, has_published_tutoring: exchanges.some(exchange => exchange.status === "published" && exchange.published_assistance !== "clarification"), completed_without_tutoring: attempt.completed && !exchanges.some(exchange => exchange.status === "published" && exchange.published_assistance !== "clarification"), exchanges }); return; }
      if (method === "POST") {
        const existing = exchanges.find(exchange => exchange.client_request_key === body.client_request_key);
        if (existing) { await respond(route, existing.status === "pending" ? 202 : 200, existing); return; }
        if (body.expected_state_version !== attempt.state_version) { await respond(route, 409, { detail: { code: "tutoring_conflict", message: "Yêu cầu xung đột với trạng thái đã lưu." } }); return; }
        const selectedId = body.selected_step_id == null ? null : String(body.selected_step_id);
        const checkIndex = selectedId ? attempt.current_path.step_ids.indexOf(selectedId) : -1;
        const exchange: ApiExchange = { exchange_id: String(nextExchange++), attempt_id: attempt.id, client_request_key: String(body.client_request_key), selected_step_id: selectedId, check_id: checkIndex < 0 ? null : attempt.current_path.check_ids[checkIndex], parent_exchange_id: body.parent_exchange_id == null ? null : String(body.parent_exchange_id), attempt_state_version: attempt.state_version, question: String(body.question), reasoning: body.reasoning == null ? null : String(body.reasoning), help_level: body.help_level as ApiExchange["help_level"], presentation: (body.presentation ?? "standard") as ApiExchange["presentation"], status: state.nextTutorStatus ?? "published", historical: false, published_response: null, published_assistance: null, failure_code: null, created_at: "2026-11-06T00:00:00.000Z", expires_at: "2026-11-06T00:02:00.000Z", finished_at: null, published_at: null };
        state.nextTutorStatus = undefined;
        if (exchange.status === "published") publish(exchange);
        else if (exchange.status !== "pending") exchange.failure_code = "provider_unavailable";
        exchanges.push(exchange); await respond(route, exchange.status === "pending" ? 202 : 201, exchange); return;
      }
    }
    await respond(route, 404, { detail: `Unimplemented fixture route: ${method} ${path}` });
  });

  return {
    state, requests, verificationToken: VERIFICATION_TOKEN, resetToken: RESET_TOKEN,
    failNext(method: string, path: string | RegExp, status: number, body?: unknown, options?: { delayMs?: number }) { failures.push({ method: method.toUpperCase(), path, status, body, ...options }); },
    expire() { state.authenticated = false; },
    login() { state.authenticated = true; },
  };
}
