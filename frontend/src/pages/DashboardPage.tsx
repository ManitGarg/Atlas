import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  Clock,
  GraduationCap,
  TrendingDown,
  Wallet,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatCard,
  formatDate,
  formatMoney,
} from "../components/Ui";
import { apiFetch, ApiError } from "../lib/api";
import type { DashboardSummary } from "../types/api";

export function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        setData(await apiFetch<DashboardSummary>("/api/v1/dashboard/summary"));
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load dashboard.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) return <LoadingState label="Loading dashboard..." />;

  const financeChartData = data
    ? [
        { name: "Income", amount: Number(data.monthly_income) },
        { name: "Pocket Money", amount: Number(data.monthly_pocket_money) },
        { name: "Expenses", amount: Number(data.monthly_expenses) },
      ]
    : [];

  const topicPct = Number(data?.topic_completion_percentage ?? 0);
  const budgetPct =
    data?.budget_utilisation_percentage !== null && data?.budget_utilisation_percentage !== undefined
      ? Number(data.budget_utilisation_percentage)
      : null;

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="Live overview of your academics, study progress, notes, and finances."
      />
      <ErrorBanner message={error} />

      {data && (
        <div className="stack" style={{ gap: 20 }}>
          <div className="grid grid-4">
            <StatCard
              to="/finance"
              label="Available Balance"
              value={`₹${formatMoney(data.available_balance)}`}
              hint={`Pocket money this month: ₹${formatMoney(data.monthly_pocket_money)}`}
              icon={<Wallet size={20} />}
              tone="success"
            />
            <StatCard
              to="/finance"
              label="Monthly Expenses"
              value={`₹${formatMoney(data.monthly_expenses)}`}
              hint={
                data.overall_budget_limit
                  ? `Budget: ₹${formatMoney(data.overall_budget_limit)}`
                  : "No monthly budget set"
              }
              icon={<TrendingDown size={20} />}
              tone="warning"
            />
            <StatCard
              to="/study"
              label="Study Hours (7d)"
              value={`${data.last_7_days_study_hours} h`}
              hint={`All-time: ${data.total_study_hours} h`}
              icon={<Clock size={20} />}
              tone="primary"
            />
            <StatCard
              to="/academics"
              label="Topic Completion"
              value={`${data.topic_completion_percentage}%`}
              hint="Across all subjects"
              icon={<CheckCircle2 size={20} />}
              tone="info"
            />
          </div>

          <div className="grid grid-2">
            <div className="card">
              <div className="row-between" style={{ marginBottom: 14 }}>
                <h2 className="card-title" style={{ margin: 0 }}>
                  <ClipboardList size={17} /> Upcoming Assignments
                </h2>
                <Link to="/academics" className="btn btn-ghost btn-sm">
                  View all
                </Link>
              </div>
              {data.upcoming_assignments.length === 0 ? (
                <EmptyState message="No upcoming assignments in the next 14 days." />
              ) : (
                <div className="stack" style={{ gap: 10 }}>
                  {data.upcoming_assignments.map((a) => (
                    <div
                      key={a.id}
                      className="row-between"
                      style={{ padding: "10px 12px", background: "var(--surface-muted)", borderRadius: 10 }}
                    >
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 14 }}>{a.title}</div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                          Due {formatDate(a.due_date)}
                        </div>
                      </div>
                      <Badge
                        tone={
                          a.priority === "high"
                            ? "danger"
                            : a.priority === "medium"
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {a.priority}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card">
              <div className="row-between" style={{ marginBottom: 14 }}>
                <h2 className="card-title" style={{ margin: 0 }}>
                  <GraduationCap size={17} /> Upcoming Exams
                </h2>
                <Link to="/academics" className="btn btn-ghost btn-sm">
                  View all
                </Link>
              </div>
              {data.upcoming_exams.length === 0 ? (
                <EmptyState message="No exams scheduled in the next 30 days." />
              ) : (
                <div className="stack" style={{ gap: 10 }}>
                  {data.upcoming_exams.map((ex) => (
                    <div
                      key={ex.id}
                      className="row-between"
                      style={{ padding: "10px 12px", background: "var(--surface-muted)", borderRadius: 10 }}
                    >
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 14 }}>{ex.title}</div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                          {ex.location || "Location TBD"}
                        </div>
                      </div>
                      <Badge tone="primary">{formatDate(ex.exam_date)}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">
                <Wallet size={17} /> Monthly Finance Snapshot
              </h2>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={financeChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e7f0" />
                    <XAxis dataKey="name" fontSize={12} />
                    <YAxis fontSize={12} />
                    <Tooltip />
                    <Bar dataKey="amount" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {budgetPct !== null && (
                <div style={{ marginTop: 12 }}>
                  <div className="row-between" style={{ fontSize: 13, marginBottom: 6 }}>
                    <span>Budget utilisation</span>
                    <strong>{data.budget_utilisation_percentage}%</strong>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${Math.min(100, budgetPct)}%`,
                        background:
                          budgetPct > 100
                            ? "var(--danger)"
                            : budgetPct > 80
                              ? "var(--warning)"
                              : "var(--success)",
                      }}
                    />
                  </div>
                </div>
              )}
            </div>

            <div className="card">
              <div className="row-between" style={{ marginBottom: 14 }}>
                <h2 className="card-title" style={{ margin: 0 }}>
                  <BookOpen size={17} /> Recent Notes
                </h2>
                <Link to="/knowledge" className="btn btn-ghost btn-sm">
                  Open Knowledge
                </Link>
              </div>
              {data.recent_notes.length === 0 ? (
                <EmptyState message="No notes yet. Create your first note in Knowledge." />
              ) : (
                <div className="stack" style={{ gap: 10 }}>
                  {data.recent_notes.map((n) => (
                    <div
                      key={n.id}
                      style={{ padding: "10px 12px", background: "var(--surface-muted)", borderRadius: 10 }}
                    >
                      <div className="row-between">
                        <span style={{ fontWeight: 600, fontSize: 14 }}>{n.title}</span>
                        <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
                          {formatDate(n.updated_at)}
                        </span>
                      </div>
                      <div
                        style={{
                          fontSize: 12,
                          color: "var(--text-muted)",
                          marginTop: 4,
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {n.content || "Empty note"}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <div style={{ marginTop: 18 }}>
                <div className="row-between" style={{ fontSize: 13, marginBottom: 6 }}>
                  <span className="row" style={{ gap: 6 }}>
                    <CalendarClock size={14} /> Overall syllabus completion
                  </span>
                  <strong>{data.topic_completion_percentage}%</strong>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${Math.min(100, topicPct)}%` }} />
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
