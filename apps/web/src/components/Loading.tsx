import { useEffect, useState } from "react";

const DEFAULT_SLOW_MS = 5000;

/**
 * Trạng thái đang tải. Khi chờ quá 5 giây (ví dụ máy chủ đang ngủ trên bản miễn phí),
 * tự hiện thêm dòng thông báo để giảng viên yên tâm chờ.
 */
export function Loading({
  label = "Đang tải…",
  fullPage = false,
  slowAfterMs = DEFAULT_SLOW_MS,
}: {
  label?: string;
  fullPage?: boolean;
  slowAfterMs?: number;
}) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), slowAfterMs);
    return () => window.clearTimeout(timer);
  }, [slowAfterMs]);

  return (
    <div className={fullPage ? "loading loading--page" : "loading"} role="status" aria-live="polite">
      <div className="loading__row">
        <span className="spinner" aria-hidden="true" />
        <span>{label}</span>
      </div>
      {slow && <p className="loading__slow">Máy chủ đang khởi động, có thể mất khoảng 1 phút</p>}
    </div>
  );
}
