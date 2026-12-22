import { useEffect, useState, type SubmitEvent } from "react";
import { Navigate, useLocation } from "react-router";

import { errorMessage } from "@/api/errors";
import { Alert } from "@/components/Alert";
import { Field } from "@/components/Field";

import { useAuth } from "./authContext";

interface FromState {
  from?: string;
}

const COLD_START_MS = 5000;

export function LoginPage() {
  const { state, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!submitting) return;
    const timer = window.setTimeout(() => setSlow(true), COLD_START_MS);
    return () => window.clearTimeout(timer);
  }, [submitting]);

  if (state.status === "authenticated") {
    const from = (location.state as FromState | null)?.from ?? "/";
    return <Navigate to={from} replace />;
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSlow(false);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
      setSlow(false);
    }
  }

  const notice = state.status === "anonymous" ? state.notice : undefined;
  return (
    <main className="login">
      <form className="login__card" onSubmit={(e) => void handleSubmit(e)}>
        <div className="login__brand">
          <img src="/favicon.svg" alt="" width={40} height={40} />
          <div>
            <h1>Gia sư Excel</h1>
            <p className="muted">Trang quản trị cho giảng viên và quản trị viên.</p>
          </div>
        </div>
        {notice && <Alert kind="warning">{notice}</Alert>}
        {error && <Alert kind="error">{error}</Alert>}
        <Field label="Email">
          {(p) => (
            <input
              {...p}
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          )}
        </Field>
        <Field label="Mật khẩu">
          {(p) => (
            <input
              {...p}
              type="password"
              autoComplete="current-password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
        </Field>
        <button type="submit" className="btn btn--primary btn--block" disabled={submitting}>
          {submitting ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
        {slow && (
          <p className="loading__slow" role="status" aria-live="polite">
            Máy chủ đang khởi động, có thể mất khoảng 1 phút
          </p>
        )}
        <p className="muted small">Chưa có tài khoản? Liên hệ quản trị viên của trung tâm để được cấp.</p>
      </form>
    </main>
  );
}
