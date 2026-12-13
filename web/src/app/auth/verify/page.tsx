import type { Metadata } from "next";
import { VerifyEmailPage } from "@/features/accounts/auth-pages";

export const metadata: Metadata = { title: "Xác thực email", referrer: "no-referrer" };

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const params = await searchParams;
  return <VerifyEmailPage token={typeof params.token === "string" ? params.token : undefined} />;
}
