"use client";

import { PageState } from "@/shared/ui/page-state";

export default function LearningError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <PageState title="Chưa thể hiển thị trang" message="Đã có lỗi khi mở trang học tập. Bạn có thể thử tải lại phần nội dung này." onRetry={reset} />;
}
