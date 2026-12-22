import { useId, useState, type ReactNode } from "react";

import { HelpTip } from "@/components/HelpTip";

import "./nodeForm.css";

function ChevronRightIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points="9 18 15 12 9 6" />
    </svg>
  );
}

/** Đầu biểu mẫu khối: chỉ hiển thị loại khối (kèm HelpTip nếu có), tên khối và tối đa một câu giải thích. */
export function NodeFormHeader({
  kindLabel,
  title,
  summary,
  meta,
  help,
}: {
  kindLabel: string;
  title: string;
  summary?: ReactNode;
  meta?: ReactNode;
  help?: { label: string; content: ReactNode };
}) {
  return (
    <header className="node-form__header">
      <div className="node-form__kind-row">
        <span className="node-form__kind">{kindLabel}</span>
        {help && <HelpTip label={help.label}>{help.content}</HelpTip>}
      </div>
      <h3 className="node-form__title">{title}</h3>
      {summary && <p className="node-form__lead">{summary}</p>}
      {meta && <p className="node-form__meta">{meta}</p>}
    </header>
  );
}

/**
 * Mục "Tùy chọn nâng cao": mặc định đóng, tự mở khi bên trong có giá trị khác mặc định hoặc có lỗi.
 * Giữ nội dung trong DOM bằng `hidden` để đóng/mở không làm mất dữ liệu đang nhập.
 * Khi `revealSignal` tăng (từ nút "Đến chỗ sửa") mà bên trong có lỗi, mục tự mở lại ngay.
 */
export function AdvancedSection({
  label = "Tùy chọn nâng cao",
  hasNonDefault = false,
  hasError = false,
  revealSignal = 0,
  children,
}: {
  label?: string;
  hasNonDefault?: boolean;
  hasError?: boolean;
  revealSignal?: number;
  children: ReactNode;
}) {
  const panelId = useId();
  const [open, setOpen] = useState(() => hasNonDefault || hasError);
  const [hadError, setHadError] = useState(hasError);
  const [lastSignal, setLastSignal] = useState(revealSignal);

  if (hasError && (!hadError || revealSignal !== lastSignal)) {
    setHadError(true);
    setLastSignal(revealSignal);
    if (!open) setOpen(true);
  } else {
    if (!hasError && hadError) setHadError(false);
    if (revealSignal !== lastSignal) setLastSignal(revealSignal);
  }

  return (
    <div className="node-advanced" data-advanced-section="true">
      <button
        type="button"
        className="node-advanced__toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((previous) => !previous)}
      >
        <span className="node-advanced__toggle-left">
          <span className="node-advanced__chevron">
            <ChevronRightIcon />
          </span>
          <span>{label}</span>
        </span>
        {hasError ? (
          <span className="node-advanced__tag node-advanced__tag--error">Cần sửa</span>
        ) : (
          !open && hasNonDefault && <span className="node-advanced__tag">Đã tùy chỉnh</span>
        )}
      </button>
      <div id={panelId} className="node-advanced__body" hidden={!open}>
        {children}
      </div>
    </div>
  );
}

/** Khối có vào luồng hướng dẫn (guide) và có ghi vào vùng/thành phần của bước (targets) hay không. */
export function FlowOptions({
  guideLabel,
  targetLabel,
  inGuide,
  inTargets,
  readOnly,
  onChange,
}: {
  guideLabel: string;
  targetLabel: string;
  inGuide: boolean;
  inTargets: boolean;
  readOnly: boolean;
  onChange: (flags: { inGuide: boolean; inTargets: boolean }) => void;
}) {
  return (
    <fieldset className="node-form__flow" disabled={readOnly}>
      <legend>Cách dùng khối này trong bước</legend>
      <label className="node-form__check">
        <input
          type="checkbox"
          checked={inGuide}
          onChange={(e) => onChange({ inGuide: e.target.checked, inTargets })}
        />
        <span>{guideLabel}</span>
      </label>
      <label className="node-form__check">
        <input
          type="checkbox"
          checked={inTargets}
          onChange={(e) => onChange({ inGuide, inTargets: e.target.checked })}
        />
        <span>{targetLabel}</span>
      </label>
      {!inGuide && !inTargets && (
        <p className="field__error" role="alert">
          Khối không hướng dẫn cũng không khoanh vùng: sẽ bị bỏ qua khi lưu.
        </p>
      )}
    </fieldset>
  );
}
