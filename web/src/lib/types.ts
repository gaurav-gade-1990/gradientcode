export type Difficulty = "Easy" | "Medium" | "Hard";

export type TrackKey = "applied" | "ml" | "design" | "leadership";

export interface Track {
  key: TrackKey;
  name: string;
}

export interface Category {
  key: string;
  name: string;
  track?: TrackKey;
}

export interface ProblemSummary {
  id: number;
  slug: string;
  title: string;
  difficulty: Difficulty;
  category: string;
  tags: string[];
  track?: TrackKey;
  type?: "code" | "design";
}

export interface PlanSection {
  title: string;
  slugs: string[];
}

export interface StudyPlan {
  id: string;
  title: string;
  description: string;
  sections: PlanSection[];
}

export interface ProblemIndex {
  tracks: Track[];
  categories: Category[];
  problems: ProblemSummary[];
  plans: StudyPlan[];
}

export interface ProblemMeta extends ProblemSummary {
  mode: "function" | "driver";
  entry: string;
  signature: string;
  compare?: { rtol?: number; atol?: number };
  time_limit_ms?: number;
  hints?: string[];
  related?: string[];
  time_minutes?: number;
}

export interface Case {
  name: string;
  hidden: boolean;
  /** Encoded dict: {__dict__: [[name, value], ...]} */
  args: unknown;
  expected: unknown;
  explanation?: string;
}

export interface Problem {
  meta: ProblemMeta;
  description: string;
  editorial: string;
  /** Long-form step-by-step explanation (walkthrough.md); null until one is written. */
  walkthrough: string | null;
  starter: string;
  driver: string | null;
  checker: string | null;
  cases: Case[];
}

export type Status =
  | "Accepted"
  | "Wrong Answer"
  | "Runtime Error"
  | "Compile Error"
  | "Time Limit Exceeded"
  | "Finished";

export interface CaseResult {
  name: string;
  hidden: boolean;
  status: Status;
  input: string;
  output?: string;
  expected?: string;
  message?: string;
  error?: string;
  stdout?: string;
  ms?: number;
}

export interface JudgeResult {
  status: Status;
  passed: number;
  total: number;
  runtime_ms: number;
  cases: CaseResult[];
  /** Set by the client when the worker crashed or the page could not reach Python. */
  internalError?: string;
}

export interface Submission {
  id: string;
  slug: string;
  status: Status;
  runtime_ms: number;
  passed: number;
  total: number;
  time: number;
  code: string;
  /** "design" for a self-scored design answer marked complete. */
  kind?: "code" | "design";
}

export type Pillar = "A" | "B" | "C" | "D";

export interface RubricSection {
  n: number;
  pillar: Pillar;
  title: string;
  prompt: string;
  criteria: string[];
}

export interface DesignProblem {
  meta: ProblemMeta;
  description: string;
  rubric: { sections: RubricSection[] };
  solution: string;
  /** How to reason to the model answer (walkthrough.md). */
  walkthrough: string | null;
}

export function isDesign(p: Problem | DesignProblem): p is DesignProblem {
  return p.meta.type === "design" || "rubric" in p;
}

/** Interview research for one company (problems/companies.json, served as /companies.json). */
export type GreenCardEdge = "strong" | "some" | "none";

export interface CompanyRole {
  title: string;
  location: string;
  pay: string;
  status: string;
}

export interface CompanyQuestion {
  round: string;
  text: string;
  topics: string[];
  sourceUrl: string;
  sourceLabel: string;
  frequency: "widely reported" | "several reports" | "reported once";
  /** false = seen only in a search preview of a page that could not be opened. */
  verified: boolean;
  /** GradientCode problem slugs to practise with. */
  gc: string[];
  /** Styx modules, chapters or design-problem sets to study. */
  styx: string[];
}

export interface Company {
  id: string;
  name: string;
  tier: 1 | 2 | 3;
  austin: string;
  gc: GreenCardEdge;
  gcNote: string;
  comp: string;
  roles: CompanyRole[];
  loop: string[];
  emphasis: string[];
  fit: string;
  questions: CompanyQuestion[];
  roundCounts: Record<string, number>;
  topProblems: string[];
}

export interface CompanyIndex {
  version: number;
  asOf: string;
  rounds: string[];
  companies: Company[];
}

/** The day-by-day prep plan (problems/daily-plan.json, served as /daily-plan.json). */
export interface PlanItem {
  id: string;
  block: string;
  minutes: number;
  app: "gradient" | "styx" | "none";
  text: string;
  meta?: string;
  /** GradientCode path: problems/<slug>, companies/<id>, profile. */
  gc?: string;
  /** Styx app target (module:m32, family:M01, ...). */
  styx?: string;
  /** Styx web reader hash route (#/concept/4). */
  styxWeb?: string;
}

export interface PlanDay {
  date: string;
  dow: string;
  kind: "weekday" | "mock" | "review";
  label: string;
  items: PlanItem[];
}

export interface PlanWeek {
  n: number;
  title: string;
  dates: string;
  exit: string;
  jobs: string;
  days: PlanDay[];
}

export interface DailyPlan {
  id: string;
  title: string;
  start: string;
  end: string;
  doc: string;
  weeks: PlanWeek[];
}
