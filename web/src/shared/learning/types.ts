/** PostgreSQL BIGINT identifiers and versions stay decimal strings in the browser. */
export type Identifier = string;
export type ProblemKind =
  | "equation"
  | "evaluate"
  | "expand"
  | "factor"
  | "prime_factor"
  | "derivative"
  | "integral"
  | "vector"
  | "set";
export type StepStatus = "valid" | "invalid" | "unsupported" | "check_failed" | "pending" | "outdated";
export type HelpLevel = "concept" | "hint" | "worked_step" | "full_solution";
export type Presentation = "standard" | "simpler" | "different_explanation" | "example";
export type ExchangeStatus = "pending" | "published" | "failed" | "rejected" | "stale";
export type ExerciseVisibility = "public" | "assigned";

export interface SkillSummary {
  id: Identifier;
  skill_key: string;
  name_vi: string;
  description_vi?: string | null;
}

export interface AssignmentResponse {
  id: Identifier;
  exercise_id: Identifier;
  exercise_key: string;
  equation_text: string;
  problem_kind?: ProblemKind;
  assume_pos?: boolean;
  statement?: string | null;
  visibility?: ExerciseVisibility;
  student_id: Identifier;
  student_email: string;
  assigned_by?: Identifier | null;
  assigned_by_email?: string | null;
  note?: string | null;
  due_at?: string | null;
  assigned_at: string;
  has_attempt: boolean;
  completed: boolean;
  open_attempt_id?: Identifier | null;
  completed_attempt_id?: Identifier | null;
}

export interface Assignment {
  id: Identifier;
  exerciseId: Identifier;
  exerciseKey: string;
  equation: string;
  problemKind: ProblemKind;
  assumePos: boolean;
  statement: string | null;
  visibility: ExerciseVisibility;
  studentId: Identifier;
  studentEmail: string;
  assignedBy: Identifier | null;
  assignedByEmail: string | null;
  note: string | null;
  dueAt: string | null;
  assignedAt: string;
  status: "not_started" | "in_progress" | "completed";
  hasAttempt: boolean;
  completed: boolean;
  openAttemptId: Identifier | null;
  completedAttemptId: Identifier | null;
}

export interface StackPreview {
  status: "ok" | "no_real_solution" | "unsolved" | "invalid" | "check_failed";
  reason: string | null;
  message?: string | null;
  params?: Record<string, string | number>;
  solution: string | null;
}

export interface AIGenerateExerciseResponse {
  equation_text: string;
  problem_kind: ProblemKind;
  assume_pos: boolean;
  statement: string | null;
  primary_skill_key: string | null;
  difficulty_rank: number | null;
  preview: StackPreview;
}

export interface AIClassifyExerciseResponse {
  problem_kind: ProblemKind;
  assume_pos: boolean;
  primary_skill_key: string | null;
  difficulty_rank: number | null;
  preview: StackPreview;
}

export interface ExerciseResponse {
  id: Identifier;
  exercise_key: string;
  equation_text: string;
  problem_kind?: ProblemKind;
  assume_pos?: boolean;
  statement?: string | null;
  author_id?: Identifier | null;
  visibility?: ExerciseVisibility;
  difficulty_rank?: number | null;
  primary_skill_key?: string | null;
  primary_skill_name?: string | null;
  has_attempt: boolean;
  completed: boolean;
}
export interface AttemptSummaryResponse {
  id: Identifier;
  exercise_id: Identifier;
  original_equation: string;
  problem_kind?: ProblemKind;
  assume_pos?: boolean;
  statement?: string | null;
  state_version: string;
  completed: boolean;
  updated_at?: string | null;
}
export interface AttemptSummary {
  id: Identifier;
  exerciseId: Identifier;
  originalEquation: string;
  problemKind: ProblemKind;
  assumePos: boolean;
  statement: string | null;
  stateVersion: string;
  completed: boolean;
  updatedAt: string | null;
}
export interface StepResponse {
  id: Identifier;
  position: number;
  revision_number: number;
  equation_text: string;
  removed?: boolean;
}
export interface CheckResponse {
  id: Identifier;
  step_id: Identifier;
  predecessor_step_id: Identifier | null;
  outcome: string;
  feedback: string;
}
export interface AttemptResponse {
  id: Identifier;
  original_equation: string;
  problem_kind?: ProblemKind;
  assume_pos?: boolean;
  statement?: string | null;
  state_version: string;
  completed: boolean;
  steps: StepResponse[];
  checks: CheckResponse[];
  current_path: { step_ids: Identifier[]; check_ids: (Identifier | null)[] };
}
export interface RecommendationResponse {
  exercise: Pick<ExerciseResponse, "id" | "exercise_key" | "equation_text"> | null;
  reason_code: string;
  explanation: string;
}

