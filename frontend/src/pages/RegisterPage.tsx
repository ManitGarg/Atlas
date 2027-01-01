import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ErrorBanner } from "../components/Ui";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../lib/api";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 12) {
      setError("Password must be at least 12 characters long.");
      return;
    }
    setBusy(true);
    try {
      await register(fullName, email, password);
      navigate("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to create account.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="row" style={{ marginBottom: 20 }}>
          <div className="brand-mark">A</div>
          <div>
            <div style={{ fontWeight: 700, fontSize: 18 }}>ATLAS</div>
            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
              Personal Student Operating System
            </div>
          </div>
        </div>
        <h1 style={{ margin: "0 0 6px", fontSize: 22 }}>Create account</h1>
        <p style={{ margin: "0 0 22px", color: "var(--text-muted)", fontSize: 14 }}>
          Start organizing your student life in one workspace.
        </p>

        <ErrorBanner message={error} />

        <form onSubmit={handleSubmit} className="stack">
          <div className="field">
            <label className="label" htmlFor="reg-name">
              Full name
            </label>
            <input
              id="reg-name"
              className="input"
              type="text"
              required
              minLength={1}
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Ada Lovelace"
            />
          </div>
          <div className="field">
            <label className="label" htmlFor="reg-email">
              Email
            </label>
            <input
              id="reg-email"
              className="input"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@university.edu"
            />
          </div>
          <div className="field">
            <label className="label" htmlFor="reg-password">
              Password (minimum 12 characters)
            </label>
            <input
              id="reg-password"
              className="input"
              type="password"
              required
              minLength={12}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Use a memorable passphrase"
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={busy}>
            {busy ? "Creating account..." : "Create account"}
          </button>
        </form>

        <p style={{ marginTop: 20, fontSize: 13, color: "var(--text-muted)", textAlign: "center" }}>
          Already have an account?{" "}
          <Link to="/login" style={{ color: "var(--primary)", fontWeight: 600 }}>
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
