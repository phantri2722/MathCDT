"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpen, ChevronRight, CircleHelp, GraduationCap, History, LogOut, Menu, Sigma, SlidersHorizontal } from "lucide-react";
import { useAuth } from "@/features/accounts/auth-context";
import { usePreferences } from "@/shared/preferences/preferences-context";
import { Button, Toggle } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";

const baseLinks = [ { href: "/exercises", label: "Bài tập", icon: BookOpen }, { href: "/history", label: "Lịch sử luyện tập", icon: History } ];
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { theme, fontScale, soundEnabled, setTheme, setFontScale, setSoundEnabled, resetPreferences } = usePreferences();
  const [menuOpen, setMenuOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [prefsOpen, setPrefsOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const isStaff = user?.role === "teacher" || user?.role === "admin";
  const links = isStaff ? [...baseLinks, { href: "/teacher", label: "Giảng viên", icon: GraduationCap }] : baseLinks;
  const roleLabel = user?.role === "admin" ? "Quản trị viên" : user?.role === "teacher" ? "Giảng viên" : "Tài khoản học tập";
  const currentPage = pathname.startsWith("/practice/") ? "Luyện tập" : pathname === "/history" ? "Lịch sử luyện tập" : pathname.startsWith("/teacher") ? "Giảng viên" : "Bài tập";

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "?" || event.ctrlKey || event.metaKey || event.altKey) return;
      if (document.querySelector("dialog[open]")) return;
      const path = event.composedPath();
      const editable = path.some((node) => {
        if (!(node instanceof HTMLElement)) return false;
        const tag = node.tagName;
        return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "MATH-FIELD" || node.isContentEditable;
      });
      if (editable) return;
      event.preventDefault();
      setHelpOpen(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);
  async function signOut() {
    setLoggingOut(true); setLogoutError(null);
    try { await logout(); window.location.assign("/login"); }
    catch (failure) { setLogoutError(failure instanceof Error ? failure.message : "Chưa thể đăng xuất. Vui lòng thử lại."); setLoggingOut(false); }
  }
  function Navigation({ mobile = false }: { mobile?: boolean }) {
    return <nav className="app-navigation" aria-label={mobile ? "Điều hướng trên điện thoại" : "Điều hướng chính"}>{links.map(({ href, label, icon: Icon }) => {
      const active = pathname === href || href === "/exercises" && pathname.startsWith("/practice/");
      return <Link key={href} href={href} className={`app-nav-link ${active ? "is-active" : ""}`} aria-current={active ? "page" : undefined} onClick={() => setMenuOpen(false)}><Icon size={18} strokeWidth={1.5} aria-hidden="true" /><span>{label}</span>{active && <ChevronRight size={14} aria-hidden="true" />}</Link>;
    })}</nav>;
  }
  return <div className="app-shell">
    <div className="app-content"><header className="app-topbar"><Link href="/exercises" className="app-brand" aria-label="MathCDT — Bài tập"><span className="app-brand-icon"><Sigma size={26} strokeWidth={1.75} aria-hidden="true" /></span><span><strong>MathCDT</strong></span></Link><div className="app-desktop-links"><Navigation /></div><div className="app-topbar-start"><button type="button" className="icon-button app-mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Mở menu điều hướng"><Menu size={22} /></button></div><div className="app-topbar-end"><div className="app-user"><span className="app-avatar" aria-hidden="true">{user?.email.slice(0, 2).toUpperCase()}</span><span className="app-user-details"><strong title={user?.email}>{user?.email}</strong><small>{roleLabel}</small></span></div><Button variant="text" className="app-prefs-button" aria-label="Tùy chỉnh hiển thị" onClick={() => setPrefsOpen(true)}><SlidersHorizontal size={17} aria-hidden="true" /><span>Hiển thị</span></Button><Button variant="text" className="app-logout" disabled={loggingOut} aria-label="Đăng xuất" onClick={() => void signOut()}><LogOut size={17} aria-hidden="true" /><span>{loggingOut ? "Đang thoát…" : "Đăng xuất"}</span></Button></div></header>
      {logoutError && <p role="alert" className="app-logout-error">{logoutError}</p>}
      <main id="main-content" className="app-main" tabIndex={-1}><nav aria-label="Đường dẫn" className="app-breadcrumb">{pathname === "/exercises" ? <span aria-current="page">{currentPage}</span> : <><Link href="/exercises">Học tập</Link><ChevronRight size={14} aria-hidden="true" /><span aria-current="page">{currentPage}</span></>}</nav>{children}</main><footer className="app-footer"><span>MathCDT — Từng bước hiểu, từng bước tiến bộ.</span><button type="button" onClick={() => setHelpOpen(true)}>Hướng dẫn sử dụng<CircleHelp size={14} aria-hidden="true" /></button></footer>
    </div>
    <Modal title="Không gian học tập" open={menuOpen} onClose={() => setMenuOpen(false)}><Navigation mobile /></Modal>
    <Modal title="Luyện tập cùng MathCDT" open={helpOpen} onClose={() => setHelpOpen(false)} actions={<Button size="md" onClick={() => setHelpOpen(false)}>Đã hiểu</Button>}><ol className="app-help-steps"><li><strong>Chọn một bài tập.</strong> Mở bài mới, bài được giảng viên giao hoặc tiếp tục bài đang làm từ danh sách.</li><li><strong>Nhập lời giải bằng toán học.</strong> Dùng bàn phím ảo 2 tab (<em>Cơ bản</em> và <em>Hàm &amp; Ký hiệu</em>) hoặc gõ cú pháp trực tiếp để nhập bước biến đổi hay đáp án cuối, rồi nhấn Enter để gửi. Bạn có thể sửa lại bước trước hoặc hoàn tác bước vừa xóa.</li><li><strong>Chủ động chọn hỗ trợ.</strong> Chọn bước cần trao đổi và mức hỗ trợ, từ giải thích đến lời giải đầy đủ. Hội thoại được lưu cùng bài làm và giữ riêng tư.</li>{isStaff && <li><strong>Không gian Giảng viên.</strong> Soạn đề có kiểm tra trước bằng STACK, giao bài cho học sinh đã xác thực email và theo dõi tiến độ làm bài (hội thoại AI của học sinh luôn được giữ riêng tư).</li>}</ol><div className="app-shortcuts-box"><strong>Phím tắt nhanh</strong><ul><li><code>/</code> — Tìm nhanh (ở danh sách bài tập hoặc lịch sử) hay chuyển tới ô hỏi Trợ giảng (khi luyện tập)</li><li><code>Alt + N</code> / <code>Alt + T</code> — Chuyển nhanh tới ô nhập bước giải hoặc khung Trợ giảng</li><li><code>Enter</code> / <code>Shift + Enter</code> — Gửi bước hoặc xuống dòng; <code>Escape</code> — Đóng hộp thoại</li><li><code>?</code> — Mở nhanh bảng hướng dẫn này</li></ul></div><p className="app-save-note">Nếu mất kết nối, giữ trang đang mở và gửi lại bước chưa lưu. Bạn có thể mở các bài đã lưu từ lịch sử trên thiết bị khác sau khi đăng nhập.</p></Modal>
    <Modal title="Tùy chỉnh hiển thị" open={prefsOpen} onClose={() => setPrefsOpen(false)} actions={<><Button variant="outline" size="md" onClick={resetPreferences}>Đặt lại mặc định</Button><Button size="md" onClick={() => setPrefsOpen(false)}>Xong</Button></>}>
      <div className="app-prefs-grid">
        <div className="app-prefs-group">
          <span className="app-prefs-label">Giao diện</span>
          <div className="app-prefs-options" role="group" aria-label="Chọn giao diện">
            <Button variant={theme === "light" ? "primary" : "outline"} size="sm" aria-pressed={theme === "light"} onClick={() => setTheme("light")}>Sáng</Button>
            <Button variant={theme === "dark" ? "primary" : "outline"} size="sm" aria-pressed={theme === "dark"} onClick={() => setTheme("dark")}>Tối</Button>
          </div>
        </div>
        <div className="app-prefs-group">
          <span className="app-prefs-label">Cỡ chữ</span>
          <div className="app-prefs-options" role="group" aria-label="Chọn cỡ chữ">
            <Button variant={fontScale === "normal" ? "primary" : "outline"} size="sm" aria-pressed={fontScale === "normal"} onClick={() => setFontScale("normal")}>Mặc định</Button>
            <Button variant={fontScale === "large" ? "primary" : "outline"} size="sm" aria-pressed={fontScale === "large"} onClick={() => setFontScale("large")}>Lớn</Button>
          </div>
        </div>
        <div className="app-prefs-group">
          <span className="app-prefs-label">Âm thanh phản hồi</span>
          <Toggle checked={soundEnabled} onCheckedChange={setSoundEnabled} label="Phát âm báo nhẹ khi chấm bước giải" />
          <p className="app-prefs-hint">Mặc định tắt để tránh gây xao nhãng.</p>
        </div>
      </div>
    </Modal>
  </div>;
}
