import type { ReactNode } from "react";

import "./ui.css";

export type ProgressStepState = "done" | "current" | "upcoming";

export interface ProgressStepItem {
  id: string;
  label: string;
  state: ProgressStepState;
}

export interface ProgressStepsProps {
  steps: readonly ProgressStepItem[];
  /** Nhãn trình đọc màn hình cho toàn bộ dải tiến trình. */
  label?: string;
  /** Ghi chú hiển thị cuối dải (ví dụ "Học viên chưa thấy bài này"). */
  note?: ReactNode;
  noteTone?: "muted" | "success" | "warning";
  className?: string;
}

const STATE_SR_TEXT: Record<ProgressStepState, string> = {
  done: "đã hoàn thành",
  current: "đang ở chặng này",
  upcoming: "chưa tới",
};

function CheckIcon() {
  return (
    <svg
      width="10"
      height="10"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

/**
 * Dải tiến trình các chặng (ví dụ Soạn → Chạy thử → Gửi duyệt → Duyệt → Phát hành).
 * Chỉ hiển thị trạng thái thật, kèm biểu tượng và chữ cho trình đọc màn hình.
 */
export function ProgressSteps({
  steps,
  label = "Tiến trình phát hành kịch bản",
  note,
  noteTone = "muted",
  className = "",
}: ProgressStepsProps) {
  return (
    <div className={`ui-progress${className ? ` ${className}` : ""}`} role="region" aria-label={label}>
      <ol className="ui-progress__list">
        {steps.map((step) => (
          <li
            key={step.id}
            className="ui-progress__step"
            data-state={step.state}
            aria-current={step.state === "current" ? "step" : undefined}
          >
            <span className="ui-progress__marker" aria-hidden="true">
              {step.state === "done" && <CheckIcon />}
              {step.state === "current" && <span className="ui-progress__dot" />}
            </span>
            <span>{step.label}</span>
            <span className="sr-only"> ({STATE_SR_TEXT[step.state]})</span>
          </li>
        ))}
      </ol>
      {note && <span className={`ui-progress__note ui-progress__note--${noteTone}`}>{note}</span>}
    </div>
  );
}
