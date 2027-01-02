import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, Clock, Pencil, Plus, Target, Trash2 } from "lucide-react";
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
  ConfirmModal,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Modal,
  PageHeader,
  StatCard,
  SuccessBanner,
  formatDate,
} from "../components/Ui";
import { apiFetch, ApiError } from "../lib/api";
import {
  buildSessionTimestamps,
  getLocalDateString,
  isoToLocalDateString,
} from "../lib/studyDate";
import type {
  PlanStatus,
  PlanType,
  StudyAnalytics,
  StudyPlan,
  StudySession,
  Subject,
  Topic,
  WeakTopicItem,
} from "../types/api";

interface PendingDelete {
  url: string;
  label: string;
  successMsg: string;
}

export function StudyPage() {
  const [tab, setTab] = useState<"planner" | "sessions" | "insights">("planner");
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [plans, setPlans] = useState<StudyPlan[]>([]);
  const [sessions, setSessions] = useState<StudySession[]>([]);
  const [weakTopics, setWeakTopics] = useState<WeakTopicItem[]>([]);
  const [revisions, setRevisions] = useState<WeakTopicItem[]>([]);
  const [analytics, setAnalytics] = useState<StudyAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<PendingDelete | null>(null);

  // Plan create form
  const [planTitle, setPlanTitle] = useState("");
  const [planDate, setPlanDate] = useState(() => getLocalDateString());
  const [planMinutes, setPlanMinutes] = useState("60");
  const [planType, setPlanType] = useState<PlanType>("daily");
  const [planSubId, setPlanSubId] = useState("");
  const [planTopicId, setPlanTopicId] = useState("");

  // Edit plan modal
  const [editingPlan, setEditingPlan] = useState<StudyPlan | null>(null);
  const [ePlanTitle, setEPlanTitle] = useState("");
  const [ePlanDate, setEPlanDate] = useState("");
  const [ePlanMinutes, setEPlanMinutes] = useState("60");
  const [ePlanType, setEPlanType] = useState<PlanType>("daily");
  const [ePlanStatus, setEPlanStatus] = useState<PlanStatus>("planned");
  const [ePlanSubId, setEPlanSubId] = useState("");
  const [ePlanNotes, setEPlanNotes] = useState("");

  // Session create form
  const [sesSubId, setSesSubId] = useState("");
  const [sesTopicId, setSesTopicId] = useState("");
  const [sesDate, setSesDate] = useState(() => getLocalDateString());
  const [sesMinutes, setSesMinutes] = useState("45");
  const [sesFocus, setSesFocus] = useState("4");
  const [sesNotes, setSesNotes] = useState("");

  // Edit session modal
  const [editingSession, setEditingSession] = useState<StudySession | null>(null);
  const [eSesSubId, setESesSubId] = useState("");
  const [eSesTopicId, setESesTopicId] = useState("");
  const [eSesDate, setESesDate] = useState("");
  const [eSesMinutes, setESesMinutes] = useState("45");
  const [eSesFocus, setESesFocus] = useState("4");
  const [eSesNotes, setESesNotes] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, t, p, ses, w, rev, an] = await Promise.all([
        apiFetch<Subject[]>("/api/v1/academics/subjects"),
        apiFetch<Topic[]>("/api/v1/academics/topics"),
        apiFetch<StudyPlan[]>("/api/v1/study/plans"),
        apiFetch<StudySession[]>("/api/v1/study/sessions"),
        apiFetch<WeakTopicItem[]>("/api/v1/study/weak-topics"),
        apiFetch<WeakTopicItem[]>("/api/v1/study/revision-suggestions"),
        apiFetch<StudyAnalytics>("/api/v1/study/analytics"),
      ]);
      setSubjects(s);
      setTopics(t);
      setPlans(p);
      setSessions(ses);
      setWeakTopics(w);
      setRevisions(rev);
      setAnalytics(an);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load study data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const subjectName = (id: number | null) =>
    subjects.find((s) => s.id === id)?.name || "General";

  const topicName = (id: number | null): string | null => {
    if (id === null) return null;
    return topics.find((t) => t.id === id)?.title || null;
  };

  const addPlan = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/study/plans", {
        method: "POST",
        body: JSON.stringify({
          title: planTitle.trim(),
          scheduled_date: planDate,
          planned_minutes: Number(planMinutes),
          plan_type: planType,
          subject_id: planSubId ? Number(planSubId) : null,
          topic_id: planTopicId ? Number(planTopicId) : null,
        }),
      });
      setPlanTitle("");
      setNotice("Study plan created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create study plan.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditPlan = (p: StudyPlan) => {
    setEditingPlan(p);
    setEPlanTitle(p.title);
    setEPlanDate(p.scheduled_date);
    setEPlanMinutes(String(p.planned_minutes));
    setEPlanType(p.plan_type);
    setEPlanStatus(p.status);
    setEPlanSubId(p.subject_id ? String(p.subject_id) : "");
    setEPlanNotes(p.notes || "");
  };

  const saveEditPlan = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingPlan || submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch(`/api/v1/study/plans/${editingPlan.id}`, {
        method: "PUT",
        body: JSON.stringify({
          title: ePlanTitle.trim(),
          scheduled_date: ePlanDate,
          planned_minutes: Number(ePlanMinutes),
          plan_type: ePlanType,
          status: ePlanStatus,
          subject_id: ePlanSubId ? Number(ePlanSubId) : null,
          notes: ePlanNotes.trim() || null,
        }),
      });
      setEditingPlan(null);
      setNotice("Study plan updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update study plan.");
    } finally {
      setSubmitting(false);
    }
  };

  const setPlanStatus = async (id: number, status: PlanStatus) => {
    try {
      await apiFetch(`/api/v1/study/plans/${id}`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update study plan.");
    }
  };

  const addSession = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      const dur = Number(sesMinutes);
      if (!Number.isFinite(dur) || dur < 1 || dur > 1440) {
        setError("Duration must be between 1 and 1440 minutes.");
        setSubmitting(false);
        return;
      }
      const { started_at, ended_at } = buildSessionTimestamps(sesDate, dur);
      await apiFetch("/api/v1/study/sessions", {
        method: "POST",
        body: JSON.stringify({
          subject_id: sesSubId ? Number(sesSubId) : null,
          topic_id: sesTopicId ? Number(sesTopicId) : null,
          started_at,
          ended_at,
          duration_minutes: dur,
          focus_rating: Number(sesFocus),
          notes: sesNotes.trim() || null,
        }),
      });
      setSesNotes("");
      setSesDate(getLocalDateString());
      setNotice("Study session logged.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Failed to log study session.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditSession = (s: StudySession) => {
    setEditingSession(s);
    setESesSubId(s.subject_id ? String(s.subject_id) : "");
    setESesTopicId(s.topic_id ? String(s.topic_id) : "");
    setESesDate(isoToLocalDateString(s.started_at));
    setESesMinutes(String(s.duration_minutes));
    setESesFocus(s.focus_rating ? String(s.focus_rating) : "4");
    setESesNotes(s.notes || "");
  };

  const saveEditSession = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingSession || submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      const dur = Number(eSesMinutes);
      if (!Number.isFinite(dur) || dur < 1 || dur > 1440) {
        setError("Duration must be between 1 and 1440 minutes.");
        setSubmitting(false);
        return;
      }
      const payload: Record<string, unknown> = {
        subject_id: eSesSubId ? Number(eSesSubId) : null,
        topic_id: eSesTopicId ? Number(eSesTopicId) : null,
        duration_minutes: dur,
        focus_rating: Number(eSesFocus),
        notes: eSesNotes.trim() || null,
      };
      // Only update timestamps when the user actually changed the date or duration,
      // preserving the original timestamps when untouched.
      const originalDate = isoToLocalDateString(editingSession.started_at);
      if (eSesDate !== originalDate || dur !== editingSession.duration_minutes) {
        const { started_at, ended_at } =
          eSesDate !== originalDate
            ? buildSessionTimestamps(eSesDate, dur)
            : {
                started_at: editingSession.started_at,
                ended_at: new Date(
                  new Date(editingSession.started_at).getTime() + dur * 60 * 1000
                ).toISOString(),
              };
        payload.started_at = started_at;
        payload.ended_at = ended_at;
      }

      await apiFetch(`/api/v1/study/sessions/${editingSession.id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setEditingSession(null);
      setNotice("Study session updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Failed to update study session.");
    } finally {
      setSubmitting(false);
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete || submitting) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(pendingDelete.url, { method: "DELETE" });
      setNotice(pendingDelete.successMsg);
      setPendingDelete(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
      setPendingDelete(null);
    } finally {
      setSubmitting(false);
    }
  };

  const chartData = analytics
    ? [
        { name: "Planned", count: analytics.planned_tasks },
        { name: "Completed", count: analytics.completed_tasks },
        { name: "Pending", count: analytics.pending_tasks },
      ]
    : [];

  return (
    <div>
      <PageHeader
        title="Study Planner"
        subtitle="Plan daily & weekly sessions, track progress, and target weak topics."
      />
      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      <div className="tabs">
        <button type="button" className={`tab-btn ${tab === "planner" ? "active" : ""}`} onClick={() => setTab("planner")}>
          Planner ({plans.length})
        </button>
        <button type="button" className={`tab-btn ${tab === "sessions" ? "active" : ""}`} onClick={() => setTab("sessions")}>
          Sessions ({sessions.length})
        </button>
        <button type="button" className={`tab-btn ${tab === "insights" ? "active" : ""}`} onClick={() => setTab("insights")}>
          Weak Topics & Analytics
        </button>
      </div>

      {loading ? (
        <LoadingState />
      ) : tab === "planner" ? (
        <div className="stack" style={{ gap: 18 }}>
          <form className="card grid grid-3" onSubmit={addPlan}>
            <input className="input" required placeholder="Study task title" value={planTitle} onChange={(e) => setPlanTitle(e.target.value)} />
            <input className="input" type="date" required value={planDate} onChange={(e) => setPlanDate(e.target.value)} />
            <input className="input" type="number" min="1" max="1440" required placeholder="Minutes" value={planMinutes} onChange={(e) => setPlanMinutes(e.target.value)} />
            <select className="select" value={planType} onChange={(e) => setPlanType(e.target.value as PlanType)}>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="revision">Revision</option>
            </select>
            <select className="select" value={planSubId} onChange={(e) => setPlanSubId(e.target.value)}>
              <option value="">General subject</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <select className="select" value={planTopicId} onChange={(e) => setPlanTopicId(e.target.value)}>
              <option value="">Optional topic</option>
              {topics
                .filter((t) => !planSubId || t.subject_id === Number(planSubId))
                .map((t) => (
                  <option key={t.id} value={t.id}>{t.title}</option>
                ))}
            </select>
            <div>
              <button className="btn btn-primary" type="submit" disabled={submitting}>
                <Plus size={15} /> Add Plan
              </button>
            </div>
          </form>

          <div className="card">
            {plans.length === 0 ? (
              <EmptyState message="No study plans scheduled yet." />
            ) : (
              <>
                <div className="table-wrap planner-table-desktop">
                  <table>
                    <thead>
                      <tr>
                        <th>Task</th>
                        <th>Type</th>
                        <th>Subject</th>
                        <th>Date</th>
                        <th>Minutes</th>
                        <th>Status</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {plans.map((p) => (
                        <tr key={p.id}>
                          <td style={{ fontWeight: 600 }}>{p.title}</td>
                          <td><Badge tone="info">{p.plan_type}</Badge></td>
                          <td>{subjectName(p.subject_id)}</td>
                          <td>{formatDate(p.scheduled_date)}</td>
                          <td>{p.planned_minutes}m</td>
                          <td>
                            <Badge tone={p.status === "completed" ? "success" : p.status === "skipped" ? "neutral" : "warning"}>
                              {p.status.replace("_", " ")}
                            </Badge>
                          </td>
                          <td>
                            <div className="row">
                              <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEditPlan(p)}>
                                <Pencil size={13} /> Edit
                              </button>
                              {p.status !== "completed" && (
                                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPlanStatus(p.id, "completed")}>
                                  <CheckCircle2 size={13} /> Complete
                                </button>
                              )}
                              <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                onClick={() =>
                                  setPendingDelete({
                                    url: `/api/v1/study/plans/${p.id}`,
                                    label: `Delete study plan "${p.title}"?`,
                                    successMsg: "Study plan deleted.",
                                  })
                                }
                              >
                                <Trash2 size={13} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="planner-cards-mobile">
                  {plans.map((p) => (
                    <div key={p.id} className="planner-mobile-card">
                      <div className="row-between" style={{ marginBottom: 6 }}>
                        <strong style={{ fontSize: 14 }}>{p.title}</strong>
                        <Badge tone={p.status === "completed" ? "success" : p.status === "skipped" ? "neutral" : "warning"}>
                          {p.status.replace("_", " ")}
                        </Badge>
                      </div>
                      <div className="row" style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10, gap: 6 }}>
                        <Badge tone="info">{p.plan_type}</Badge>
                        <span>{subjectName(p.subject_id)}</span>
                        <span>· {formatDate(p.scheduled_date)}</span>
                        <span>· {p.planned_minutes}m</span>
                      </div>
                      <div className="row">
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEditPlan(p)}>
                          <Pencil size={13} /> Edit
                        </button>
                        {p.status !== "completed" && (
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPlanStatus(p.id, "completed")}>
                            <CheckCircle2 size={13} /> Complete
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() =>
                            setPendingDelete({
                              url: `/api/v1/study/plans/${p.id}`,
                              label: `Delete study plan "${p.title}"?`,
                              successMsg: "Study plan deleted.",
                            })
                          }
                          aria-label={`Delete study plan ${p.title}`}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      ) : tab === "sessions" ? (
        <div className="grid grid-2" style={{ alignItems: "start" }}>
          <form className="card stack" onSubmit={addSession}>
            <h2 className="card-title">Log Study Session</h2>
            <select
              className="select"
              value={sesSubId}
              onChange={(e) => {
                const nextSub = e.target.value;
                setSesSubId(nextSub);
                if (
                  nextSub &&
                  sesTopicId &&
                  topics.find((t) => t.id === Number(sesTopicId))?.subject_id !== Number(nextSub)
                ) {
                  setSesTopicId("");
                }
              }}
            >
              <option value="">General subject</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <select className="select" value={sesTopicId} onChange={(e) => setSesTopicId(e.target.value)}>
              <option value="">Optional topic</option>
              {topics
                .filter((t) => !sesSubId || t.subject_id === Number(sesSubId))
                .map((t) => (
                  <option key={t.id} value={t.id}>{t.title}</option>
                ))}
            </select>
            <div className="field">
              <label className="label">Study date</label>
              <input
                className="input"
                type="date"
                required
                value={sesDate}
                onChange={(e) => setSesDate(e.target.value)}
              />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Duration (minutes)</label>
                <input className="input" type="number" min="1" max="1440" required value={sesMinutes} onChange={(e) => setSesMinutes(e.target.value)} />
              </div>
              <div className="field">
                <label className="label">Focus rating</label>
                <select className="select" value={sesFocus} onChange={(e) => setSesFocus(e.target.value)}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}/5</option>
                  ))}
                </select>
              </div>
            </div>
            <textarea className="textarea" placeholder="What did you cover?" value={sesNotes} onChange={(e) => setSesNotes(e.target.value)} />
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <Clock size={15} /> Log Session
            </button>
          </form>

          <div className="card">
            <h2 className="card-title">Study History</h2>
            {sessions.length === 0 ? (
              <EmptyState message="No study sessions logged yet." />
            ) : (
              <div className="stack" style={{ gap: 10 }}>
                {sessions.map((s) => {
                  const linkedTopic = topicName(s.topic_id);
                  return (
                    <div key={s.id} className="row-between" style={{ padding: "10px 12px", background: "var(--surface-muted)", borderRadius: 10 }}>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: 14, overflowWrap: "anywhere" }}>
                          {subjectName(s.subject_id)}
                          {linkedTopic ? ` — ${linkedTopic}` : ""} · {s.duration_minutes} mins
                        </div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                          {formatDate(s.started_at)} {s.focus_rating ? `· Focus ${s.focus_rating}/5` : ""}
                        </div>
                        {s.notes && (
                          <div style={{ fontSize: 12, marginTop: 4, overflowWrap: "anywhere" }}>
                            {s.notes}
                          </div>
                        )}
                      </div>
                      <div className="row">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openEditSession(s)}
                          aria-label={`Edit study session on ${formatDate(s.started_at)}`}
                        >
                          <Pencil size={13} /> Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() =>
                            setPendingDelete({
                              url: `/api/v1/study/sessions/${s.id}`,
                              label: "Delete this study session?",
                              successMsg: "Session deleted.",
                            })
                          }
                          aria-label={`Delete study session on ${formatDate(s.started_at)}`}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="stack" style={{ gap: 18 }}>
          {analytics && (
            <div className="grid grid-4">
              <StatCard label="Total Study Hours" value={`${analytics.total_study_hours} h`} hint={`${analytics.total_study_minutes} min total`} icon={<Clock size={20} />} tone="primary" />
              <StatCard label="Last 7 Days" value={`${analytics.last_7_days_hours} h`} icon={<Clock size={20} />} tone="info" />
              <StatCard label="Topic Completion" value={`${analytics.topic_completion_percentage}%`} hint={`${analytics.completed_topics}/${analytics.total_topics} topics`} icon={<CheckCircle2 size={20} />} tone="success" />
              <StatCard label="Avg Focus" value={analytics.average_focus_rating ? `${analytics.average_focus_rating}/5` : "—"} icon={<Target size={20} />} tone="warning" />
            </div>
          )}

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">Task Breakdown</h2>
              <div style={{ width: "100%", height: 230 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 12, left: -16, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e7f0" />
                    <XAxis dataKey="name" fontSize={12} interval={0} />
                    <YAxis allowDecimals={false} fontSize={12} width={38} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#4f46e5" radius={[6, 6, 0, 0]} maxBarSize={48} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h2 className="card-title">Weak Topics ({weakTopics.length})</h2>
              {weakTopics.length === 0 ? (
                <EmptyState message="No weak topics detected right now." />
              ) : (
                <div className="stack" style={{ gap: 10 }}>
                  {weakTopics.map((w) => (
                    <div key={w.topic_id} className="row-between" style={{ padding: "10px 12px", background: "var(--warning-soft)", borderRadius: 10 }}>
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 14 }}>{w.title}</div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{w.subject_name} · {w.reason}</div>
                      </div>
                      <Badge tone="warning">{w.status.replace("_", " ")}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="card">
            <h2 className="card-title">Revision Suggestions ({revisions.length})</h2>
            {revisions.length === 0 ? (
              <EmptyState message="All caught up on revisions." />
            ) : (
              <div className="grid grid-3">
                {revisions.map((r) => (
                  <div key={r.topic_id} style={{ padding: "12px", background: "var(--surface-muted)", borderRadius: 10 }}>
                    <div style={{ fontWeight: 600, fontSize: 14 }}>{r.title}</div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>{r.subject_name}</div>
                    <div style={{ fontSize: 12, marginTop: 6 }}>{r.reason}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {editingPlan && (
        <Modal title="Edit Study Plan" onClose={() => setEditingPlan(null)}>
          <form className="stack" onSubmit={saveEditPlan}>
            <div className="field">
              <label className="label">Task Title</label>
              <input className="input" required value={ePlanTitle} onChange={(e) => setEPlanTitle(e.target.value)} />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Date</label>
                <input className="input" required type="date" value={ePlanDate} onChange={(e) => setEPlanDate(e.target.value)} />
              </div>
              <div className="field">
                <label className="label">Minutes</label>
                <input className="input" required type="number" min="1" max="1440" value={ePlanMinutes} onChange={(e) => setEPlanMinutes(e.target.value)} />
              </div>
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Type</label>
                <select className="select" value={ePlanType} onChange={(e) => setEPlanType(e.target.value as PlanType)}>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="revision">Revision</option>
                </select>
              </div>
              <div className="field">
                <label className="label">Status</label>
                <select className="select" value={ePlanStatus} onChange={(e) => setEPlanStatus(e.target.value as PlanStatus)}>
                  <option value="planned">Planned</option>
                  <option value="in_progress">In progress</option>
                  <option value="completed">Completed</option>
                  <option value="skipped">Skipped</option>
                </select>
              </div>
            </div>
            <div className="field">
              <label className="label">Subject</label>
              <select className="select" value={ePlanSubId} onChange={(e) => setEPlanSubId(e.target.value)}>
                <option value="">General subject</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label className="label">Notes</label>
              <textarea className="textarea" value={ePlanNotes} onChange={(e) => setEPlanNotes(e.target.value)} />
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditingPlan(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {editingSession && (
        <Modal title="Edit Study Session" onClose={() => setEditingSession(null)}>
          <form className="stack" onSubmit={saveEditSession}>
            <div className="field">
              <label className="label">Subject</label>
              <select
                className="select"
                value={eSesSubId}
                onChange={(e) => {
                  const nextSub = e.target.value;
                  setESesSubId(nextSub);
                  if (
                    nextSub &&
                    eSesTopicId &&
                    topics.find((t) => t.id === Number(eSesTopicId))?.subject_id !== Number(nextSub)
                  ) {
                    setESesTopicId("");
                  }
                }}
              >
                <option value="">General subject</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label className="label">Topic</label>
              <select className="select" value={eSesTopicId} onChange={(e) => setESesTopicId(e.target.value)}>
                <option value="">No topic</option>
                {topics
                  .filter((t) => !eSesSubId || t.subject_id === Number(eSesSubId))
                  .map((t) => (
                    <option key={t.id} value={t.id}>{t.title}</option>
                  ))}
              </select>
            </div>
            <div className="field">
              <label className="label">Study date</label>
              <input className="input" required type="date" value={eSesDate} onChange={(e) => setESesDate(e.target.value)} />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Duration (minutes)</label>
                <input className="input" required type="number" min="1" max="1440" value={eSesMinutes} onChange={(e) => setESesMinutes(e.target.value)} />
              </div>
              <div className="field">
                <label className="label">Focus rating</label>
                <select className="select" value={eSesFocus} onChange={(e) => setESesFocus(e.target.value)}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}/5</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="field">
              <label className="label">Notes</label>
              <textarea className="textarea" value={eSesNotes} onChange={(e) => setESesNotes(e.target.value)} />
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditingSession(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {pendingDelete && (
        <ConfirmModal
          title="Confirm deletion"
          message={pendingDelete.label}
          confirmLabel="Delete"
          busy={submitting}
          onConfirm={confirmDelete}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  );
}
