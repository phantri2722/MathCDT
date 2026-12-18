import { apiRequest } from "@/shared/api/client";

export interface StudentAccount {
  id: string;
  email: string;
  role: string;
  verified?: boolean;
  verified_at?: string | null;
}

export function isStudentVerified(student: StudentAccount): boolean {
  return Boolean(student.verified ?? student.verified_at);
}

export const ROSTER_PAGE_SIZE = 50;

export function fetchStudentRoster(query: string, offset = 0, signal?: AbortSignal) {
  const params = new URLSearchParams({
    role: "student", limit: String(ROSTER_PAGE_SIZE), offset: String(offset),
  });
  if (query.trim()) params.set("q", query.trim());
  return apiRequest<{ items: StudentAccount[]; total: number }>(`/accounts?${params}`, { signal });
}
