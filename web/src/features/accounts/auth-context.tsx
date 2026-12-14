"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { LoaderCircle, Sigma } from "lucide-react";
import { ApiError, apiRequest, setCsrfToken, SESSION_EXPIRED_EVENT } from "@/shared/api/client";
import "./auth.css";

export type UserRole = "student" | "teacher" | "admin";
export type AuthUser = { accountId: string; email: string; role?: UserRole };
type AuthStatus = "loading" | "authenticated" | "anonymous" | "error";
type AuthContextValue = {
  user: AuthUser | null;
  status: AuthStatus;
  error: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
  clearSession: () => void;
};
type SessionResponse = { account_id: string; email: string; csrf_token: string; role?: UserRole };

const AuthContext = createContext<AuthContextValue | null>(null);
const publicRequest = { csrf: false, notifyAuth: false };

function validateSession(session: SessionResponse) {
  if (!session || typeof session.account_id !== "string" || !session.account_id || typeof session.email !== "string" || !session.email || typeof session.csrf_token !== "string" || !session.csrf_token) throw new ApiError(502, "Dữ liệu phiên đăng nhập chưa hợp lệ. Vui lòng thử lại.");
  return session;
}

function sessionErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.status === 503) return "Dịch vụ tài khoản đang tạm gián đoạn. Bạn có thể thử kết nối lại.";
  return "Chưa thể kết nối để kiểm tra phiên đăng nhập. Vui lòng thử lại.";
}

/** Only known local learning routes may be used as a post-login destination. */
export function safeNextPath(value: string | null | undefined) {
  if (!value || !value.startsWith("/") || value.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(value)) return "/exercises";
  try {
    const url = new URL(value, "https://mathcdt.invalid");
    if (url.origin !== "https://mathcdt.invalid") return "/exercises";
    if (url.pathname !== "/exercises" && url.pathname !== "/history" && url.pathname !== "/teacher" && !url.pathname.startsWith("/teacher/") && !/^\/practice\/[A-Za-z0-9_-]+$/.test(url.pathname)) return "/exercises";
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return "/exercises";
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const generation = useRef(0);

  const clearSession = useCallback(() => {
    generation.current += 1;
    setCsrfToken(null);
    setUser(null);
    setStatus("anonymous");
    setError(null);
  }, []);

  const loadSession = useCallback(async (propagateError = false) => {
    const currentGeneration = ++generation.current;
    setStatus("loading");
    setError(null);
    try {
      const session = validateSession(await apiRequest<SessionResponse>("/auth/me", publicRequest));
      if (currentGeneration !== generation.current) return;
      setCsrfToken(session.csrf_token);
      setUser({ accountId: String(session.account_id), email: session.email, role: session.role });
      setStatus("authenticated");
    } catch (failure) {
      if (currentGeneration !== generation.current) return;
      setCsrfToken(null);
      setUser(null);
      if (failure instanceof ApiError && (failure.status === 401 || failure.status === 403)) {
        setStatus("anonymous");
        setError(null);
      } else {
        setStatus("error");
        setError(sessionErrorMessage(failure));
      }
      if (propagateError) throw failure;
    }
  }, []);

  const refreshSession = useCallback(async () => { await loadSession(); }, [loadSession]);

  useEffect(() => {
    const expired = () => clearSession();
    window.addEventListener(SESSION_EXPIRED_EVENT, expired);
    void refreshSession();
    return () => {
      generation.current += 1;
      window.removeEventListener(SESSION_EXPIRED_EVENT, expired);
    };
  }, [clearSession, refreshSession]);

  const login = useCallback(async (email: string, password: string) => {
    const currentGeneration = ++generation.current;
    setError(null);
    try {
      const result = await apiRequest<{ csrf_token: string }>("/auth/login", { ...publicRequest, method: "POST", json: { email: email.trim(), password } });
      if (currentGeneration !== generation.current) throw new ApiError(409, "Yêu cầu đăng nhập đã được thay thế. Vui lòng thử lại.");
      if (!result || typeof result.csrf_token !== "string" || !result.csrf_token) throw new ApiError(502, "Phản hồi đăng nhập chưa hợp lệ. Vui lòng thử lại.");
      setCsrfToken(result.csrf_token);
      await loadSession(true);
    } catch (failure) {
      if (currentGeneration === generation.current) {
        setCsrfToken(null);
        setUser(null);
        setStatus("anonymous");
      }
      throw failure;
    }
  }, [loadSession]);

  const logout = useCallback(async () => {
    try {
      await apiRequest<void>("/auth/logout", { method: "POST", notifyAuth: false });
      clearSession();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) { clearSession(); return; }
      if (failure instanceof ApiError && failure.status === 403) {
        try {
          const session = validateSession(await apiRequest<SessionResponse>("/auth/me", publicRequest));
          setCsrfToken(session.csrf_token);
        } catch (sessionFailure) {
          if (sessionFailure instanceof ApiError && (sessionFailure.status === 401 || sessionFailure.status === 403)) { clearSession(); return; }
        }
      }
      throw failure;
    }
  }, [clearSession]);

  const value = useMemo(() => ({ user, status, error, login, logout, refreshSession, clearSession }), [user, status, error, login, logout, refreshSession, clearSession]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}

export function AuthGate({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (status === "anonymous" || status === "error") router.replace(`/login?next=${encodeURIComponent(safeNextPath(pathname))}`);
  }, [status, pathname, router]);

  if (status === "authenticated" && user) return <div key={user.accountId} className="auth-protected-content">{children}</div>;
  return (
    <main id="main-content" className="auth-gate" tabIndex={-1}>
      <div className="auth-gate-card" role="status">
        <span className="auth-gate-icon"><Sigma size={28} aria-hidden="true" /></span>
        <h1>{status === "loading" ? "Đang kiểm tra phiên đăng nhập" : "Đang chuyển đến trang đăng nhập"}</h1>
        <p>Vui lòng chờ trong giây lát.</p>
        <LoaderCircle size={22} className="auth-spin" aria-hidden="true" />
      </div>
    </main>
  );
}
