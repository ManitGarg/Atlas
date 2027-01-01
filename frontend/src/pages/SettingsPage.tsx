import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut, ShieldAlert } from "lucide-react";
import {
  ConfirmModal,
  ErrorBanner,
  PageHeader,
  SuccessBanner,
  formatDate,
} from "../components/Ui";
import { useAuth } from "../context/AuthContext";
import { apiFetch, ApiError } from "../lib/api";

export function SettingsPage() {
  const { user, refreshProfile, logout, clearAuth } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deactivating, setDeactivating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await apiFetch("/api/v1/users/me", {
        method: "PUT",
        body: JSON.stringify({ full_name: fullName }),
      });
      await refreshProfile();
      setNotice("Profile updated.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update profile.");
    } finally {
      setBusy(false);
    }
  };

  const handleDeactivate = async () => {
    setDeactivating(true);
    setError(null);
    try {
      await apiFetch("/api/v1/users/me", { method: "DELETE" });
      clearAuth();
      navigate("/login");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to deactivate account.");
      setConfirmOpen(false);
    } finally {
      setDeactivating(false);
    }
  };

  return (
    <div style={{ maxWidth: 680 }}>
      <PageHeader title="Settings" subtitle="Manage your student profile and account security." />
      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      <div className="stack" style={{ gap: 18 }}>
        <form className="card stack" onSubmit={handleSave}>
          <h2 className="card-title">Profile Information</h2>
          <div className="field">
            <label className="label">Full name</label>
            <input
              className="input"
              required
              minLength={1}
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div className="field">
            <label className="label">Email</label>
            <input className="input" value={user?.email || ""} disabled />
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            Member since {formatDate(user?.created_at)}
          </div>
          <div>
            <button className="btn btn-primary" type="submit" disabled={busy}>
              {busy ? "Saving..." : "Save changes"}
            </button>
          </div>
        </form>

        <div className="card row-between">
          <div>
            <h2 className="card-title" style={{ marginBottom: 4 }}>
              Session
            </h2>
            <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
              Sign out of this device and revoke its refresh token family.
            </div>
          </div>
          <button
            className="btn btn-secondary"
            onClick={async () => {
              await logout();
              navigate("/login");
            }}
          >
            <LogOut size={15} /> Log out
          </button>
        </div>

        <div className="card" style={{ borderColor: "#fecdd3" }}>
          <h2 className="card-title" style={{ color: "var(--danger)" }}>
            <ShieldAlert size={17} /> Deactivate Account
          </h2>
          <p style={{ margin: "0 0 14px", fontSize: 13.5, color: "var(--text-muted)" }}>
            Deactivating your account signs you out of every device and prevents login until
            reactivated. Your records are preserved safely.
          </p>
          <button className="btn btn-danger" onClick={() => setConfirmOpen(true)}>
            Deactivate my account
          </button>
        </div>
      </div>

      {confirmOpen && (
        <ConfirmModal
          title="Deactivate account?"
          message="This will revoke all active sessions and block future logins."
          confirmLabel="Yes, deactivate"
          busy={deactivating}
          onConfirm={handleDeactivate}
          onCancel={() => setConfirmOpen(false)}
        />
      )}
    </div>
  );
}
