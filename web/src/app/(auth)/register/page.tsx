import type { Metadata } from "next";
import { RegisterPage } from "@/features/accounts/auth-pages";

export const metadata: Metadata = { title: "Tạo tài khoản" };

export default function Page() { return <RegisterPage />; }
