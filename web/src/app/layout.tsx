import type { Metadata } from "next";
import localFont from "next/font/local";
import { AuthProvider } from "@/features/accounts/auth-context";
import { PreferencesProvider } from "@/shared/preferences/preferences-context";
import "./globals.css";

// Each weight includes both Vietnamese and Latin glyphs.
const beVietnamPro = localFont({
  src: [
    { path: "./fonts/be-vietnam-pro/BeVietnamPro-Regular.ttf", weight: "400", style: "normal" },
    { path: "./fonts/be-vietnam-pro/BeVietnamPro-Medium.ttf", weight: "500", style: "normal" },
    { path: "./fonts/be-vietnam-pro/BeVietnamPro-SemiBold.ttf", weight: "600", style: "normal" },
    { path: "./fonts/be-vietnam-pro/BeVietnamPro-Bold.ttf", weight: "700", style: "normal" },
  ],
  variable: "--font-ui",
  style: "normal",
  display: "swap",
  preload: true,
  adjustFontFallback: "Arial",
});

export const metadata: Metadata = {
  title: { default: "MathCDT", template: "%s | MathCDT" },
  description: "Luyện tập toán từng bước với phản hồi và hỗ trợ phù hợp.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // Browser extensions such as SwiftRead can add attributes to html before hydration.
    // Keep this exception on the root element so descendant mismatches remain visible.
    <html lang="vi" className={beVietnamPro.variable} data-scroll-behavior="smooth" suppressHydrationWarning>
      <body>
        <a className="skip-link" href="#main-content">Chuyển đến nội dung chính</a>
        <PreferencesProvider>
          <AuthProvider>{children}</AuthProvider>
        </PreferencesProvider>
      </body>
    </html>
  );
}
