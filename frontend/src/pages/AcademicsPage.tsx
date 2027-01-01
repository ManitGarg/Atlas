import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, Pencil, Plus, Trash2 } from "lucide-react";
import {
  Badge,
  ConfirmModal,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Modal,
  PageHeader,
  SuccessBanner,
  formatDate,
  toDateTimeLocal,
} from "../components/Ui";
import { apiFetch, ApiError } from "../lib/api";
import type {
  Assignment,
  AssignmentPriority,
  AssignmentStatus,
  AttendanceRecord,
  AttendanceStatus,
  AttendanceSubjectSummary,
  Exam,
  Subject,
  Topic,
  TopicStatus,
} from "../types/api";

type Tab = "subjects" | "topics" | "assignments" | "exams" | "attendance";

interface PendingDelete {
  url: string;
  label: string;
  successMsg: string;
}

export function AcademicsPage() {
  const [tab, setTab] = useState<Tab>("subjects");
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [attendance, setAttendance] = useState<AttendanceRecord[]>([]);
  const [attSummary, setAttSummary] = useState<AttendanceSubjectSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<PendingDelete | null>(null);

  // Create forms
  const [subName, setSubName] = useState("");
  const [subCode, setSubCode] = useState("");
  const [subInstructor, setSubInstructor] = useState("");
  const [subCredits, setSubCredits] = useState("");

  const [topSubId, setTopSubId] = useState("");
  const [topTitle, setTopTitle] = useState("");
  const [topConf, setTopConf] = useState("3");

  const [asgSubId, setAsgSubId] = useState("");
  const [asgTitle, setAsgTitle] = useState("");
  const [asgDue, setAsgDue] = useState("");
  const [asgPriority, setAsgPriority] = useState<AssignmentPriority>("medium");

  const [exSubId, setExSubId] = useState("");
  const [exTitle, setExTitle] = useState("");
  const [exDate, setExDate] = useState("");
  const [exLocation, setExLocation] = useState("");

  const [attSubId, setAttSubId] = useState("");
  const [attDate, setAttDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [attStatus, setAttStatus] = useState<AttendanceStatus>("present");

  // Edit modals
  const [editingSubject, setEditingSubject] = useState<Subject | null>(null);
  const [eSubName, setESubName] = useState("");
  const [eSubCode, setESubCode] = useState("");
  const [eSubInstructor, setESubInstructor] = useState("");
  const [eSubSemester, setESubSemester] = useState("");
  const [eSubCredits, setESubCredits] = useState("");

  const [editingAssignment, setEditingAssignment] = useState<Assignment | null>(null);
  const [eAsgTitle, setEAsgTitle] = useState("");
  const [eAsgSubId, setEAsgSubId] = useState("");
  const [eAsgDue, setEAsgDue] = useState("");
  const [eAsgPriority, setEAsgPriority] = useState<AssignmentPriority>("medium");
  const [eAsgStatus, setEAsgStatus] = useState<AssignmentStatus>("pending");
  const [eAsgDesc, setEAsgDesc] = useState("");

  const [editingExam, setEditingExam] = useState<Exam | null>(null);
  const [eExTitle, setEExTitle] = useState("");
  const [eExSubId, setEExSubId] = useState("");
  const [eExDate, setEExDate] = useState("");
  const [eExLocation, setEExLocation] = useState("");
  const [eExNotes, setEExNotes] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, t, a, e, att, sum] = await Promise.all([
        apiFetch<Subject[]>("/api/v1/academics/subjects"),
        apiFetch<Topic[]>("/api/v1/academics/topics"),
        apiFetch<Assignment[]>("/api/v1/academics/assignments"),
        apiFetch<Exam[]>("/api/v1/academics/exams"),
        apiFetch<AttendanceRecord[]>("/api/v1/academics/attendance"),
        apiFetch<AttendanceSubjectSummary[]>("/api/v1/academics/attendance/summary"),
      ]);
      setSubjects(s);
      setTopics(t);
      setAssignments(a);
      setExams(e);
      setAttendance(att);
      setAttSummary(sum);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load academics data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const subjectName = (id: number | null) =>
    subjects.find((s) => s.id === id)?.name || "General";

  const addSubject = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/academics/subjects", {
        method: "POST",
        body: JSON.stringify({
          name: subName.trim(),
          code: subCode.trim() || null,
          instructor: subInstructor.trim() || null,
          credits: subCredits || null,
        }),
      });
      setSubName("");
      setSubCode("");
      setSubInstructor("");
      setSubCredits("");
      setNotice("Subject added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add subject.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditSubject = (s: Subject) => {
    setEditingSubject(s);
    setESubName(s.name);
    setESubCode(s.code || "");
    setESubInstructor(s.instructor || "");
    setESubSemester(s.semester || "");
    setESubCredits(s.credits || "");
  };

  const saveEditSubject = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingSubject || submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch(`/api/v1/academics/subjects/${editingSubject.id}`, {
        method: "PUT",
        body: JSON.stringify({
          name: eSubName.trim(),
          code: eSubCode.trim() || null,
          instructor: eSubInstructor.trim() || null,
          semester: eSubSemester.trim() || null,
          credits: eSubCredits || null,
        }),
      });
      setEditingSubject(null);
      setNotice("Subject updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update subject.");
    } finally {
      setSubmitting(false);
    }
  };

  const addTopic = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (!topSubId) return setError("Select a subject first.");
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/academics/topics", {
        method: "POST",
        body: JSON.stringify({
          subject_id: Number(topSubId),
          title: topTitle.trim(),
          confidence_level: Number(topConf),
        }),
      });
      setTopTitle("");
      setNotice("Topic added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add topic.");
    } finally {
      setSubmitting(false);
    }
  };

  const updateTopic = async (id: number, patch: { status?: TopicStatus; confidence_level?: number }) => {
    try {
      await apiFetch(`/api/v1/academics/topics/${id}`, {
        method: "PUT",
        body: JSON.stringify(patch),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update topic.");
    }
  };

  const addAssignment = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/academics/assignments", {
        method: "POST",
        body: JSON.stringify({
          subject_id: asgSubId ? Number(asgSubId) : null,
          title: asgTitle.trim(),
          due_date: asgDue ? new Date(asgDue).toISOString() : null,
          priority: asgPriority,
        }),
      });
      setAsgTitle("");
      setAsgDue("");
      setNotice("Assignment added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add assignment.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditAssignment = (a: Assignment) => {
    setEditingAssignment(a);
    setEAsgTitle(a.title);
    setEAsgSubId(a.subject_id ? String(a.subject_id) : "");
    setEAsgDue(toDateTimeLocal(a.due_date));
    setEAsgPriority(a.priority);
    setEAsgStatus(a.status);
    setEAsgDesc(a.description || "");
  };

  const saveEditAssignment = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingAssignment || submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch(`/api/v1/academics/assignments/${editingAssignment.id}`, {
        method: "PUT",
        body: JSON.stringify({
          title: eAsgTitle.trim(),
          subject_id: eAsgSubId ? Number(eAsgSubId) : null,
          due_date: eAsgDue ? new Date(eAsgDue).toISOString() : null,
          priority: eAsgPriority,
          status: eAsgStatus,
          description: eAsgDesc.trim() || null,
        }),
      });
      setEditingAssignment(null);
      setNotice("Assignment updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update assignment.");
    } finally {
      setSubmitting(false);
    }
  };

  const addExam = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/academics/exams", {
        method: "POST",
        body: JSON.stringify({
          subject_id: exSubId ? Number(exSubId) : null,
          title: exTitle.trim(),
          exam_date: new Date(exDate).toISOString(),
          location: exLocation.trim() || null,
        }),
      });
      setExTitle("");
      setExDate("");
      setExLocation("");
      setNotice("Exam scheduled.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to schedule exam.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditExam = (ex: Exam) => {
    setEditingExam(ex);
    setEExTitle(ex.title);
    setEExSubId(ex.subject_id ? String(ex.subject_id) : "");
    setEExDate(toDateTimeLocal(ex.exam_date));
    setEExLocation(ex.location || "");
    setEExNotes(ex.syllabus_notes || "");
  };

  const saveEditExam = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingExam || submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch(`/api/v1/academics/exams/${editingExam.id}`, {
        method: "PUT",
        body: JSON.stringify({
          title: eExTitle.trim(),
          subject_id: eExSubId ? Number(eExSubId) : null,
          exam_date: new Date(eExDate).toISOString(),
          location: eExLocation.trim() || null,
          syllabus_notes: eExNotes.trim() || null,
        }),
      });
      setEditingExam(null);
      setNotice("Exam updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update exam.");
    } finally {
      setSubmitting(false);
    }
  };

  const addAttendance = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (!attSubId) return setError("Select a subject first.");
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/academics/attendance", {
        method: "POST",
        body: JSON.stringify({
          subject_id: Number(attSubId),
          attendance_date: attDate,
          status: attStatus,
        }),
      });
      setNotice("Attendance recorded.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record attendance.");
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

  return (
    <div>
      <PageHeader
        title="Academics"
        subtitle="Track subjects, syllabus topics, assignments, exams, and attendance."
      />
      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      <div className="tabs">
        {(["subjects", "topics", "assignments", "exams", "attendance"] as Tab[]).map((t) => (
          <button
            key={t}
            type="button"
            className={`tab-btn ${tab === t ? "active" : ""}`}
            onClick={() => setTab(t)}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingState />
      ) : tab === "subjects" ? (
        <div className="grid grid-2" style={{ alignItems: "start" }}>
          <form className="card stack" onSubmit={addSubject}>
            <h2 className="card-title">Add Subject</h2>
            <input className="input" required placeholder="Subject name" value={subName} onChange={(e) => setSubName(e.target.value)} />
            <div className="grid grid-2">
              <input className="input" placeholder="Code (e.g. CS301)" value={subCode} onChange={(e) => setSubCode(e.target.value)} />
              <input className="input" type="number" step="0.5" min="0.5" placeholder="Credits" value={subCredits} onChange={(e) => setSubCredits(e.target.value)} />
            </div>
            <input className="input" placeholder="Instructor" value={subInstructor} onChange={(e) => setSubInstructor(e.target.value)} />
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <Plus size={15} /> {submitting ? "Saving..." : "Create Subject"}
            </button>
          </form>
          <div className="card">
            <h2 className="card-title">Your Subjects ({subjects.length})</h2>
            {subjects.length === 0 ? (
              <EmptyState message="No subjects yet." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Code</th>
                      <th>Credits</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {subjects.map((s) => (
                      <tr key={s.id}>
                        <td style={{ fontWeight: 600 }}>{s.name}</td>
                        <td>{s.code || "—"}</td>
                        <td>{s.credits || "—"}</td>
                        <td>
                          <div className="row">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => openEditSubject(s)}
                              aria-label={`Edit ${s.name}`}
                            >
                              <Pencil size={13} /> Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                setPendingDelete({
                                  url: `/api/v1/academics/subjects/${s.id}`,
                                  label: `Delete subject "${s.name}"? Linked topics and attendance records will also be removed.`,
                                  successMsg: "Subject deleted.",
                                })
                              }
                              aria-label={`Delete ${s.name}`}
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
            )}
          </div>
        </div>
      ) : tab === "topics" ? (
        <div className="stack" style={{ gap: 18 }}>
          <form className="card row" onSubmit={addTopic}>
            <select className="select" style={{ maxWidth: 220 }} required value={topSubId} onChange={(e) => setTopSubId(e.target.value)}>
              <option value="">Select subject...</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input className="input" style={{ flex: 1, minWidth: 180 }} required placeholder="Topic title" value={topTitle} onChange={(e) => setTopTitle(e.target.value)} />
            <select className="select" style={{ maxWidth: 140 }} value={topConf} onChange={(e) => setTopConf(e.target.value)}>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>Conf: {n}/5</option>
              ))}
            </select>
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <Plus size={15} /> Add
            </button>
          </form>
          <div className="card">
            {topics.length === 0 ? (
              <EmptyState message="No syllabus topics yet." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Topic</th>
                      <th>Subject</th>
                      <th>Status</th>
                      <th>Confidence</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {topics.map((t) => (
                      <tr key={t.id}>
                        <td style={{ fontWeight: 600 }}>{t.title}</td>
                        <td>{subjectName(t.subject_id)}</td>
                        <td>
                          <select
                            className="select"
                            style={{ padding: "5px 8px", fontSize: 12, maxWidth: 150 }}
                            value={t.status}
                            onChange={(e) => updateTopic(t.id, { status: e.target.value as TopicStatus })}
                          >
                            <option value="not_started">Not started</option>
                            <option value="in_progress">In progress</option>
                            <option value="completed">Completed</option>
                            <option value="needs_revision">Needs revision</option>
                          </select>
                        </td>
                        <td>
                          <select
                            className="select"
                            style={{ padding: "5px 8px", fontSize: 12, maxWidth: 90 }}
                            value={t.confidence_level ?? 3}
                            onChange={(e) => updateTopic(t.id, { confidence_level: Number(e.target.value) })}
                          >
                            {[1, 2, 3, 4, 5].map((n) => (
                              <option key={n} value={n}>{n}/5</option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() =>
                              setPendingDelete({
                                url: `/api/v1/academics/topics/${t.id}`,
                                label: `Delete topic "${t.title}"?`,
                                successMsg: "Topic deleted.",
                              })
                            }
                          >
                            <Trash2 size={13} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : tab === "assignments" ? (
        <div className="stack" style={{ gap: 18 }}>
          <form className="card row" onSubmit={addAssignment}>
            <input className="input" style={{ flex: 1, minWidth: 180 }} required placeholder="Assignment title" value={asgTitle} onChange={(e) => setAsgTitle(e.target.value)} />
            <select className="select" style={{ maxWidth: 180 }} value={asgSubId} onChange={(e) => setAsgSubId(e.target.value)}>
              <option value="">General</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input className="input" style={{ maxWidth: 200 }} type="datetime-local" value={asgDue} onChange={(e) => setAsgDue(e.target.value)} />
            <select className="select" style={{ maxWidth: 130 }} value={asgPriority} onChange={(e) => setAsgPriority(e.target.value as AssignmentPriority)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <Plus size={15} /> Add
            </button>
          </form>
          <div className="card">
            {assignments.length === 0 ? (
              <EmptyState message="No assignments yet." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Title</th>
                      <th>Subject</th>
                      <th>Due</th>
                      <th>Priority</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {assignments.map((a) => (
                      <tr key={a.id}>
                        <td style={{ fontWeight: 600 }}>{a.title}</td>
                        <td>{subjectName(a.subject_id)}</td>
                        <td>{formatDate(a.due_date)}</td>
                        <td>
                          <Badge tone={a.priority === "high" ? "danger" : a.priority === "medium" ? "warning" : "neutral"}>
                            {a.priority}
                          </Badge>
                        </td>
                        <td>
                          <Badge tone={a.status === "completed" ? "success" : "info"}>
                            {a.status.replace("_", " ")}
                          </Badge>
                        </td>
                        <td>
                          <div className="row">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => openEditAssignment(a)}
                            >
                              <Pencil size={13} /> Edit
                            </button>
                            {a.status !== "completed" && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={async () => {
                                  await apiFetch(`/api/v1/academics/assignments/${a.id}/complete`, { method: "POST" });
                                  await loadAll();
                                }}
                              >
                                <CheckCircle2 size={13} /> Done
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                setPendingDelete({
                                  url: `/api/v1/academics/assignments/${a.id}`,
                                  label: `Delete assignment "${a.title}"?`,
                                  successMsg: "Assignment deleted.",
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
            )}
          </div>
        </div>
      ) : tab === "exams" ? (
        <div className="stack" style={{ gap: 18 }}>
          <form className="card row" onSubmit={addExam}>
            <input className="input" style={{ flex: 1, minWidth: 180 }} required placeholder="Exam title" value={exTitle} onChange={(e) => setExTitle(e.target.value)} />
            <select className="select" style={{ maxWidth: 180 }} value={exSubId} onChange={(e) => setExSubId(e.target.value)}>
              <option value="">General</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input className="input" style={{ maxWidth: 210 }} required type="datetime-local" value={exDate} onChange={(e) => setExDate(e.target.value)} />
            <input className="input" style={{ maxWidth: 160 }} placeholder="Location" value={exLocation} onChange={(e) => setExLocation(e.target.value)} />
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <Plus size={15} /> Schedule
            </button>
          </form>
          <div className="card">
            {exams.length === 0 ? (
              <EmptyState message="No exams scheduled." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Exam</th>
                      <th>Subject</th>
                      <th>Date</th>
                      <th>Location</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {exams.map((ex) => (
                      <tr key={ex.id}>
                        <td style={{ fontWeight: 600 }}>{ex.title}</td>
                        <td>{subjectName(ex.subject_id)}</td>
                        <td>{formatDate(ex.exam_date)}</td>
                        <td>{ex.location || "—"}</td>
                        <td>
                          <div className="row">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => openEditExam(ex)}
                            >
                              <Pencil size={13} /> Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                setPendingDelete({
                                  url: `/api/v1/academics/exams/${ex.id}`,
                                  label: `Delete exam "${ex.title}"?`,
                                  successMsg: "Exam deleted.",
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
            )}
          </div>
        </div>
      ) : (
        <div className="stack" style={{ gap: 18 }}>
          <form className="card row" onSubmit={addAttendance}>
            <select className="select" style={{ maxWidth: 220 }} required value={attSubId} onChange={(e) => setAttSubId(e.target.value)}>
              <option value="">Select subject...</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input className="input" style={{ maxWidth: 170 }} type="date" required value={attDate} onChange={(e) => setAttDate(e.target.value)} />
            <select className="select" style={{ maxWidth: 140 }} value={attStatus} onChange={(e) => setAttStatus(e.target.value as AttendanceStatus)}>
              <option value="present">Present</option>
              <option value="absent">Absent</option>
              <option value="excused">Excused</option>
            </select>
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <Plus size={15} /> Record
            </button>
          </form>

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">Subject Attendance Summary</h2>
              {attSummary.length === 0 ? (
                <EmptyState message="Add subjects to track attendance." />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Subject</th>
                        <th>Present</th>
                        <th>Absent</th>
                        <th>Excused</th>
                        <th>%</th>
                      </tr>
                    </thead>
                    <tbody>
                      {attSummary.map((r) => (
                        <tr key={r.subject_id}>
                          <td style={{ fontWeight: 600 }}>{r.subject_name}</td>
                          <td>{r.present}</td>
                          <td>{r.absent}</td>
                          <td>{r.excused}</td>
                          <td>
                            <Badge tone={Number(r.attendance_percentage) >= 75 ? "success" : "danger"}>
                              {r.attendance_percentage}%
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="card">
              <h2 className="card-title">Recent Attendance Log</h2>
              {attendance.length === 0 ? (
                <EmptyState message="No attendance records yet." />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Subject</th>
                        <th>Status</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {attendance.map((rec) => (
                        <tr key={rec.id}>
                          <td>{formatDate(rec.attendance_date)}</td>
                          <td>{subjectName(rec.subject_id)}</td>
                          <td>
                            <Badge tone={rec.status === "present" ? "success" : rec.status === "absent" ? "danger" : "neutral"}>
                              {rec.status}
                            </Badge>
                          </td>
                          <td>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                setPendingDelete({
                                  url: `/api/v1/academics/attendance/${rec.id}`,
                                  label: "Delete this attendance record?",
                                  successMsg: "Record deleted.",
                                })
                              }
                            >
                              <Trash2 size={13} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Edit Subject Modal */}
      {editingSubject && (
        <Modal title="Edit Subject" onClose={() => setEditingSubject(null)}>
          <form className="stack" onSubmit={saveEditSubject}>
            <div className="field">
              <label className="label">Name</label>
              <input className="input" required value={eSubName} onChange={(e) => setESubName(e.target.value)} />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Code</label>
                <input className="input" value={eSubCode} onChange={(e) => setESubCode(e.target.value)} />
              </div>
              <div className="field">
                <label className="label">Credits</label>
                <input className="input" type="number" step="0.5" min="0.5" value={eSubCredits} onChange={(e) => setESubCredits(e.target.value)} />
              </div>
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Instructor</label>
                <input className="input" value={eSubInstructor} onChange={(e) => setESubInstructor(e.target.value)} />
              </div>
              <div className="field">
                <label className="label">Semester</label>
                <input className="input" value={eSubSemester} onChange={(e) => setESubSemester(e.target.value)} />
              </div>
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditingSubject(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Edit Assignment Modal */}
      {editingAssignment && (
        <Modal title="Edit Assignment" onClose={() => setEditingAssignment(null)}>
          <form className="stack" onSubmit={saveEditAssignment}>
            <div className="field">
              <label className="label">Title</label>
              <input className="input" required value={eAsgTitle} onChange={(e) => setEAsgTitle(e.target.value)} />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Subject</label>
                <select className="select" value={eAsgSubId} onChange={(e) => setEAsgSubId(e.target.value)}>
                  <option value="">General</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="label">Due Date</label>
                <input className="input" type="datetime-local" value={eAsgDue} onChange={(e) => setEAsgDue(e.target.value)} />
              </div>
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Priority</label>
                <select className="select" value={eAsgPriority} onChange={(e) => setEAsgPriority(e.target.value as AssignmentPriority)}>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
              <div className="field">
                <label className="label">Status</label>
                <select className="select" value={eAsgStatus} onChange={(e) => setEAsgStatus(e.target.value as AssignmentStatus)}>
                  <option value="pending">Pending</option>
                  <option value="in_progress">In progress</option>
                  <option value="completed">Completed</option>
                  <option value="overdue">Overdue</option>
                </select>
              </div>
            </div>
            <div className="field">
              <label className="label">Description</label>
              <textarea className="textarea" value={eAsgDesc} onChange={(e) => setEAsgDesc(e.target.value)} />
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditingAssignment(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Edit Exam Modal */}
      {editingExam && (
        <Modal title="Edit Exam" onClose={() => setEditingExam(null)}>
          <form className="stack" onSubmit={saveEditExam}>
            <div className="field">
              <label className="label">Title</label>
              <input className="input" required value={eExTitle} onChange={(e) => setEExTitle(e.target.value)} />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Subject</label>
                <select className="select" value={eExSubId} onChange={(e) => setEExSubId(e.target.value)}>
                  <option value="">General</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="label">Exam Date</label>
                <input className="input" required type="datetime-local" value={eExDate} onChange={(e) => setEExDate(e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label className="label">Location</label>
              <input className="input" value={eExLocation} onChange={(e) => setEExLocation(e.target.value)} />
            </div>
            <div className="field">
              <label className="label">Syllabus Notes</label>
              <textarea className="textarea" value={eExNotes} onChange={(e) => setEExNotes(e.target.value)} />
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditingExam(null)}>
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
