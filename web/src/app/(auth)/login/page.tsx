import type { Metadata } from "next";
import { LoginPage } from "@/features/accounts/auth-pages";

export const metadata: Metadata = { title: "Đăng nhập" };

export default async function Page({ searchParams }: { searchParams: Promise<{ next?: string | string[] }> }) {
  const params = await searchParams;
  return <LoginPage nextPath={typeof params.next === "string" ? params.next : undefined} />;
}
