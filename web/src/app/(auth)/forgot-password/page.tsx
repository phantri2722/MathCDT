import type { Metadata } from "next";
import { ForgotPasswordPage } from "@/features/accounts/auth-pages";

export const metadata: Metadata = { title: "Quên mật khẩu" };

export default function Page() { return <ForgotPasswordPage />; }
