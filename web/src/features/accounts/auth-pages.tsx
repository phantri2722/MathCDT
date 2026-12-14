"use client";

import { Children, useEffect, useState, type FormEvent, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Check, CheckCircle2, Eye, EyeOff, KeyRound, LoaderCircle, Mail, MessageCircle, RefreshCw, ShieldCheck, Sigma, TriangleAlert } from "lucide-react";
import { ApiError, apiRequest } from "@/shared/api/client";
import { Button, LinkButton } from "@/shared/ui/primitives";
import { safeNextPath, useAuth } from "./auth-context";
import "./auth.css";

const publicRequest = { csrf: false, notifyAuth: false };
const passwordHelp = "Sử dụng từ 8 đến 128 ký tự.";

function isValidEmail(value: string) { return value.trim().length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim()); }
function isValidPassword(value: string) { return value.length >= 8 && value.length <= 128; }
function requestError(error: unknown) {
  if (error instanceof ApiError && error.status === 503) return "Dịch vụ đang tạm gián đoạn. Vui lòng thử lại sau giây lát.";
  if (error instanceof ApiError && error.status === 422) return "Thông tin chưa hợp lệ. Vui lòng kiểm tra email và mật khẩu rồi thử lại.";
  return "Chưa thể hoàn tất yêu cầu. Kiểm tra kết nối và thử lại.";
}

function AuthFrame({ title, description, children, footer }: { title: string; description: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="auth-page">
      <aside className="auth-brand-panel" aria-label="Giới thiệu MathCDT">
        <Link href="/login" className="auth-brand" aria-label="MathCDT — Đăng nhập"><span className="auth-logo"><Sigma size={27} strokeWidth={1.75} aria-hidden="true" /></span><strong>MathCDT</strong></Link>
        <div className="auth-brand-content"><span className="auth-brand-eyebrow">KHÔNG GIAN LUYỆN TẬP CỦA BẠN</span><h2>Hiểu cách giải.<br />Từng bước một.</h2><p>Viết lời giải của riêng bạn, xem phản hồi và chọn sự trợ giúp khi cần.</p><div className="auth-illustration" aria-hidden="true"><div className="auth-illustration-heading"><span><Sigma size={18} />Một lời giải, nhiều bước nhỏ</span><span>•••</span></div><div className="auth-illustration-row"><span className="auth-step-number">1</span><span>Nhập bước giải của bạn</span><Check size={16} /></div><div className="auth-illustration-row"><span className="auth-step-number">2</span><span>Xem phản hồi và chỉnh sửa</span><Check size={16} /></div><div className="auth-illustration-row auth-illustration-current"><span className="auth-step-number">3</span><span>Tiếp tục theo cách của bạn</span><ArrowRight size={16} /></div><div className="auth-illustration-tutor"><MessageCircle size={18} /><span>Hỏi về bước bạn đang làm.</span></div></div></div>
        <p className="auth-brand-footer"><ShieldCheck size={15} aria-hidden="true" />Bài làm được lưu trong tài khoản của bạn.</p>
      </aside>
      <main className="auth-main" id="main-content" tabIndex={-1}>
        <Link href="/login" className="auth-mobile-brand"><span className="auth-logo"><Sigma size={24} aria-hidden="true" /></span><strong>MathCDT</strong></Link>
        <div className="auth-form-container"><header className="auth-form-heading"><h1>{title}</h1><p>{description}</p></header>{children}{footer && <div className="auth-form-footer">{footer}</div>}</div>
        <p className="auth-bottom-note">Luyện tập toán, với sự trợ giúp bạn chủ động lựa chọn.</p>
      </main>
    </div>
  );
}

function FormError({ children }: { children: ReactNode }) {
  return Children.toArray(children).some(child => child !== "") ? <div className="auth-alert auth-alert-error" role="alert"><TriangleAlert size={17} aria-hidden="true" /><div>{children}</div></div> : null;
}

