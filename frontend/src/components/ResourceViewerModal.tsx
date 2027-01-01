import { useEffect, useState } from "react";
import { Download, FileText } from "lucide-react";
import { apiFetchBlob, ApiError } from "../lib/api";
import type { Resource } from "../types/api";
import { MarkdownContent } from "./MarkdownContent";
import { ErrorBanner, LoadingState, Modal } from "./Ui";

type PreviewKind = "pdf" | "image" | "docx" | "markdown" | "text" | "doc" | "unsupported";

function getPreviewKind(resource: Resource): PreviewKind {
  const name = (resource.original_filename || "").toLowerCase();
  const mime = (resource.mime_type || "").toLowerCase();

  if (name.endsWith(".pdf") || mime === "application/pdf") return "pdf";
  if (
    name.endsWith(".png") ||
    name.endsWith(".jpg") ||
    name.endsWith(".jpeg") ||
    mime === "image/png" ||
    mime === "image/jpeg"
  ) {
    return "image";
  }
  if (
    name.endsWith(".docx") ||
    mime === "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
  ) {
    return "docx";
  }
  if (name.endsWith(".doc") || mime === "application/msword") return "doc";
  if (name.endsWith(".md") || mime === "text/markdown") return "markdown";
  if (name.endsWith(".txt") || name.endsWith(".csv") || mime === "text/plain" || mime === "text/csv") {
    return "text";
  }
  return "unsupported";
}

export function ResourceViewerModal({
  resource,
  onClose,
  onDownload,
}: {
  resource: Resource;
  onClose: () => void;
  onDownload: (resource: Resource) => Promise<void>;
}) {
  const kind = getPreviewKind(resource);
  const [loading, setLoading] = useState(kind !== "doc" && kind !== "unsupported");
  const [error, setError] = useState<string | null>(null);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [textContent, setTextContent] = useState<string>("");
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    if (kind === "doc" || kind === "unsupported") {
      setLoading(false);
      return;
    }

    let cancelled = false;
    let createdUrl: string | null = null;

    setLoading(true);
    setError(null);
    setObjectUrl(null);
    setTextContent("");

    (async () => {
      try {
        const blob = await apiFetchBlob(`/api/v1/knowledge/resources/${resource.id}/download`);
        if (cancelled) return;

        if (kind === "pdf") {
          const pdfBlob = blob.type === "application/pdf" ? blob : new Blob([blob], { type: "application/pdf" });
          createdUrl = URL.createObjectURL(pdfBlob);
          setObjectUrl(createdUrl);
        } else if (kind === "image") {
          createdUrl = URL.createObjectURL(blob);
          setObjectUrl(createdUrl);
        } else if (kind === "docx") {
          // Dynamically load mammoth only when opening a DOCX so initial bundle stays small.
          // Render extracted plain text as React JSX (no dangerouslySetInnerHTML / unsafe HTML).
          const mammoth = await import("mammoth");
          const arrayBuffer = await blob.arrayBuffer();
          const result = await mammoth.extractRawText({ arrayBuffer });
          if (cancelled) return;
          setTextContent(result.value || "");
        } else {
          const txt = await blob.text();
          if (cancelled) return;
          setTextContent(txt);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Could not load document preview.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [resource.id, kind]);

  const handleDownloadClick = async () => {
    if (downloading) return;
    setDownloading(true);
    try {
      await onDownload(resource);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <Modal title={resource.title} onClose={onClose} wide>
      <div className="stack" style={{ gap: 14 }}>
        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
          {resource.original_filename || "file"} · {resource.file_size_bytes ?? 0} bytes
        </div>

        <ErrorBanner message={error} />

        {loading ? (
          <LoadingState label="Loading document..." />
        ) : error ? null : kind === "pdf" && objectUrl ? (
          <iframe
            src={objectUrl}
            title={`PDF preview: ${resource.title}`}
            className="viewer-pdf-frame"
          />
        ) : kind === "image" && objectUrl ? (
          <div className="viewer-image-wrap">
            <img src={objectUrl} alt={resource.title} className="viewer-image" />
          </div>
        ) : kind === "docx" ? (
          <div className="viewer-text-box">
            <p className="viewer-note">
              Text preview of DOCX file (complex tables and layouts may look different). Download
              for full formatting.
            </p>
            {textContent.trim() ? (
              <div className="viewer-docx-body">
                {textContent.split(/\n{2,}/).map((para, idx) => (
                  <p key={idx} style={{ whiteSpace: "pre-wrap", margin: "0 0 10px" }}>
                    {para}
                  </p>
                ))}
              </div>
            ) : (
              <p style={{ color: "var(--text-muted)", margin: 0 }}>No readable text found.</p>
            )}
          </div>
        ) : kind === "markdown" ? (
          <div className="note-detail-body">
            <MarkdownContent content={textContent} />
          </div>
        ) : kind === "text" ? (
          <pre className="viewer-text-box viewer-pre">{textContent || "Empty file"}</pre>
        ) : (
          <div className="viewer-fallback">
            <FileText size={32} color="var(--text-muted)" />
            <p style={{ margin: "10px 0 4px", fontWeight: 600 }}>
              In-app preview is unavailable for this file type
            </p>
            <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 13 }}>
              {kind === "doc"
                ? "Legacy binary .doc files cannot be previewed reliably in the browser. Download the file to view it with full formatting."
                : "Use the Download button below to open this file on your device."}
            </p>
          </div>
        )}

        <div
          className="row"
          style={{ justifyContent: "space-between", paddingTop: 10, borderTop: "1px solid var(--border)" }}
        >
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={handleDownloadClick}
            disabled={downloading}
          >
            <Download size={13} /> {downloading ? "Downloading..." : "Download"}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </Modal>
  );
}
