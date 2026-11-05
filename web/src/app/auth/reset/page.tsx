import type { Metadata } from "next";
import { ResetPasswordPage } from "@/features/accounts/auth-pages";

export const metadata: Metadata = { title: "Đặt lại mật khẩu", referrer: "no-referrer" };

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const params = await searchParams;
  return <ResetPasswordPage token={typeof params.token === "string" ? params.token : undefined} />;
}