function EmailField({ value, onChange, disabled, error }: { value: string; onChange: (value: string) => void; disabled: boolean; error?: string }) {
  return <div className="auth-form-field"><label htmlFor="auth-email">Email</label><input id="auth-email" name="email" type="email" autoComplete="email" inputMode="email" placeholder="ban@example.com" maxLength={254} required disabled={disabled} value={value} onChange={event => onChange(event.target.value)} aria-invalid={Boolean(error)} aria-describedby={error ? "auth-email-error" : undefined} />{error && <p className="auth-field-error" id="auth-email-error">{error}</p>}</div>;
}

function PasswordField({ value, onChange, disabled, label = "Mật khẩu", id = "auth-password", confirm = false, hint, error, newPassword = false }: { value: string; onChange: (value: string) => void; disabled: boolean; label?: string; id?: string; confirm?: boolean; hint?: string; error?: string; newPassword?: boolean }) {
  const [visible, setVisible] = useState(false);
  return <div className="auth-form-field"><label htmlFor={id}>{label}</label><div className="auth-password-wrap"><input id={id} name={id} type={visible ? "text" : "password"} autoComplete={newPassword || confirm || label !== "Mật khẩu" ? "new-password" : "current-password"} minLength={8} maxLength={128} required placeholder={confirm ? "Nhập lại mật khẩu" : "Nhập mật khẩu của bạn"} value={value} disabled={disabled} onChange={event => onChange(event.target.value)} aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined} /><button type="button" disabled={disabled} aria-label={`${visible ? "Ẩn" : "Hiện"} ${label.toLocaleLowerCase("vi-VN")}`} aria-pressed={visible} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}</button></div>{error ? <p className="auth-field-error" id={`${id}-error`}>{error}</p> : hint && <p className="auth-field-hint" id={`${id}-hint`}>{hint}</p>}</div>;
}

function SubmitButton({ pending, children }: { pending: boolean; children: ReactNode }) {
  return <Button type="submit" size="md" className="auth-submit" disabled={pending}>{pending ? <><LoaderCircle size={17} className="auth-spin" aria-hidden="true" />Đang xử lý…</> : <>{children}<ArrowRight size={17} aria-hidden="true" /></>}</Button>;
}

export function LoginPage({ nextPath }: { nextPath?: string }) {
  const { login, status, error: sessionError, refreshSession } = useAuth();
  const router = useRouter();
  const destination = safeNextPath(nextPath);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [unverified, setUnverified] = useState(false);

  useEffect(() => { if (status === "authenticated") router.replace(destination); }, [status, router, destination]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors = { email: isValidEmail(email) ? undefined : "Nhập địa chỉ email hợp lệ.", password: isValidPassword(password) ? undefined : passwordHelp };
    setFieldErrors(errors); setError(null); setUnverified(false);
    if (errors.email || errors.password) return;
    setPending(true);
    try { await login(email, password); setPassword(""); router.replace(destination); }
    catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) setError("Email hoặc mật khẩu không đúng.");
      else if (failure instanceof ApiError && failure.status === 403 && failure.code !== "invalid_origin") { setUnverified(true); setError("Email chưa được xác thực. Chúng tôi đã yêu cầu gửi lại hướng dẫn xác thực. Hãy kiểm tra email trước khi đăng nhập lại."); }
      else setError(requestError(failure));
    } finally { setPending(false); }
  }

  return <AuthFrame title="Đăng nhập" description="Chào mừng bạn trở lại. Tiếp tục bài luyện tập của bạn." footer={<>Bạn chưa có tài khoản? <Link href="/register">Tạo tài khoản</Link></>}>
    {status === "error" && sessionError && <div className="auth-alert auth-session-notice" role="status"><TriangleAlert size={17} aria-hidden="true" /><div><p>{sessionError}</p><Button variant="text" disabled={pending} onClick={() => void refreshSession()}><RefreshCw size={14} aria-hidden="true" />Thử kết nối lại</Button></div></div>}
    <form className="auth-form" onSubmit={submit} noValidate><FormError>{error}{unverified && <Link href="/verify-email" className="auth-alert-link">Hướng dẫn xác thực email<ArrowRight size={13} /></Link>}</FormError><EmailField value={email} onChange={setEmail} disabled={pending} error={fieldErrors.email} /><PasswordField value={password} onChange={setPassword} disabled={pending} error={fieldErrors.password} /><div className="auth-forgot-row"><Link href="/forgot-password">Quên mật khẩu?</Link></div><SubmitButton pending={pending}>Đăng nhập</SubmitButton></form><div className="auth-form-note"><ShieldCheck size={16} aria-hidden="true" /><span>Sử dụng email đã xác thực để truy cập bài làm cá nhân.</span></div>
  </AuthFrame>;
}

