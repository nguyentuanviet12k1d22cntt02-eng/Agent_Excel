import { useEffect, useId, useRef, type KeyboardEvent } from "react";

import type { Script } from "@/api/types";

import { type AuthoringDoc, type AuthoringIssue, fixHint, issueStepIndex } from "./authoring";
import { AlertTriangleIcon } from "./components/EditorIcons";
import { WHOLE_TAB_LABELS, wholeTabOfPath } from "./problemTarget";

export interface ProblemsPopoverProps {
  doc: AuthoringDoc;
  script: Script;
  errors: readonly AuthoringIssue[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onGoTo: (issue: AuthoringIssue) => void;
}

/**
 * Nút "N lỗi cần sửa" trên thanh trên: bấm mở danh sách lỗi, mỗi dòng ghi lỗi, cách sửa và nút "Đến chỗ sửa"
 * tự chọn đúng bước/mục Cả bài, đúng thẻ, đúng khối và đặt con trỏ vào ô sai.
 */
export function ProblemsPopover({ doc, script, errors, open, onOpenChange, onGoTo }: ProblemsPopoverProps) {
  const popoverId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) {
        onOpenChange(false);
      }
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open, onOpenChange]);

  if (errors.length === 0) return null;

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape" && open) {
      event.preventDefault();
      onOpenChange(false);
      triggerRef.current?.focus();
    }
  }

  return (
    <div ref={rootRef} className="studio-problems" onKeyDown={handleKeyDown}>
      <button
        ref={triggerRef}
        type="button"
        className="btn btn--danger btn--small studio-problems__trigger"
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        onClick={() => onOpenChange(!open)}
      >
        <AlertTriangleIcon /> {errors.length} lỗi cần sửa
      </button>

      {open && (
        <div
          id={popoverId}
          className="studio-problems__popover"
          role="region"
          aria-label="Chỗ cần sửa để lưu thành bản kịch bản"
        >
          <div className="studio-problems__head">
            <strong>Còn {errors.length} lỗi cần sửa trước khi lưu thành bản kịch bản</strong>
            <button
              type="button"
              className="btn btn--ghost btn--small"
              aria-label="Đóng danh sách lỗi"
              onClick={() => {
                onOpenChange(false);
                triggerRef.current?.focus();
              }}
            >
              Đóng
            </button>
          </div>
          <p className="muted small studio-problems__sub">
            Bản đang soạn vẫn tự lưu bình thường. Bấm “Đến chỗ sửa” để mở đúng ô cần điền.
          </p>
          <ul className="studio-problems__list">
            {errors.map((issue) => {
              const stepIdx = issueStepIndex(doc, issue.path);
              const step = stepIdx === undefined ? undefined : script.steps[stepIdx];
              const wholeTab = step ? undefined : wholeTabOfPath(issue.path);
              return (
                <li key={`${issue.path}:${issue.code}`} className="studio-problems__item">
                  <div className="studio-problems__copy">
                    <p className="studio-problems__what">
                      {step ? (
                        <strong>Bước “{step.title || "Bước chưa có tên"}”</strong>
                      ) : wholeTab ? (
                        <strong>Cả bài · {WHOLE_TAB_LABELS[wholeTab]}</strong>
                      ) : (
                        <strong>Cả kịch bản</strong>
                      )}
                      : <span className="studio-problems__error">{issue.message}</span>
                    </p>
                    <p className="studio-problems__fix small muted">
                      <strong>Cách sửa:</strong> {fixHint(issue)}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn btn--small"
                    onClick={() => {
                      onOpenChange(false);
                      onGoTo(issue);
                    }}
                  >
                    Đến chỗ sửa
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
