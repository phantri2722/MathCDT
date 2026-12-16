"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiError, apiRequest } from "@/shared/api/client";
import { useAuth } from "@/features/accounts/auth-context";
import { adaptAssignment, adaptAttempt, adaptExercise, adaptSummary, canonicalizeEquationInput } from "./adapter";
import type { AIClassifyExerciseResponse, AIGenerateExerciseResponse, Assignment, AssignmentResponse, Attempt, AttemptResponse, AttemptSummary, AttemptSummaryResponse, ExerciseResponse, ExerciseVisibility, ExerciseWithProgress, ProblemKind, RecommendationResponse, StackPreview, TutorExchange, TutorHistory, TutorRequestInput } from "./types";

interface LearningContextValue {
  exercises: ExerciseWithProgress[];
  assignments: Assignment[];
  assignmentsError: string | null;
  attemptSummaries: AttemptSummary[];
  recommendation: RecommendationResponse | null;
  recommendationError: string | null;
  ready: boolean;
  loading: boolean;
  error: string | null;
  reload: () => Promise<void>;
  attempts: Record<string, Attempt>;
  getAttempt: (attemptId: string) => Attempt | undefined;
  loadAttempt: (attemptId: string) => Promise<Attempt>;
  createAttempt: (exerciseId: string) => Promise<Attempt>;
  submitStep: (attemptId: string, equation: string, position?: number) => Promise<Attempt>;
  retryCheck: (attemptId: string, stepId: string) => Promise<Attempt>;
  removeLastStep: (attemptId: string) => Promise<Attempt>;
  hideAttempt: (attemptId: string) => Promise<void>;
  restoreAttempt: (attemptId: string) => Promise<void>;
  createExercise: (input: { exerciseKey?: string; equationText: string; problemKind?: ProblemKind; assumePos?: boolean; statement?: string | null; visibility?: ExerciseVisibility; difficultyRank?: number | null; primarySkillKey?: string | null }) => Promise<ExerciseResponse>;
  updateExercise: (exerciseId: string, input: { equationText: string; problemKind?: ProblemKind; assumePos?: boolean; statement?: string | null; visibility?: ExerciseVisibility; difficultyRank?: number | null; primarySkillKey?: string | null }) => Promise<ExerciseResponse>;
  deleteExercise: (exerciseId: string) => Promise<void>;
  previewExercise: (input: { equationText: string; problemKind?: ProblemKind; assumePos?: boolean }) => Promise<StackPreview>;
  aiGenerateExercise: (prompt: string) => Promise<AIGenerateExerciseResponse>;
  aiClassifyExercise: (input: { equationText: string; statement?: string | null }) => Promise<AIClassifyExerciseResponse>;
  tutorHistories: Record<string, TutorHistory>;
  tutorErrors: Record<string, string>;
  loadTutorHistory: (attemptId: string) => Promise<TutorHistory>;
  askTutor: (attemptId: string, input: TutorRequestInput, signal?: AbortSignal) => Promise<TutorExchange>;
  refreshExchange: (attemptId: string, exchangeId: string) => Promise<TutorExchange>;
}
const LearningContext = createContext<LearningContextValue | null>(null);
type RetainedRequest = { signature: string; key: string; body: Record<string, unknown>; exchangeId?: string };

function message(error: unknown) {
  return error instanceof Error ? error.message : "Chưa thể kết nối với máy chủ. Vui lòng thử lại.";
}
function identifier(value: string) {
  if (!/^[1-9][0-9]{0,18}$/.test(value)) throw new ApiError(422, "Mã bài tập hoặc bài làm không hợp lệ.");
  return encodeURIComponent(value);
}
function versionCompare(left: string, right: string) {
  return left.length === right.length ? left.localeCompare(right) : left.length - right.length;
}
function toSummaryResponse(summary: AttemptSummary): AttemptSummaryResponse {
  return {
    id: summary.id,
    exercise_id: summary.exerciseId,
    original_equation: summary.originalEquation,
    problem_kind: summary.problemKind,
    assume_pos: summary.assumePos,
    statement: summary.statement,
    state_version: summary.stateVersion,
    completed: summary.completed,
    updated_at: summary.updatedAt,
  };
}
function retained(map: Map<string, RetainedRequest>, slot: string, payload: Record<string, unknown>, keyField: string): RetainedRequest {
  const signature = JSON.stringify(payload);
  const previous = map.get(slot);
  if (previous?.signature === signature) return previous;
  const key = crypto.randomUUID();
  const entry = { signature, key, body: { ...payload, [keyField]: key } };
  map.set(slot, entry);
  return entry;
}
function failureExchangeId(error: unknown): string | null {
  if (!(error instanceof ApiError) || !error.detail || typeof error.detail !== "object") return null;
  const detail = error.detail as Record<string, unknown>;
  const inner = typeof detail.detail === "object" && detail.detail !== null ? detail.detail as Record<string, unknown> : detail;
  return typeof inner.exchange_id === "string" && /^[1-9][0-9]*$/.test(inner.exchange_id) ? inner.exchange_id : null;
}

