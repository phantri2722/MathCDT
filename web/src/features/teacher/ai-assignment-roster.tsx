import { useEffect, useState, type Ref } from "react";
import { Button, Checkbox } from "@/shared/ui/primitives";
import { fetchStudentRoster, isStudentVerified, ROSTER_PAGE_SIZE, type StudentAccount } from "./teacher-roster";

export function AiAssignmentRoster({ selected, onToggle, searchRef, active }: {
  selected: StudentAccount[];
  onToggle: (student: StudentAccount) => void;
  searchRef: Ref<HTMLInputElement>;
  active: boolean;
}) {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [request, setRequest] = useState(0);
  const [page, setPage] = useState<{ items: StudentAccount[]; total: number } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await fetchStudentRoster(query, offset, controller.signal);
        if (!controller.signal.aborted) setPage(response);
      } catch (failure) {
        if (!controller.signal.aborted) {
          setError(failure instanceof Error ? failure.message : "Chưa thể tải danh sách học sinh.");
        }
      }
    }, 180);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [active, query, offset, request]);

  function goTo(nextOffset: number) {
    setPage(null);
    setError("");
    setOffset(nextOffset);
  }

  return (
    <div className="space-y-3">
      <label className="ai-field">
        Tìm học sinh theo email
        <input ref={searchRef} type="search" maxLength={254} value={query} onChange={(event) => {
          setQuery(event.target.value);
          goTo(0);
        }} />
      </label>
      <div className="teacher-student-list" aria-label="Kết quả tìm học sinh">
        {error ? (
          <div className="space-y-2">
            <p role="alert" className="text-danger">{error}</p>
            <Button variant="outline" onClick={() => { setError(""); setRequest(value => value + 1); }}>Thử lại</Button>
          </div>
        ) : page?.items.map(student => (
          <Checkbox
            className="teacher-student-option break-all"
            key={student.id}
            checked={selected.some(item => item.id === student.id)}
            disabled={!isStudentVerified(student)}
            label={isStudentVerified(student) ? student.email : `${student.email} — Chưa xác thực email`}
            onChange={() => onToggle(student)}
          />
        ))}
        <p role="status" className="text-sm text-neutral-70">
          {!page && !error && "Đang tải danh sách học sinh…"}
          {page?.items.length === 0 && "Không tìm thấy học sinh."}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2" aria-label="Phân trang học sinh" role="group">
        <Button variant="outline" disabled={offset === 0} onClick={() => goTo(offset - ROSTER_PAGE_SIZE)}>Trang trước</Button>
        <span role="status" className="text-sm">
          {page && (page.items.length
            ? `${offset + 1}–${offset + page.items.length} / ${page.total}`
            : `0 / ${page.total}`)}
        </span>
        <Button variant="outline" disabled={!page || offset + ROSTER_PAGE_SIZE >= page.total} onClick={() => goTo(offset + ROSTER_PAGE_SIZE)}>Trang sau</Button>
      </div>
      <p role="status" className="text-sm">Đã chọn {selected.length} học sinh</p>
      {selected.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Học sinh đã chọn">
          {selected.map((student, index) => (
            <li key={student.id} className="min-w-0">
              <Button variant="outline" className="break-all" aria-label={`Bỏ chọn ${student.email}`} onClick={() => onToggle(student)}>
                Học sinh {index + 1} · {student.email} ×
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
