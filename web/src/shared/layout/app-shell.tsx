"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, BookOpen, ChevronRight, CircleHelp, History, LogOut, Menu, Sigma } from "lucide-react";
import { useAuth } from "@/features/accounts/auth-context";
import { Button } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";

const links = [ { href: "/exercises", label: "Bài tập", icon: BookOpen }, { href: "/history", label: "Lịch sử luyện tập", icon: History } ];
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const currentPage = pathname.startsWith("/practice/") ? "Luyện tập" : pathname === "/history" ? "Lịch sử luyện tập" : "Bài tập";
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
    <aside className="app-sidebar"><Link href="/exercises" className="app-brand" aria-label="MathCDT — Bài tập"><span className="app-brand-icon"><Sigma size={26} strokeWidth={1.75} aria-hidden="true" /></span><span><strong>MathCDT</strong><small>Luyện tập toán từng bước</small></span></Link><div className="app-nav-section-label">Không gian học tập</div><Navigation />
      <div className="app-sidebar-bottom"><div className="app-help-card"><CircleHelp size={22} strokeWidth={1.5} aria-hidden="true" /><h2>Mỗi bước đều có ý nghĩa</h2><p>Thử tự giải, kiểm tra và nhận gợi ý khi bạn cần.</p><button type="button" onClick={() => setHelpOpen(true)}>Hướng dẫn luyện tập<ArrowUpRight size={14} aria-hidden="true" /></button></div><div className="app-sidebar-caption">MathCDT · Học qua từng bước</div></div>
    </aside>
    <div className="app-content"><header className="app-topbar"><div className="app-topbar-start"><button type="button" className="icon-button app-mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Mở menu điều hướng"><Menu size={22} /></button><nav aria-label="Đường dẫn" className="app-breadcrumb"><a href="/exercises">Học tập</a><ChevronRight size={14} aria-hidden="true" /><span aria-current="page">{currentPage}</span></nav></div><div className="app-topbar-end"><div className="app-user"><span className="app-avatar" aria-hidden="true">{user?.email.slice(0, 2).toUpperCase()}</span><span className="app-user-details"><strong title={user?.email}>{user?.email}</strong><small>Tài khoản học tập</small></span></div><Button variant="text" className="app-logout" disabled={loggingOut} aria-label="Đăng xuất" onClick={() => void signOut()}><LogOut size={17} aria-hidden="true" /><span>{loggingOut ? "Đang thoát…" : "Đăng xuất"}</span></Button></div></header>
      {logoutError && <p role="alert" className="app-logout-error">{logoutError}</p>}
      <main id="main-content" className="app-main" tabIndex={-1}>{children}</main><footer className="app-footer"><span>MathCDT — Từng bước hiểu, từng bước tiến bộ.</span><button type="button" onClick={() => setHelpOpen(true)}>Hướng dẫn sử dụng<CircleHelp size={14} aria-hidden="true" /></button></footer>
    </div>
    <Modal title="Không gian học tập" open={menuOpen} onClose={() => setMenuOpen(false)}><Navigation mobile /></Modal>
    <Modal title="Luyện tập cùng MathCDT" open={helpOpen} onClose={() => setHelpOpen(false)} actions={<Button size="md" onClick={() => setHelpOpen(false)}>Đã hiểu</Button>}><ol className="app-help-steps"><li><strong>Chọn một bài tập.</strong> Mở bài mới hoặc tiếp tục bài đang làm từ danh sách.</li><li><strong>Giải từng bước.</strong> Nhập một phương trình rồi nhấn Enter để gửi. Bước được lưu khi máy chủ xác nhận. Bạn có thể sửa lại các bước trước.</li><li><strong>Chủ động chọn hỗ trợ.</strong> Chọn bước cần trao đổi và mức hỗ trợ, từ giải thích đến lời giải đầy đủ. Hội thoại được lưu cùng bài làm.</li></ol><p className="app-save-note">Nếu mất kết nối, giữ trang đang mở và gửi lại bước chưa lưu. Bạn có thể mở các bài đã lưu từ lịch sử trên thiết bị khác sau khi đăng nhập.</p></Modal>
  </div>;
}
