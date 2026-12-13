import type { Metadata } from "next";
import { PracticeHistory } from "@/features/practice/practice-history";

export const metadata: Metadata = { title: "Lịch sử luyện tập" };

export default function HistoryPage() { return <PracticeHistory />; }
