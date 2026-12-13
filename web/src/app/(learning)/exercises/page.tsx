import type { Metadata } from "next";
import { ExerciseCatalog } from "@/features/exercises/exercise-catalog";

export const metadata: Metadata = { title: "Bài tập" };

export default function ExercisesPage() { return <ExerciseCatalog />; }