export function RegisterPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [pending, setPending] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string; confirmation?: string }>({});

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors = { email: isValidEmail(email) ? undefined : "Nhập địa chỉ email hợp lệ.", password: isValidPassword(password) ? undefined : passwordHelp, confirmation: confirmation === password && confirmation ? undefined : "Mật khẩu nhập lại chưa khớp." };
    setFieldErrors(errors); setError(null);
    if (errors.email || errors.password || errors.confirmation) return;
    setPending(true);
    try { await apiRequest("/auth/register", { ...publicRequest, method: "POST", json: { email: email.trim(), password } }); setSubmitted(true); setPassword(""); setConfirmation(""); }
    catch (failure) { setError(requestError(failure)); }
    finally { setPending(false); }
  }

  return <AuthFrame title={submitted ? "Kiểm tra email của bạn" : "Tạo tài khoản"} description={submitted ? "Xác thực email trước khi bắt đầu luyện tập." : "Một nơi để lưu lại từng bước giải và tiếp tục khi bạn muốn."} footer={<>Đã có tài khoản? <Link href="/login">Đăng nhập</Link></>}>{submitted ? <div className="auth-result"><span className="auth-result-icon"><Mail size={29} aria-hidden="true" /></span><p role="status">Nếu email hợp lệ và chưa được đăng ký, hãy kiểm tra hộp thư để xác thực tài khoản.</p><p className="auth-result-detail">Mở liên kết trong email và xác nhận địa chỉ của bạn. Việc yêu cầu gửi email chưa có nghĩa tài khoản đã được xác thực.</p><LinkButton href="/verify-email" className="auth-submit" variant="outline">Hướng dẫn xác thực<ArrowRight size={16} /></LinkButton><button type="button" className="auth-text-button" onClick={() => { setSubmitted(false); setError(null); }}>Dùng email khác</button></div> : <><form className="auth-form" onSubmit={submit} noValidate><FormError>{error}</FormError><EmailField value={email} onChange={setEmail} disabled={pending} error={fieldErrors.email} /><PasswordField value={password} onChange={setPassword} disabled={pending} label="Mật khẩu mới" hint={passwordHelp} error={fieldErrors.password} /><PasswordField value={confirmation} onChange={setConfirmation} disabled={pending} label="Nhập lại mật khẩu" id="auth-confirm-password" confirm error={fieldErrors.confirmation} /><SubmitButton pending={pending}>Tạo tài khoản</SubmitButton></form><div className="auth-form-note"><ShieldCheck size={16} aria-hidden="true" /><span>Giảng viên được phân quyền có thể xem các bài làm đang hiển thị của bạn để hỗ trợ học tập. Bài làm đã xóa và hội thoại trợ giảng AI luôn được giữ riêng tư.</span></div></>}</AuthFrame>;
}

