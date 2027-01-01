export interface UserResponse {
  id: number;
  full_name: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;
}

export type TopicStatus = "not_started" | "in_progress" | "completed" | "needs_revision";
export type AssignmentStatus = "pending" | "in_progress" | "completed" | "overdue";
export type AssignmentPriority = "low" | "medium" | "high";
export type AttendanceStatus = "present" | "absent" | "excused";
export type ResourceType = "file" | "link";
export type PlanType = "daily" | "weekly" | "revision";
export type PlanStatus = "planned" | "in_progress" | "completed" | "skipped";
export type CategoryType = "income" | "expense";
export type TransactionType = "income" | "pocket_money" | "expense";

export interface Subject {
  id: number;
  name: string;
  code: string | null;
  color: string | null;
  instructor: string | null;
  semester: string | null;
  credits: string | null;
  created_at: string;
  updated_at: string;
}

export interface Topic {
  id: number;
  subject_id: number;
  title: string;
  description: string | null;
  order_index: number;
  status: TopicStatus;
  confidence_level: number | null;
  completed_at: string | null;
  last_studied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Assignment {
  id: number;
  subject_id: number | null;
  title: string;
  description: string | null;
  due_date: string | null;
  status: AssignmentStatus;
  priority: AssignmentPriority;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Exam {
  id: number;
  subject_id: number | null;
  title: string;
  exam_date: string;
  location: string | null;
  syllabus_notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface AttendanceRecord {
  id: number;
  subject_id: number;
  attendance_date: string;
  status: AttendanceStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface AttendanceSubjectSummary {
  subject_id: number;
  subject_name: string;
  present: number;
  absent: number;
  excused: number;
  total_counted: number;
  attendance_percentage: string;
}

export interface Note {
  id: number;
  subject_id: number | null;
  title: string;
  content: string;
  tags: string | null;
  is_pinned: boolean;
  created_at: string;
  updated_at: string;
}

export interface Resource {
  id: number;
  subject_id: number | null;
  title: string;
  description: string | null;
  resource_type: ResourceType;
  original_filename: string | null;
  mime_type: string | null;
  file_size_bytes: number | null;
  external_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeSearchResponse {
  notes: Note[];
  resources: Resource[];
}

export interface StudyPlan {
  id: number;
  subject_id: number | null;
  topic_id: number | null;
  title: string;
  scheduled_date: string;
  planned_minutes: number;
  plan_type: PlanType;
  status: PlanStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface StudySession {
  id: number;
  subject_id: number | null;
  topic_id: number | null;
  study_plan_id: number | null;
  started_at: string;
  ended_at: string | null;
  duration_minutes: number;
  focus_rating: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface WeakTopicItem {
  topic_id: number;
  subject_id: number;
  subject_name: string;
  title: string;
  status: string;
  confidence_level: number | null;
  last_studied_at: string | null;
  reason: string;
}

export interface StudyAnalytics {
  total_study_minutes: number;
  total_study_hours: string;
  last_7_days_minutes: number;
  last_7_days_hours: string;
  total_topics: number;
  completed_topics: number;
  topic_completion_percentage: string;
  planned_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
  average_focus_rating: string | null;
}

export interface FinanceCategory {
  id: number;
  name: string;
  category_type: CategoryType;
  color: string | null;
  created_at: string;
  updated_at: string;
}

export interface Transaction {
  id: number;
  category_id: number | null;
  transaction_type: TransactionType;
  amount: string;
  transaction_date: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface Budget {
  id: number;
  category_id: number | null;
  year: number;
  month: number;
  amount_limit: string;
  created_at: string;
  updated_at: string;
}

export interface BalanceResponse {
  total_income: string;
  total_pocket_money: string;
  total_expenses: string;
  available_balance: string;
}

export interface CategoryBreakdownItem {
  category_id: number | null;
  category_name: string;
  total_amount: string;
  percentage_of_expenses: string;
}

export interface FinanceSummary {
  year: number;
  month: number;
  monthly_income: string;
  monthly_pocket_money: string;
  monthly_total_inflow: string;
  monthly_expenses: string;
  monthly_net: string;
  available_balance: string;
  overall_budget_limit: string | null;
  budget_utilisation_percentage: string | null;
  category_breakdown: CategoryBreakdownItem[];
}

export interface DashboardSummary {
  upcoming_assignments: Assignment[];
  upcoming_exams: Exam[];
  recent_notes: Note[];
  total_study_hours: string;
  last_7_days_study_hours: string;
  topic_completion_percentage: string;
  monthly_income: string;
  monthly_pocket_money: string;
  available_balance: string;
  monthly_expenses: string;
  overall_budget_limit: string | null;
  budget_utilisation_percentage: string | null;
}

export interface AIChatResponse {
  reply: string;
  model: string;
  context_items_used: number;
}
