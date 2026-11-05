import { AppShell } from "@/shared/layout/app-shell";
import { LearningProvider } from "@/shared/learning";
import { AuthGate } from "@/features/accounts/auth-context";
import "@/shared/layout/app-shell.css";

export default function LearningLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <AuthGate><LearningProvider><AppShell>{children}</AppShell></LearningProvider></AuthGate>;
}