export function VerifyEmailPage({ token }: { token?: string }) {
  const [state, setState] = useState<"idle" | "pending" | "success" | "invalid" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const validToken = Boolean(token?.trim() && token.length <= 512);
  useEffect(() => { setState("idle"); setError(null); }, [token]);
  async function verify() {
    if (!validToken || state === "pending") return;
    setState("pending"); setError(null);
    try { await apiRequest(`/auth/verify?token=${encodeURIComponent(token!.trim())}`, publicRequest); setState("success"); }
    catch (failure) {
      if (failure instanceof ApiError && (failure.status === 400 || failure.status === 422)) { setState("invalid"); setError("Liên kết xác thực không hợp lệ hoặc không còn sử dụng được. Hãy yêu cầu hướng dẫn xác thực mới."); }
      else { setState("error"); setError(requestError(failure)); }
    }
  }
  return <AuthFrame title={state === "success" ? "Email đã được xác thực" : "Xác thực email"} description={state === "success" ? "Bạn có thể đăng nhập để bắt đầu luyện tập." : "Xác nhận địa chỉ email gắn với tài khoản của bạn."} footer={<Link href="/login"><ArrowLeft size={14} />Quay lại đăng nhập</Link>}><div className="auth-result"><span className={`auth-result-icon ${state === "success" ? "auth-result-success" : ""}`}>{state === "success" ? <CheckCircle2 size={29} aria-hidden="true" /> : <Mail size={29} aria-hidden="true" />}</span><FormError>{error}</FormError>{state === "success" ? <><p role="status">Địa chỉ email đã được xác thực thành công. Đăng nhập bằng email và mật khẩu của bạn để tiếp tục.</p><LinkButton href="/login" className="auth-submit">Đăng nhập<ArrowRight size={16} /></LinkButton></> : validToken && state !== "invalid" ? <><p>Nhấn nút bên dưới để xác nhận email. Bạn sẽ đăng nhập ở bước tiếp theo.</p><Button size="md" className="auth-submit" disabled={state === "pending"} onClick={() => void verify()}>{state === "pending" ? <><LoaderCircle size={17} className="auth-spin" />Đang xác thực…</> : <>Xác nhận email<ArrowRight size={16} /></>}</Button></> : <><p>{!validToken ? "Chưa có mã xác thực hợp lệ trên trang này. Hãy mở đầy đủ liên kết xác thực được gửi tới email của bạn." : "Bạn cần một liên kết xác thực hợp lệ để tiếp tục."}</p><div className="auth-result-detail">Nếu chưa nhận được email, hãy thử đăng nhập bằng thông tin đã đăng ký. Với tài khoản chưa xác thực, hệ thống sẽ yêu cầu gửi lại hướng dẫn.</div><LinkButton href="/login" variant="outline" className="auth-submit">Đăng nhập để gửi lại xác thực<ArrowRight size={16} /></LinkButton></>}</div></AuthFrame>;
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [pending, setPending] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [emailError, setEmailError] = useState<string | undefined>();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(null);
    if (!isValidEmail(email)) { setEmailError("Nhập địa chỉ email hợp lệ."); return; }
    setEmailError(undefined); setPending(true);
    try { await apiRequest("/auth/forgot", { ...publicRequest, method: "POST", json: { email: email.trim() } }); setSubmitted(true); }
    catch (failure) { setError(requestError(failure)); }
    finally { setPending(false); }
  }
  return <AuthFrame title={submitted ? "Yêu cầu đã được tiếp nhận" : "Quên mật khẩu?"} description={submitted ? "Kiểm tra email để biết bước tiếp theo." : "Nhập email đã đăng ký để yêu cầu đặt lại mật khẩu."} footer={<Link href="/login"><ArrowLeft size={14} />Quay lại đăng nhập</Link>}>{submitted ? <div className="auth-result"><span className="auth-result-icon"><Mail size={29} aria-hidden="true" /></span><p role="status">Nếu email đã được xác thực, hướng dẫn đặt lại mật khẩu sẽ được gửi tới hộp thư.</p><p className="auth-result-detail">Mã đặt lại mật khẩu có hiệu lực trong 30 phút và chỉ sử dụng được một lần.</p><LinkButton href="/reset-password" className="auth-submit">Tôi đã có mã đặt lại<ArrowRight size={16} /></LinkButton><button type="button" className="auth-text-button" onClick={() => setSubmitted(false)}>Thử lại hoặc dùng email khác</button></div> : <form className="auth-form" onSubmit={submit} noValidate><FormError>{error}</FormError><EmailField value={email} onChange={setEmail} disabled={pending} error={emailError} /><SubmitButton pending={pending}>Gửi hướng dẫn</SubmitButton><Link className="auth-centered-link" href="/reset-password">Đã có mã? Đặt lại mật khẩu</Link></form>}</AuthFrame>;
}