export interface Exercise {
  id: Identifier;
  key: string;
  code: string;
  title: string;
  equation: string;
  problemKind: ProblemKind;
  assumePos: boolean;
  statement: string | null;
  authorId: Identifier | null;
  visibility: ExerciseVisibility;
  difficultyRank: number | null;
  primarySkillKey: string | null;
  primarySkillName: string | null;
  topic: string;
  kind: string;
  description: string;
}
export interface ExerciseWithProgress extends Exercise {
  status: "not_started" | "in_progress" | "completed";
  hasAttempt: boolean;
  openAttemptId?: Identifier;
  completedAttemptId?: Identifier;
}
export interface StepRevision {
  id: Identifier;
  equation: string;
  status: StepStatus;
  feedback: string;
  revision: number;
  checkId: Identifier | null;
  predecessorStepId: Identifier | null;
  checks: CheckResponse[];
}
export interface PracticeStep extends StepRevision {
  position: number;
  revisions: StepRevision[];
}
export interface Attempt {
  id: Identifier;
  exerciseId: Identifier;
  originalEquation: string;
  problemKind: ProblemKind;
  assumePos: boolean;
  statement: string | null;
  stateVersion: string;
  steps: PracticeStep[];
  completed: boolean;
  started: true;
  /** Raw server history retained for revision/check evidence and selected-work IDs. */
  allRevisions: StepResponse[];
  allChecks: CheckResponse[];
}

export interface WorkedSequence {
  target: "current" | "example";
  root: string;
  equations: string[];
}
export interface PublishedTutorResponse {
  kind: "answer" | "clarification";
  assistance_type: HelpLevel | "clarification";
  message: string;
  worked_sequences: WorkedSequence[];
}
/** Tutor DTO names intentionally mirror the authenticated backend boundary. */
export interface TutorExchange {
  exchange_id: Identifier;
  attempt_id: Identifier;
  client_request_key: string;
  selected_step_id: Identifier | null;
  check_id: Identifier | null;
  parent_exchange_id: Identifier | null;
  attempt_state_version: string;
  question: string;
  reasoning: string | null;
  help_level: HelpLevel;
  presentation: Presentation;
  status: ExchangeStatus;
  historical: boolean;
  published_response: PublishedTutorResponse | null;
  published_assistance: HelpLevel | "clarification" | null;
  failure_code: string | null;
  created_at: string;
  expires_at: string;
  finished_at: string | null;
  published_at: string | null;
}
export interface TutorHistory {
  attempt_id: Identifier;
  has_published_tutoring: boolean;
  completed_without_tutoring: boolean;
  exchanges: TutorExchange[];
  support_suggestion?: {
    help_level: "concept" | "hint";
    label: string;
    attempt_state_version: Identifier;
  } | null;
}
export interface TutorRequestInput {
  selectedStepId: Identifier | null;
  question: string;
  reasoning?: string | null;
  level: HelpLevel;
  presentation?: Presentation;
  parentExchangeId?: Identifier | null;
}
