import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Download, Eye, Link2, Pencil, Pin, Plus, RotateCcw, Search, Trash2, Upload } from "lucide-react";
import { MarkdownContent } from "../components/MarkdownContent";
import { ResourceViewerModal } from "../components/ResourceViewerModal";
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
} from "../components/Ui";
import { apiDownload, apiFetch, ApiError } from "../lib/api";
import { validateExternalUrl } from "../lib/url";
import type { Note, Resource, Subject } from "../types/api";

const ALLOWED_EXTS = [".pdf", ".txt", ".md", ".doc", ".docx", ".png", ".jpg", ".jpeg", ".csv"];
const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;

interface PendingDelete {
  url: string;
  label: string;
  successMsg: string;
}

export function KnowledgePage() {
  const [tab, setTab] = useState<"notes" | "resources">("notes");
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [resources, setResources] = useState<Resource[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<PendingDelete | null>(null);
  const [viewingNote, setViewingNote] = useState<Note | null>(null);
  const [viewingResource, setViewingResource] = useState<Resource | null>(null);

  // Filters
  const [filterSubject, setFilterSubject] = useState("");
  const [filterTag, setFilterTag] = useState("");
  const [searchQ, setSearchQ] = useState("");

  // Note form
  const [editingNoteId, setEditingNoteId] = useState<number | null>(null);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [noteSubject, setNoteSubject] = useState("");
  const [noteTags, setNoteTags] = useState("");
  const [notePinned, setNotePinned] = useState(false);

  // Resource forms
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadSubject, setUploadSubject] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [linkTitle, setLinkTitle] = useState("");
  const [linkUrl, setLinkUrl] = useState("");
  const [linkSubject, setLinkSubject] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (filterSubject) params.set("subject_id", filterSubject);
      if (filterTag.trim()) params.set("tag", filterTag.trim());
      if (searchQ.trim()) params.set("q", searchQ.trim());

      const [subData, noteData, resData] = await Promise.all([
        apiFetch<Subject[]>("/api/v1/academics/subjects"),
        apiFetch<Note[]>(`/api/v1/knowledge/notes?${params.toString()}`),
        apiFetch<Resource[]>(
          `/api/v1/knowledge/resources${filterSubject ? `?subject_id=${filterSubject}` : ""}`
        ),
      ]);
      setSubjects(subData);
      setNotes(noteData);
      setResources(resData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load knowledge data.");
    } finally {
      setLoading(false);
    }
  }, [filterSubject, filterTag, searchQ]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const subjectName = (id: number | null) =>
    subjects.find((s) => s.id === id)?.name || "General";

  const resetNoteForm = () => {
    setEditingNoteId(null);
    setNoteTitle("");
    setNoteContent("");
    setNoteSubject("");
    setNoteTags("");
    setNotePinned(false);
  };

  const handleSaveNote = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      const payload = {
        title: noteTitle.trim(),
        content: noteContent,
        subject_id: noteSubject ? Number(noteSubject) : null,
        tags: noteTags.trim() || null,
        is_pinned: notePinned,
      };
      if (editingNoteId) {
        await apiFetch(`/api/v1/knowledge/notes/${editingNoteId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        setNotice("Note updated.");
      } else {
        await apiFetch("/api/v1/knowledge/notes", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setNotice("Note created.");
      }
      resetNoteForm();
      setViewingNote(null);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save note.");
    } finally {
      setSubmitting(false);
    }
  };

  const startEditNote = (n: Note) => {
    setViewingNote(null);
    setEditingNoteId(n.id);
    setNoteTitle(n.title);
    setNoteContent(n.content);
    setNoteSubject(n.subject_id ? String(n.subject_id) : "");
    setNoteTags(n.tags || "");
    setNotePinned(n.is_pinned);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const togglePin = async (n: Note) => {
    try {
      await apiFetch(`/api/v1/knowledge/notes/${n.id}`, {
        method: "PUT",
        body: JSON.stringify({ is_pinned: !n.is_pinned }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update pin state.");
    }
  };

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (!uploadFile) {
      setError("Please select a file to upload.");
      return;
    }
    const lower = uploadFile.name.toLowerCase();
    const allowed = ALLOWED_EXTS.some((ext) => lower.endsWith(ext));
    if (!allowed) {
      setError(`Unsupported file type. Allowed: ${ALLOWED_EXTS.join(", ")}`);
      return;
    }
    if (uploadFile.size > MAX_UPLOAD_BYTES) {
      setError("File exceeds the 4 MB upload limit.");
      return;
    }
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      const form = new FormData();
      form.append("file", uploadFile);
      form.append("title", uploadTitle.trim() || uploadFile.name);
      if (uploadSubject) form.append("subject_id", uploadSubject);
      await apiFetch("/api/v1/knowledge/resources/upload", { method: "POST", body: form });
      setUploadTitle("");
      setUploadSubject("");
      setUploadFile(null);
      setNotice("File uploaded successfully.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddLink = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/knowledge/resources/links", {
        method: "POST",
        body: JSON.stringify({
          title: linkTitle.trim(),
          external_url: linkUrl.trim(),
          subject_id: linkSubject ? Number(linkSubject) : null,
        }),
      });
      setLinkTitle("");
      setLinkUrl("");
      setLinkSubject("");
      setNotice("Link saved.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save link.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDownloadResource = async (r: Resource) => {
    try {
      await apiDownload(
        `/api/v1/knowledge/resources/${r.id}/download`,
        r.original_filename || r.title
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed.");
    }
  };

  const openExternalLink = (rawUrl: string | null) => {
    setError(null);
    const safeUrl = validateExternalUrl(rawUrl);
    if (!safeUrl) {
      setError("Invalid external URL. Only valid http:// or https:// links can be opened.");
      return;
    }
    const opened = window.open(safeUrl, "_blank", "noopener,noreferrer");
    if (!opened) {
      setError("Could not open the link. Please allow pop-ups for this site and try again.");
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
      setViewingNote(null);
      setViewingResource(null);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
      setPendingDelete(null);
    } finally {
      setSubmitting(false);
    }
  };

  const hasFilters = Boolean(filterSubject || filterTag || searchQ);

  return (
    <div>
      <PageHeader
        title="Knowledge Hub"
        subtitle="Manage subject notes, search study materials, and upload files."
      />
      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      <div className="tabs">
        <button type="button" className={`tab-btn ${tab === "notes" ? "active" : ""}`} onClick={() => setTab("notes")}>
          Notes ({notes.length})
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "resources" ? "active" : ""}`}
          onClick={() => setTab("resources")}
        >
          Resources ({resources.length})
        </button>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div className="grid grid-3">
          <div className="field">
            <label className="label">Subject Filter</label>
            <select
              className="select"
              value={filterSubject}
              onChange={(e) => setFilterSubject(e.target.value)}
            >
              <option value="">All subjects</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label className="label">Tag Filter</label>
            <input
              className="input"
              placeholder="e.g. algorithms"
              value={filterTag}
              onChange={(e) => setFilterTag(e.target.value)}
            />
          </div>
          <div className="field">
            <label className="label">Search Notes</label>
            <div className="row" style={{ flexWrap: "nowrap" }}>
              <Search size={16} color="var(--text-muted)" />
              <input
                className="input"
                placeholder="Search title or content..."
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
              />
              {hasFilters && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => {
                    setFilterSubject("");
                    setFilterTag("");
                    setSearchQ("");
                  }}
                  title="Clear filters"
                >
                  <RotateCcw size={13} />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      {loading ? (
        <LoadingState />
      ) : tab === "notes" ? (
        <div className="grid grid-2" style={{ alignItems: "start" }}>
          <form className="card stack" onSubmit={handleSaveNote}>
            <h2 className="card-title">{editingNoteId ? "Edit Note" : "New Note"}</h2>
            <div className="field">
              <label className="label">Title</label>
              <input
                className="input"
                required
                value={noteTitle}
                onChange={(e) => setNoteTitle(e.target.value)}
                placeholder="Lecture 5 — Dynamic Programming"
              />
            </div>
            <div className="grid grid-2">
              <div className="field">
                <label className="label">Subject</label>
                <select
                  className="select"
                  value={noteSubject}
                  onChange={(e) => setNoteSubject(e.target.value)}
                >
                  <option value="">General</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="label">Tags (comma-separated)</label>
                <input
                  className="input"
                  value={noteTags}
                  onChange={(e) => setNoteTags(e.target.value)}
                  placeholder="dp, midterm"
                />
              </div>
            </div>
            <div className="field">
              <label className="label">Content (Markdown supported)</label>
              <textarea
                className="textarea"
                style={{ minHeight: 170 }}
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                placeholder="# Key takeaways..."
              />
            </div>
            <label className="row" style={{ fontSize: 13, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={notePinned}
                onChange={(e) => setNotePinned(e.target.checked)}
              />
              Pin note to top
            </label>
            <div className="row">
              <button className="btn btn-primary" type="submit" disabled={submitting}>
                <Plus size={15} /> {editingNoteId ? "Update Note" : "Save Note"}
              </button>
              {editingNoteId && (
                <button className="btn btn-secondary" type="button" onClick={resetNoteForm}>
                  Cancel
                </button>
              )}
            </div>
          </form>

          <div className="stack">
            {notes.length === 0 ? (
              <div className="card">
                <EmptyState message="No matching notes yet." />
              </div>
            ) : (
              notes.map((n) => (
                <div
                  className="card note-card-clickable"
                  key={n.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`Open note ${n.title}`}
                  onClick={() => setViewingNote(n)}
                  onKeyDown={(e) => {
                    if (e.target !== e.currentTarget) return;
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setViewingNote(n);
                    }
                  }}
                >
                  <div className="row-between" style={{ marginBottom: 8 }}>
                    <div className="row">
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          void togglePin(n);
                        }}
                        title={n.is_pinned ? "Unpin note" : "Pin note"}
                        aria-label={n.is_pinned ? "Unpin note" : "Pin note"}
                      >
                        <Pin size={14} color={n.is_pinned ? "var(--primary)" : "var(--text-muted)"} />
                      </button>
                      <strong style={{ fontSize: 15 }}>{n.title}</strong>
                    </div>
                    <Badge tone="primary">{subjectName(n.subject_id)}</Badge>
                  </div>
                  <p className="note-preview">{n.content || "Empty note"}</p>
                  <div className="row-between">
                    <div className="row">
                      {(n.tags || "")
                        .split(",")
                        .map((t) => t.trim())
                        .filter(Boolean)
                        .map((t) => (
                          <Badge key={t} tone="neutral">
                            #{t}
                          </Badge>
                        ))}
                      <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
                        {formatDate(n.updated_at)}
                      </span>
                    </div>
                    <div className="row">
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          startEditNote(n);
                        }}
                        aria-label={`Edit note ${n.title}`}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          setPendingDelete({
                            url: `/api/v1/knowledge/notes/${n.id}`,
                            label: `Delete note "${n.title}"?`,
                            successMsg: "Note deleted.",
                          });
                        }}
                        aria-label={`Delete note ${n.title}`}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      ) : (
        <div className="stack" style={{ gap: 18 }}>
          <div className="grid grid-2">
            <form className="card stack" onSubmit={handleUpload}>
              <h2 className="card-title">
                <Upload size={16} /> Upload File
              </h2>
              <div className="field">
                <label className="label">Title</label>
                <input
                  className="input"
                  required
                  value={uploadTitle}
                  onChange={(e) => setUploadTitle(e.target.value)}
                  placeholder="Syllabus PDF"
                />
              </div>
              <div className="field">
                <label className="label">Subject</label>
                <select
                  className="select"
                  value={uploadSubject}
                  onChange={(e) => setUploadSubject(e.target.value)}
                >
                  <option value="">General</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="label">File (pdf, txt, md, doc, docx, png, jpg, csv · max 4 MB)</label>
                <input
                  className="input"
                  type="file"
                  required
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                />
              </div>
              <button className="btn btn-primary" type="submit" disabled={submitting}>
                {submitting ? "Uploading..." : "Upload Resource"}
              </button>
            </form>

            <form className="card stack" onSubmit={handleAddLink}>
              <h2 className="card-title">
                <Link2 size={16} /> Add External Link
              </h2>
              <div className="field">
                <label className="label">Title</label>
                <input
                  className="input"
                  required
                  value={linkTitle}
                  onChange={(e) => setLinkTitle(e.target.value)}
                  placeholder="MIT OCW Lectures"
                />
              </div>
              <div className="field">
                <label className="label">URL</label>
                <input
                  className="input"
                  type="url"
                  required
                  value={linkUrl}
                  onChange={(e) => setLinkUrl(e.target.value)}
                  placeholder="https://ocw.mit.edu/..."
                />
              </div>
              <div className="field">
                <label className="label">Subject</label>
                <select
                  className="select"
                  value={linkSubject}
                  onChange={(e) => setLinkSubject(e.target.value)}
                >
                  <option value="">General</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <button className="btn btn-secondary" type="submit" disabled={submitting}>
                Save Link
              </button>
            </form>
          </div>

          <div className="card">
            <h2 className="card-title">Saved Resources</h2>
            {resources.length === 0 ? (
              <EmptyState message="No resources uploaded yet." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Title</th>
                      <th>Type</th>
                      <th>Subject</th>
                      <th>Details</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resources.map((r) => (
                      <tr key={r.id}>
                        <td style={{ fontWeight: 600 }}>{r.title}</td>
                        <td>
                          <Badge tone={r.resource_type === "file" ? "info" : "primary"}>
                            {r.resource_type}
                          </Badge>
                        </td>
                        <td>{subjectName(r.subject_id)}</td>
                        <td style={{ color: "var(--text-muted)", fontSize: 12 }}>
                          {r.resource_type === "file"
                            ? `${r.original_filename || "file"} (${r.file_size_bytes ?? 0} B)`
                            : r.external_url}
                        </td>
                        <td>
                          <div className="row">
                            {r.resource_type === "file" ? (
                              <>
                                <button
                                  type="button"
                                  className="btn btn-primary btn-sm"
                                  onClick={() => setViewingResource(r)}
                                  aria-label={`Open document ${r.title}`}
                                >
                                  <Eye size={13} /> Open
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => void handleDownloadResource(r)}
                                  aria-label={`Download ${r.title}`}
                                >
                                  <Download size={13} /> Download
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => openExternalLink(r.external_url)}
                                aria-label={`Open link ${r.title}`}
                              >
                                Open
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                setPendingDelete({
                                  url: `/api/v1/knowledge/resources/${r.id}`,
                                  label: `Delete resource "${r.title}"?`,
                                  successMsg: "Resource deleted.",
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
      )}

      {viewingNote && (
        <Modal title={viewingNote.title} onClose={() => setViewingNote(null)} wide>
          <div className="stack" style={{ gap: 14 }}>
            <div className="row" style={{ gap: 8 }}>
              <Badge tone="primary">{subjectName(viewingNote.subject_id)}</Badge>
              {viewingNote.is_pinned && <Badge tone="info">Pinned</Badge>}
              {(viewingNote.tags || "")
                .split(",")
                .map((t) => t.trim())
                .filter(Boolean)
                .map((t) => (
                  <Badge key={t} tone="neutral">
                    #{t}
                  </Badge>
                ))}
            </div>
            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
              Created {formatDate(viewingNote.created_at)} · Updated {formatDate(viewingNote.updated_at)}
            </div>
            <div className="note-detail-body">
              <MarkdownContent content={viewingNote.content} />
            </div>
            <div className="row" style={{ justifyContent: "space-between", paddingTop: 10, borderTop: "1px solid var(--border)" }}>
              <div className="row">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => startEditNote(viewingNote)}
                >
                  <Pencil size={13} /> Edit Note
                </button>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={() =>
                    setPendingDelete({
                      url: `/api/v1/knowledge/notes/${viewingNote.id}`,
                      label: `Delete note "${viewingNote.title}"?`,
                      successMsg: "Note deleted.",
                    })
                  }
                >
                  <Trash2 size={13} /> Delete
                </button>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setViewingNote(null)}
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}

      {viewingResource && (
        <ResourceViewerModal
          resource={viewingResource}
          onClose={() => setViewingResource(null)}
          onDownload={handleDownloadResource}
        />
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