export function ResetPasswordPage({ token: initialToken }: { token?: string }) {
  const { clearSession } = useAuth();
  const [token, setToken] = useState(initialToken ?? "");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [pending, setPending] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [invalidToken, setInvalidToken] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ token?: string; password?: string; confirmation?: string }>({});
  useEffect(() => { setToken(initialToken ?? ""); setPassword(""); setConfirmation(""); setSubmitted(false); setInvalidToken(false); setError(null); setFieldErrors({}); }, [initialToken]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors = { token: token.trim() && token.trim().length <= 512 ? undefined : "Nhập đầy đủ mã đặt lại mật khẩu trong email.", password: isValidPassword(password) ? undefined : passwordHelp, confirmation: password && confirmation === password ? undefined : "Mật khẩu nhập lại chưa khớp." };
    setFieldErrors(errors); setError(null); setInvalidToken(false);
    if (errors.token || errors.password || errors.confirmation) return;
    setPending(true);
    try { await apiRequest<void>("/auth/reset", { ...publicRequest, method: "POST", json: { token: token.trim(), new_password: password } }); clearSession(); setSubmitted(true); setToken(""); setPassword(""); setConfirmation(""); }
    catch (failure) {
      if (failure instanceof ApiError && failure.status === 400) { setInvalidToken(true); setError("Mã đặt lại mật khẩu không hợp lệ, đã hết hạn hoặc đã được sử dụng. Hãy yêu cầu mã mới."); }
      else setError(requestError(failure));
    } finally { setPending(false); }
  }
  return <AuthFrame title={submitted ? "Mật khẩu đã được thay đổi" : "Đặt lại mật khẩu"} description={submitted ? "Sử dụng mật khẩu mới để đăng nhập lại." : "Nhập mã từ email và chọn mật khẩu mới cho tài khoản."} footer={<Link href="/login"><ArrowLeft size={14} />Quay lại đăng nhập</Link>}>{submitted ? <div className="auth-result"><span className="auth-result-icon auth-result-success"><CheckCircle2 size={29} aria-hidden="true" /></span><p role="status">Mật khẩu đã được đặt lại. Các phiên đăng nhập trước đã kết thúc; bài làm vẫn được giữ trong tài khoản của bạn.</p><LinkButton href="/login" className="auth-submit">Đăng nhập bằng mật khẩu mới<ArrowRight size={16} /></LinkButton></div> : <form className="auth-form" onSubmit={submit} noValidate><FormError>{error}{invalidToken && <Link href="/forgot-password" className="auth-alert-link">Yêu cầu mã đặt lại mới<ArrowRight size={13} /></Link>}</FormError><div className="auth-form-field"><label htmlFor="auth-reset-token">Mã đặt lại mật khẩu</label><div className="auth-token-wrap"><KeyRound size={16} aria-hidden="true" /><input id="auth-reset-token" name="token" type="text" autoComplete="off" spellCheck={false} placeholder="Dán mã trong email của bạn" maxLength={512} required disabled={pending} value={token} onChange={event => setToken(event.target.value)} aria-invalid={Boolean(fieldErrors.token)} aria-describedby={fieldErrors.token ? "auth-token-error" : "auth-token-help"} /></div>{fieldErrors.token ? <p className="auth-field-error" id="auth-token-error">{fieldErrors.token}</p> : <p className="auth-field-hint" id="auth-token-help">Mã có hiệu lực trong 30 phút và chỉ dùng một lần.</p>}</div><PasswordField value={password} onChange={setPassword} disabled={pending} label="Mật khẩu mới" hint={passwordHelp} error={fieldErrors.password} /><PasswordField value={confirmation} onChange={setConfirmation} disabled={pending} label="Nhập lại mật khẩu mới" id="auth-confirm-password" confirm error={fieldErrors.confirmation} /><SubmitButton pending={pending}>Đặt lại mật khẩu</SubmitButton></form>}</AuthFrame>;
}