/** Account-scoped server state. No authored checks, mock replies, or local private-data store. */
export function LearningProvider({ children }: { children: ReactNode }) {
  const { user, status: authStatus } = useAuth();
  const accountId = user?.accountId ?? null;
  const [exercises, setExercises] = useState<ExerciseWithProgress[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [assignmentsError, setAssignmentsError] = useState<string | null>(null);
  const [attemptSummaries, setAttemptSummaries] = useState<AttemptSummary[]>([]);
  const [recommendation, setRecommendation] = useState<RecommendationResponse | null>(null);
  const [recommendationError, setRecommendationError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempts, setAttempts] = useState<Record<string, Attempt>>({});
  const [tutorHistories, setTutorHistories] = useState<Record<string, TutorHistory>>({});
  const [tutorErrors, setTutorErrors] = useState<Record<string, string>>({});
  const generation = useRef(0);
  const owner = useRef(accountId);
  const cacheOwner = useRef<string | null>(null);
  const authenticated = useRef(authStatus === "authenticated");
  owner.current = accountId;
  authenticated.current = authStatus === "authenticated";
  const attemptsRef = useRef<Record<string, Attempt>>({});
  const summariesRef = useRef<AttemptSummary[]>([]);
  const rawExercises = useRef<ExerciseResponse[]>([]);
  const historiesRef = useRef<Record<string, TutorHistory>>({});
  const createRequests = useRef(new Map<string, RetainedRequest>());
  const stepRequests = useRef(new Map<string, RetainedRequest>());
  const tutorRequests = useRef(new Map<string, RetainedRequest>());
  const createInFlight = useRef(new Map<string, Promise<Attempt>>());
  const attemptInFlight = useRef(new Map<string, Promise<Attempt>>());
  const historyInFlight = useRef(new Map<string, Promise<TutorHistory>>());
  const historyReadVersions = useRef(new Map<string, number>());
  const activeSubmissions = useRef(new Map<string, string>());
  const attemptReadVersions = useRef(new Map<string, number>());
  const activeTutorRequests = useRef(new Map<string, string>());
  const listVersion = useRef(0);
  const recommendationVersion = useRef(0);
  const controllers = useRef(new Set<AbortController>());

  const current = useCallback((startedGeneration: number, startedOwner: string | null) => generation.current === startedGeneration && owner.current === startedOwner && authenticated.current, []);
  const requireSession = useCallback(() => {
    if (!authenticated.current || !owner.current) throw new ApiError(401, "Vui lòng đăng nhập lại để tiếp tục.");
    if (cacheOwner.current !== owner.current) throw new ApiError(409, "Dữ liệu tài khoản đang được tải lại. Vui lòng thử lại sau giây lát.");
  }, []);
  const applySummaries = useCallback((summaries: AttemptSummary[]) => {
    summariesRef.current = summaries;
    setAttemptSummaries(summaries);
    const raw = summaries.map(toSummaryResponse);
    setExercises(rawExercises.current.map(exercise => adaptExercise(exercise, raw)));
  }, []);

  const mergeAttempt = useCallback((attempt: Attempt, moveToFront = false): Attempt => {
    const cached = attemptsRef.current[attempt.id];
    if (cached && versionCompare(cached.stateVersion, attempt.stateVersion) > 0) return cached;
    attemptsRef.current = { ...attemptsRef.current, [attempt.id]: attempt };
    setAttempts(attemptsRef.current);
    const existing = summariesRef.current.find(item => item.id === attempt.id);
    const summary: AttemptSummary = {
      id: attempt.id,
      exerciseId: attempt.exerciseId,
      originalEquation: attempt.originalEquation,
      problemKind: attempt.problemKind,
      assumePos: attempt.assumePos,
      statement: attempt.statement,
      stateVersion: attempt.stateVersion,
      completed: attempt.completed,
      updatedAt: moveToFront || !existing ? new Date().toISOString() : existing.updatedAt,
    };
    const summaries = moveToFront || !existing ? [summary, ...summariesRef.current.filter(item => item.id !== attempt.id)] : summariesRef.current.map(item => item.id === attempt.id ? summary : item);
    rawExercises.current = rawExercises.current.map(exercise => exercise.id === attempt.exerciseId ? { ...exercise, has_attempt: true, completed: summaries.some(item => item.exerciseId === exercise.id && item.completed) } : exercise);
    applySummaries(summaries);
    return attempt;
  }, [applySummaries]);

  const refreshRecommendation = useCallback(async () => {
    const startedGeneration = generation.current, startedOwner = owner.current, requestVersion = ++recommendationVersion.current;
    try {
      const result = await apiRequest<RecommendationResponse>("/recommendations");
      if (!current(startedGeneration, startedOwner) || requestVersion !== recommendationVersion.current) return;
      setRecommendation(result);
      setRecommendationError(null);
    } catch (failure) {
      if (current(startedGeneration, startedOwner) && requestVersion === recommendationVersion.current) setRecommendationError(message(failure));
    }
  }, [current]);

  const reload = useCallback(async () => {
    if (!accountId || authStatus !== "authenticated") return;
    const startedGeneration = generation.current, startedOwner = owner.current, requestVersion = ++listVersion.current;
    const controller = new AbortController();
    controllers.current.add(controller);
    setLoading(true);
    setError(null);
    const results = await Promise.allSettled([
      apiRequest<ExerciseResponse[]>("/exercises", { signal: controller.signal }),
      apiRequest<AttemptSummaryResponse[]>("/attempts", { signal: controller.signal }),
      apiRequest<RecommendationResponse>("/recommendations", { signal: controller.signal }),
      apiRequest<AssignmentResponse[]>("/assignments", { signal: controller.signal }),
    ]);
    controllers.current.delete(controller);
    if (!current(startedGeneration, startedOwner) || requestVersion !== listVersion.current) return;
    const [exerciseResult, attemptResult, recommendationResult, assignmentResult] = results;
    if (exerciseResult.status === "fulfilled" && attemptResult.status === "fulfilled") {
      rawExercises.current = exerciseResult.value;
      const summaries = attemptResult.value.map(adaptSummary).map(summary => {
        const cached = attemptsRef.current[summary.id];
        return cached && versionCompare(cached.stateVersion, summary.stateVersion) > 0 ? { ...summary, stateVersion: cached.stateVersion, completed: cached.completed } : summary;
      });
      applySummaries(summaries);
      setError(null);
    } else {
      const failure = exerciseResult.status === "rejected" ? exerciseResult.reason : attemptResult.status === "rejected" ? attemptResult.reason : null;
      setError(message(failure));
    }
    if (recommendationResult.status === "fulfilled") { setRecommendation(recommendationResult.value); setRecommendationError(null); }
    else { setRecommendation(null); setRecommendationError(message(recommendationResult.reason)); }
    if (assignmentResult.status === "fulfilled") { setAssignments(assignmentResult.value.map(adaptAssignment)); setAssignmentsError(null); }
    else { setAssignments([]); setAssignmentsError(message(assignmentResult.reason)); }
    setLoading(false);
    setReady(true);
  }, [accountId, authStatus, current, applySummaries]);

  useEffect(() => {
    generation.current += 1;
    cacheOwner.current = accountId;
    for (const controller of controllers.current) controller.abort();
    controllers.current.clear();
    attemptsRef.current = {};
    summariesRef.current = [];
    rawExercises.current = [];
    historiesRef.current = {};
    createRequests.current.clear(); stepRequests.current.clear(); tutorRequests.current.clear();
    createInFlight.current.clear(); attemptInFlight.current.clear(); historyInFlight.current.clear();
    activeSubmissions.current.clear(); activeTutorRequests.current.clear(); attemptReadVersions.current.clear(); historyReadVersions.current.clear();
    setExercises([]); setAssignments([]); setAssignmentsError(null); setAttemptSummaries([]); setAttempts({}); setTutorHistories({}); setTutorErrors({});
    setRecommendation(null); setRecommendationError(null); setError(null); setReady(false); setLoading(false);
    if (accountId && authStatus === "authenticated") void reload();
    return () => {
      generation.current += 1;
      cacheOwner.current = null;
      for (const controller of controllers.current) controller.abort();
      controllers.current.clear();
      attemptsRef.current = {}; summariesRef.current = []; historiesRef.current = {}; rawExercises.current = [];
      createRequests.current.clear(); stepRequests.current.clear(); tutorRequests.current.clear();
      createInFlight.current.clear(); attemptInFlight.current.clear(); historyInFlight.current.clear();
      activeSubmissions.current.clear(); activeTutorRequests.current.clear(); attemptReadVersions.current.clear(); historyReadVersions.current.clear();
    };
  }, [accountId, authStatus, reload]);

  const getAttempt = useCallback((attemptId: string) => cacheOwner.current === owner.current ? attemptsRef.current[attemptId] : undefined, []);

  const loadAttempt = useCallback(async (attemptId: string): Promise<Attempt> => {
    requireSession();
    identifier(attemptId);
    const inFlight = attemptInFlight.current.get(attemptId);
    if (inFlight) return inFlight;
    const startedGeneration = generation.current, startedOwner = owner.current;
    const readVersion = (attemptReadVersions.current.get(attemptId) ?? 0) + 1;
    attemptReadVersions.current.set(attemptId, readVersion);
    const operation = (async () => {
      let summary = summariesRef.current.find(item => item.id === attemptId);
      if (!summary) {
        const result = await apiRequest<AttemptSummaryResponse[]>("/attempts");
        if (!current(startedGeneration, startedOwner)) throw new ApiError(409, "Phiên học đã thay đổi. Vui lòng mở lại bài làm.");
        const summaries = result.map(adaptSummary);
        applySummaries(summaries);
        summary = summaries.find(item => item.id === attemptId);
      }
      if (!summary) throw new ApiError(404, "Không tìm thấy bài làm thuộc tài khoản này.");
      const response = await apiRequest<AttemptResponse>(`/attempts/${identifier(attemptId)}`);
      if (!current(startedGeneration, startedOwner)) throw new ApiError(409, "Phiên học đã thay đổi. Vui lòng mở lại bài làm.");
      if (response.id !== attemptId) throw new ApiError(502, "Máy chủ trả về bài làm không khớp với yêu cầu.");
      const attempt = adaptAttempt(response, summary.exerciseId);
      if (readVersion !== attemptReadVersions.current.get(attemptId)) return attemptsRef.current[attemptId] ?? attempt;
      return mergeAttempt(attempt);
    })();
    attemptInFlight.current.set(attemptId, operation);
    void operation.finally(() => { if (attemptInFlight.current.get(attemptId) === operation) attemptInFlight.current.delete(attemptId); }).catch(() => undefined);
    return operation;
  }, [requireSession, current, applySummaries, mergeAttempt]);

  const createAttempt = useCallback(async (exerciseId: string): Promise<Attempt> => {
    requireSession();
    identifier(exerciseId);
    const inFlight = createInFlight.current.get(exerciseId);
    if (inFlight) return inFlight;
    const startedGeneration = generation.current, startedOwner = owner.current;
    const entry = retained(createRequests.current, exerciseId, { exercise_id: exerciseId }, "client_attempt_key");
    const operation = (async () => {
      const response = await apiRequest<AttemptResponse>("/attempts", { method: "POST", json: entry.body });
      if (!current(startedGeneration, startedOwner) || createRequests.current.get(exerciseId)?.key !== entry.key) throw new ApiError(409, "Yêu cầu mở bài đã được thay thế. Vui lòng tải lại danh sách.");
      createRequests.current.delete(exerciseId);
      const attempt = mergeAttempt(adaptAttempt(response, exerciseId), true);
      void refreshRecommendation();
      return attempt;
    })();
    createInFlight.current.set(exerciseId, operation);
    void operation.finally(() => { if (createInFlight.current.get(exerciseId) === operation) createInFlight.current.delete(exerciseId); }).catch(() => undefined);
    return operation;
  }, [requireSession, current, mergeAttempt, refreshRecommendation]);

  const mergeExchange = useCallback((exchange: TutorExchange) => {
    const existing = historiesRef.current[exchange.attempt_id];
    const previousExchange = existing?.exchanges.find(item => item.exchange_id === exchange.exchange_id);
    if (previousExchange && previousExchange.status !== "pending" && exchange.status === "pending") return previousExchange;
    historyReadVersions.current.set(exchange.attempt_id, (historyReadVersions.current.get(exchange.attempt_id) ?? 0) + 1);
    const exchanges = [...(existing?.exchanges.filter(item => item.exchange_id !== exchange.exchange_id) ?? []), exchange].sort((left, right) => left.created_at.localeCompare(right.created_at) || versionCompare(left.exchange_id, right.exchange_id));
    const publishedHelp = exchange.status === "published" && exchange.published_assistance !== null && exchange.published_assistance !== "clarification";
    const history: TutorHistory = {
      attempt_id: exchange.attempt_id,
      has_published_tutoring: Boolean(existing?.has_published_tutoring || publishedHelp),
      completed_without_tutoring: publishedHelp ? false : existing?.completed_without_tutoring ?? false,
      exchanges,
      support_suggestion: existing?.support_suggestion,
    };
    historiesRef.current = { ...historiesRef.current, [exchange.attempt_id]: history };
    setTutorHistories(historiesRef.current);
    if (publishedHelp && previousExchange?.status !== "published") void refreshRecommendation();
    return exchange;
  }, [refreshRecommendation]);

  const refreshExchange = useCallback(async (attemptId: string, exchangeId: string): Promise<TutorExchange> => {
    requireSession();
    const startedGeneration = generation.current, startedOwner = owner.current;
    const checkedStateVersion = attemptsRef.current[attemptId]?.stateVersion;
    const result = await apiRequest<TutorExchange>(`/practice/attempts/${identifier(attemptId)}/tutoring/exchanges/${identifier(exchangeId)}`);
    if (!current(startedGeneration, startedOwner)) throw new ApiError(409, "Phiên học đã thay đổi. Vui lòng mở lại bài làm.");
    if (result.attempt_id !== attemptId || result.exchange_id !== exchangeId) throw new ApiError(502, "Máy chủ trả về cuộc trao đổi không khớp.");
    if (checkedStateVersion !== undefined && attemptsRef.current[attemptId]?.stateVersion !== checkedStateVersion) throw new ApiError(409, "Bài làm vừa thay đổi. Hãy kiểm tra lại trạng thái trợ giúp để nhận đúng ngữ cảnh hiện tại.");
    setTutorErrors(previous => { const next = { ...previous }; delete next[attemptId]; return next; });
    return mergeExchange(result);
  }, [requireSession, current, mergeExchange]);

  const loadTutorHistory = useCallback(async (attemptId: string): Promise<TutorHistory> => {
    requireSession();
    identifier(attemptId);
    const existing = historyInFlight.current.get(attemptId);
    if (existing) return existing;
    const startedGeneration = generation.current, startedOwner = owner.current;
    const readVersion = (historyReadVersions.current.get(attemptId) ?? 0) + 1;
    historyReadVersions.current.set(attemptId, readVersion);
    const operation = (async () => {
      const history = await apiRequest<TutorHistory>(`/practice/attempts/${identifier(attemptId)}/tutoring/exchanges`);
      if (!current(startedGeneration, startedOwner)) throw new ApiError(409, "Phiên học đã thay đổi. Vui lòng mở lại bài làm.");
      if (history.attempt_id !== attemptId) throw new ApiError(502, "Máy chủ trả về lịch sử trợ giúp không khớp.");
      if (historyReadVersions.current.get(attemptId) !== readVersion) return historiesRef.current[attemptId] ?? history;
      const previous = historiesRef.current[attemptId];
      const publishedTeaching = history.exchanges.some(exchange =>
        exchange.status === "published" && exchange.published_assistance !== null &&
        exchange.published_assistance !== "clarification" &&
        !previous?.exchanges.some(item => item.exchange_id === exchange.exchange_id && item.status === "published")
      );
      historiesRef.current = { ...historiesRef.current, [attemptId]: history };
      setTutorHistories(historiesRef.current);
      setTutorErrors(previous => { const next = { ...previous }; delete next[attemptId]; return next; });
      if (previous && publishedTeaching) void refreshRecommendation();
      return history;
    })();
    historyInFlight.current.set(attemptId, operation);
    void operation.catch(failure => { if (current(startedGeneration, startedOwner)) setTutorErrors(previous => ({ ...previous, [attemptId]: message(failure) })); }).finally(() => { if (historyInFlight.current.get(attemptId) === operation) historyInFlight.current.delete(attemptId); });
    return operation;
  }, [requireSession, current, refreshRecommendation]);

  /** Shared write path for step changes: retained idempotency key, stale-response guard and 409 reload. */
  const sendStepChange = useCallback(async (attempt: Attempt, slot: string, route: string, payload: Record<string, unknown>): Promise<Attempt> => {
    const attemptId = attempt.id;
    const startedGeneration = generation.current, startedOwner = owner.current;
    const entry = retained(stepRequests.current, slot, payload, "client_submission_key");
    activeSubmissions.current.set(attemptId, entry.key);
    try {
      const response = await apiRequest<AttemptResponse>(`/attempts/${identifier(attemptId)}/${route}`, { method: "POST", json: entry.body });
      if (!current(startedGeneration, startedOwner) || activeSubmissions.current.get(attemptId) !== entry.key) throw new ApiError(409, "Kết quả của yêu cầu cũ đã được bỏ qua. Nội dung đang nhập được giữ lại.");
      if (response.id !== attemptId) throw new ApiError(502, "Máy chủ trả về kết quả không thuộc bài làm đang mở.");
      attemptReadVersions.current.set(attemptId, (attemptReadVersions.current.get(attemptId) ?? 0) + 1);
      stepRequests.current.delete(slot);
      const result = mergeAttempt(adaptAttempt(response, attempt.exerciseId), true);
      // Changed work can make earlier published tutoring historical; only the server decides that flag.
      historyReadVersions.current.set(attemptId, (historyReadVersions.current.get(attemptId) ?? 0) + 1);
      historyInFlight.current.delete(attemptId);
      void loadTutorHistory(attemptId).catch(() => undefined);
      void refreshRecommendation();
      return result;
    } catch (failure) {
      if (current(startedGeneration, startedOwner) && failure instanceof ApiError && failure.status === 409) {
        attemptInFlight.current.delete(attemptId);
        attemptReadVersions.current.set(attemptId, (attemptReadVersions.current.get(attemptId) ?? 0) + 1);
        try { await loadAttempt(attemptId); } catch { /* Preserve the original conflict and the caller's draft. */ }
      }
      throw failure;
    }
  }, [loadAttempt, current, mergeAttempt, loadTutorHistory, refreshRecommendation]);

  const submitStep = useCallback(async (attemptId: string, equation: string, position?: number): Promise<Attempt> => {
    requireSession();
    const attempt = attemptsRef.current[attemptId] ?? await loadAttempt(attemptId);
    const normalized = canonicalizeEquationInput(equation);
    if (!normalized || normalized.length > 1024) throw new ApiError(422, "Hãy nhập một phương trình từ 1 đến 1.024 ký tự.");
    const target = position ?? attempt.steps.length + 1;
    if (!Number.isInteger(target) || target < 1 || target > attempt.steps.length + 1) throw new ApiError(422, "Vị trí bước giải không hợp lệ.");
    return sendStepChange(attempt, `${attemptId}:${target}`, "steps", { position: target, equation_text: normalized, expected_state_version: attempt.stateVersion });
  }, [requireSession, loadAttempt, sendStepChange]);

  const retryCheck = useCallback(async (attemptId: string, stepId: string): Promise<Attempt> => {
    requireSession();
    const attempt = attemptsRef.current[attemptId] ?? await loadAttempt(attemptId);
    const startedGeneration = generation.current, startedOwner = owner.current;
    const response = await apiRequest<AttemptResponse>(`/attempts/${identifier(attemptId)}/steps/${identifier(stepId)}/retry-check`, {
      method: "POST",
      json: { expected_state_version: attempt.stateVersion },
    });
    if (!current(startedGeneration, startedOwner)) throw new ApiError(409, "Phiên học đã thay đổi.");
    if (response.id !== attemptId) throw new ApiError(502, "Máy chủ trả về kết quả không thuộc bài làm đang mở.");
    attemptReadVersions.current.set(attemptId, (attemptReadVersions.current.get(attemptId) ?? 0) + 1);
    const result = mergeAttempt(adaptAttempt(response, attempt.exerciseId), true);
    historyReadVersions.current.set(attemptId, (historyReadVersions.current.get(attemptId) ?? 0) + 1);
    historyInFlight.current.delete(attemptId);
    void loadTutorHistory(attemptId).catch(() => undefined);
    void refreshRecommendation();
    return result;
  }, [requireSession, loadAttempt, current, mergeAttempt, loadTutorHistory, refreshRecommendation]);

  const createExercise = useCallback(async (input: {
    exerciseKey?: string;
    equationText: string;
    problemKind?: ProblemKind;
    assumePos?: boolean;
    statement?: string | null;
    visibility?: ExerciseVisibility;
    difficultyRank?: number | null;
    primarySkillKey?: string | null;
  }): Promise<ExerciseResponse> => {
    requireSession();
    const problemKind = input.problemKind ?? "equation";
    const assumePos = problemKind === "equation" ? Boolean(input.assumePos) : false;
    const statement = input.statement?.trim() || null;
    const body: Record<string, unknown> = {
      equation_text: input.equationText.trim(),
      problem_kind: problemKind,
      assume_pos: assumePos,
      statement,
      visibility: input.visibility ?? "public",
      difficulty_rank: input.difficultyRank ?? null,
      primary_skill_key: input.primarySkillKey?.trim() || null,
    };
    if (input.exerciseKey?.trim()) {
      body.exercise_key = input.exerciseKey.trim();
    }
    const created = await apiRequest<ExerciseResponse>("/exercises", {
      method: "POST",
      json: body,
    });
    await reload();
    return created;
  }, [requireSession, reload]);

  const previewExercise = useCallback(async (input: {
    equationText: string;
    problemKind?: ProblemKind;
    assumePos?: boolean;
  }): Promise<StackPreview> => {
    requireSession();
    const problemKind = input.problemKind ?? "equation";
    const assumePos = problemKind === "equation" ? Boolean(input.assumePos) : false;
    return apiRequest<StackPreview>("/exercises/preview", {
      method: "POST",
      json: {
        equation_text: input.equationText.trim(),
        problem_kind: problemKind,
        assume_pos: assumePos,
      },
    });
  }, [requireSession]);

  const aiGenerateExercise = useCallback(async (prompt: string): Promise<AIGenerateExerciseResponse> => {
    requireSession();
    return apiRequest<AIGenerateExerciseResponse>("/exercises/ai-generate", {
      method: "POST",
      timeoutMs: 60_000,
      json: { prompt: prompt.trim() },
    });
  }, [requireSession]);

  const aiClassifyExercise = useCallback(async (input: {
    equationText: string;
    statement?: string | null;
  }): Promise<AIClassifyExerciseResponse> => {
    requireSession();
    return apiRequest<AIClassifyExerciseResponse>("/exercises/ai-classify", {
      method: "POST",
      timeoutMs: 45_000,
      json: {
        equation_text: input.equationText.trim(),
        statement: input.statement?.trim() || null,
      },
    });
  }, [requireSession]);

  const updateExercise = useCallback(async (exerciseId: string, input: {
    equationText: string;
    problemKind?: ProblemKind;
    assumePos?: boolean;
    statement?: string | null;
    visibility?: ExerciseVisibility;
    difficultyRank?: number | null;
    primarySkillKey?: string | null;
  }): Promise<ExerciseResponse> => {
    requireSession();
    const problemKind = input.problemKind ?? "equation";
    const assumePos = problemKind === "equation" ? Boolean(input.assumePos) : false;
    const statement = input.statement?.trim() || null;
    const body: Record<string, unknown> = {
      equation_text: input.equationText.trim(),
      problem_kind: problemKind,
      assume_pos: assumePos,
      statement,
    };
    if (input.visibility !== undefined) body.visibility = input.visibility;
    if (input.difficultyRank !== undefined) body.difficulty_rank = input.difficultyRank;
    if (input.primarySkillKey !== undefined) body.primary_skill_key = input.primarySkillKey?.trim() || null;
    const updated = await apiRequest<ExerciseResponse>(`/exercises/${identifier(exerciseId)}`, {
      method: "PATCH",
      json: body,
    });
    await reload();
    return updated;
  }, [requireSession, reload]);

  const deleteExercise = useCallback(async (exerciseId: string): Promise<void> => {
    requireSession();
    await apiRequest<void>(`/exercises/${identifier(exerciseId)}`, { method: "DELETE" });
    await reload();
  }, [requireSession, reload]);

  const removeLastStep = useCallback(async (attemptId: string): Promise<Attempt> => {
    requireSession();
    const attempt = attemptsRef.current[attemptId] ?? await loadAttempt(attemptId);
    if (!attempt.steps.length) throw new ApiError(409, "Bài làm chưa có bước nào để xóa.");
    return sendStepChange(attempt, `${attemptId}:remove-last`, "steps/remove-last", { expected_state_version: attempt.stateVersion });
  }, [requireSession, loadAttempt, sendStepChange]);

  const hideAttempt = useCallback(async (attemptId: string): Promise<void> => {
    requireSession();
    try { await apiRequest<void>(`/attempts/${identifier(attemptId)}`, { method: "DELETE" }); }
    catch (failure) {
      // A retry after a lost 204 finds the attempt already hidden; the outcome is the same.
      if (!(failure instanceof ApiError && failure.status === 404)) throw failure;
    }
    const remaining = { ...attemptsRef.current };
    delete remaining[attemptId];
    attemptsRef.current = remaining;
    setAttempts(remaining);
    await reload();
  }, [requireSession, reload]);

  const restoreAttempt = useCallback(async (attemptId: string): Promise<void> => {
    requireSession();
    await apiRequest<AttemptSummaryResponse>(`/attempts/${identifier(attemptId)}/restore`, { method: "POST" });
    await reload();
  }, [requireSession, reload]);

  const askTutor = useCallback(async (attemptId: string, input: TutorRequestInput, signal?: AbortSignal): Promise<TutorExchange> => {
    requireSession();
    const attempt = attemptsRef.current[attemptId] ?? await loadAttempt(attemptId);
    const question = input.question.trim(), reasoning = input.reasoning?.trim() || null;
    if (!question || question.length > 2000 || (reasoning?.length ?? 0) > 2000) throw new ApiError(422, "Câu hỏi và cách nghĩ cần có tối đa 2.000 ký tự; câu hỏi không được để trống.");
    const presentation = input.presentation ?? "standard";
    if (presentation === "example" && input.level !== "concept" && input.level !== "hint") throw new ApiError(422, "Ví dụ tương tự chỉ dùng với mức giải thích hoặc gợi ý.");
    if (input.selectedStepId !== null && !attempt.steps.some(step => step.id === input.selectedStepId)) throw new ApiError(409, "Bước đang chọn không còn là phiên bản hiện tại. Hãy chọn lại bước trước khi hỏi.");
    const startedGeneration = generation.current, startedOwner = owner.current;
    const entry = retained(tutorRequests.current, attemptId, { selected_step_id: input.selectedStepId, question, reasoning, help_level: input.level, presentation, parent_exchange_id: input.parentExchangeId ?? null, expected_state_version: attempt.stateVersion }, "client_request_key");
    activeTutorRequests.current.set(attemptId, entry.key);
    if (entry.exchangeId) {
      const previous = await refreshExchange(attemptId, entry.exchangeId);
      if (previous.status !== "pending") tutorRequests.current.delete(attemptId);
      return previous;
    }
    try {
      const exchange = await apiRequest<TutorExchange>(`/practice/attempts/${identifier(attemptId)}/tutoring/exchanges`, { method: "POST", json: entry.body, timeoutMs: 120000, signal });
      if (!current(startedGeneration, startedOwner) || activeTutorRequests.current.get(attemptId) !== entry.key) throw new ApiError(409, "Phản hồi thuộc yêu cầu cũ. Câu hỏi đang nhập được giữ lại.");
      if (exchange.attempt_id !== attemptId || exchange.client_request_key !== entry.key) throw new ApiError(502, "Máy chủ trả về phản hồi trợ giúp không khớp với yêu cầu.");
      if (attemptsRef.current[attemptId]?.stateVersion !== attempt.stateVersion) {
        // Publication may precede an edit while its HTTP response arrives later.
        // Read the committed exchange again so historical is evaluated against current work.
        entry.exchangeId = exchange.exchange_id;
        const refreshed = await refreshExchange(attemptId, exchange.exchange_id);
        if (refreshed.status !== "pending" && tutorRequests.current.get(attemptId)?.key === entry.key) tutorRequests.current.delete(attemptId);
        return refreshed;
      }
      if (exchange.status === "pending") entry.exchangeId = exchange.exchange_id;
      else tutorRequests.current.delete(attemptId);
      mergeExchange(exchange);
      if (exchange.status !== "pending") void loadTutorHistory(attemptId).catch(() => undefined);
      return exchange;
    } catch (failure) {
      if (signal?.aborted) throw failure;
      if (current(startedGeneration, startedOwner)) {
        const exchangeId = failureExchangeId(failure);
        if (exchangeId) {
          entry.exchangeId = exchangeId;
          try {
            const exchange = await refreshExchange(attemptId, exchangeId);
            if (exchange.status !== "pending" && tutorRequests.current.get(attemptId)?.key === entry.key) tutorRequests.current.delete(attemptId);
          } catch {
            const detail = failure instanceof ApiError && typeof failure.detail === "object" && failure.detail !== null ? failure.detail as Record<string, unknown> : {};
            if (["failed", "rejected", "stale"].includes(String(detail.status)) && tutorRequests.current.get(attemptId)?.key === entry.key) tutorRequests.current.delete(attemptId);
          }
        }
        if (failure instanceof ApiError && failure.status === 409) {
          attemptInFlight.current.delete(attemptId);
          attemptReadVersions.current.set(attemptId, (attemptReadVersions.current.get(attemptId) ?? 0) + 1);
          try { await loadAttempt(attemptId); } catch { /* Preserve the caller's question and the original conflict. */ }
        }
      }
      throw failure;
    }
  }, [requireSession, loadAttempt, current, mergeExchange, loadTutorHistory, refreshExchange]);

  const visible = accountId !== null && cacheOwner.current === accountId && authStatus === "authenticated";
  const value = useMemo(() => ({ exercises: visible ? exercises : [], assignments: visible ? assignments : [], assignmentsError: visible ? assignmentsError : null, attemptSummaries: visible ? attemptSummaries : [], recommendation: visible ? recommendation : null, recommendationError: visible ? recommendationError : null, ready: visible && ready, loading: visible && loading, error: visible ? error : null, reload, attempts: visible ? attempts : {}, getAttempt, loadAttempt, createAttempt, submitStep, retryCheck, removeLastStep, hideAttempt, restoreAttempt, createExercise, updateExercise, deleteExercise, previewExercise, aiGenerateExercise, aiClassifyExercise, tutorHistories: visible ? tutorHistories : {}, tutorErrors: visible ? tutorErrors : {}, loadTutorHistory, askTutor, refreshExchange }), [visible, exercises, assignments, assignmentsError, attemptSummaries, recommendation, recommendationError, ready, loading, error, reload, attempts, getAttempt, loadAttempt, createAttempt, submitStep, retryCheck, removeLastStep, hideAttempt, restoreAttempt, createExercise, updateExercise, deleteExercise, previewExercise, aiGenerateExercise, aiClassifyExercise, tutorHistories, tutorErrors, loadTutorHistory, askTutor, refreshExchange]);
  return <LearningContext.Provider value={value}>{children}</LearningContext.Provider>;
}

export function useLearning(): LearningContextValue {
  const context = useContext(LearningContext);
  if (!context) throw new Error("useLearning cần được dùng bên trong LearningProvider.");
  return context;
}
