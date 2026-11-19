import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { PracticeWorkspace } from "@/features/practice/practice-workspace";

type Props = { params: Promise<{ attemptId: string }> };
export const metadata: Metadata = { title: "Luyện tập từng bước" };

export default async function PracticePage({ params }: Props) {
  const { attemptId } = await params;
  if (["linear-distribute", "linear-two-step", "linear-both-sides", "linear-fraction"].includes(attemptId)) redirect("/exercises");
  if (!/^[1-9]\d{0,18}$/.test(attemptId)) notFound();
  return <PracticeWorkspace attemptId={attemptId} />;
}
