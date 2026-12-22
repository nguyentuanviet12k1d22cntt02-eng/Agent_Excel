import { useState } from "react";

import { Accordion, type AccordionItem } from "@/components/Accordion";
import { EmptyState } from "@/components/EmptyState";
import { Field } from "@/components/Field";
import { SegmentedControl } from "@/components/SegmentedControl";

import type { AuthoringIssue } from "./authoring";
import { describeCode } from "./errorCodes";
import type { CodeOption, FeedbackItem, Severity } from "./feedback";

import "./editorPanels.css";

const SEVERITY_OPTIONS = [
  { value: "error" as const, label: "Lỗi, phải sửa" },
  { value: "info" as const, label: "Nhắc nhẹ, vẫn cho qua" },
];

function revealedIndex(path?: string): string[] {
  const match = path ? /\/feedback\/(\d+)(\/|$)/.exec(path) : null;
  return match?.[1] ? [match[1]] : [];
}

/**
 * Phản hồi khi học viên làm sai (GĐ4, mục 4 của thiết kế): danh sách Accordion mặc định thu gọn,
 * tiêu đề là câu tiếng Việt mô tả tình huống lỗi, mã lỗi kỹ thuật chỉ hiện nhỏ màu xám bên trong,
 * mức độ dùng SegmentedControl và có khung xem trước trên cửa sổ gia sư.
 */
export function FeedbackEditor({
  stepIndex,
  items,
  codes,
  readOnly,
  issues = [],
  revealTarget = null,
  onChange,
}: {
  stepIndex: number;
  items: FeedbackItem[];
  codes: CodeOption[];
  readOnly: boolean;
  /** Lỗi của bước này; lỗi thuộc phản hồi nào lấy theo đường dẫn `/feedback/<i>`. */
  issues?: AuthoringIssue[];
  /** Từ nút "Đến chỗ sửa": tự mở dòng phản hồi chứa lỗi. */
  revealTarget?: { seq: number; path: string } | null;
  onChange: (items: FeedbackItem[]) => void;
}) {
  const [openIds, setOpenIds] = useState<string[]>(() => revealedIndex(revealTarget?.path));
  const [lastStepIndex, setLastStepIndex] = useState(stepIndex);
  const [lastRevealSeq, setLastRevealSeq] = useState(revealTarget?.seq ?? 0);

  if (stepIndex !== lastStepIndex) {
    setLastStepIndex(stepIndex);
    setOpenIds(revealedIndex(revealTarget?.path));
  }
  if (revealTarget && revealTarget.seq !== lastRevealSeq) {
    setLastRevealSeq(revealTarget.seq);
    const target = revealedIndex(revealTarget.path);
    if (target.length > 0) setOpenIds(target);
  }

  const used = new Set(items.map((item) => item.code));
  const free = codes.filter((option) => !used.has(option.code));
  const listIssues = issues.filter((issue) => /\/feedback$/.test(issue.path) && issue.level === "error");

  function set(index: number, patch: Partial<FeedbackItem>) {
    onChange(items.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  function addItem() {
    const first = free[0];
    if (!first) return;
    const nextIndex = items.length;
    onChange([...items, { code: first.code, message: "" }]);
    setOpenIds([String(nextIndex)]);
  }

  const accordionItems: AccordionItem[] = items.map((item, index) => {
    const known = codes.some((option) => option.code === item.code);
    const errors = issues.filter(
      (issue) => issue.level === "error" && new RegExp(`/feedback/${String(index)}(/|$)`).test(issue.path),
    );
    const options = codes.filter((option) => option.code === item.code || !used.has(option.code));
    const n = String(index + 1);
    const severity: Severity = item.severity ?? "error";
    const description = describeCode(item.code);
    const hasError = errors.length > 0 || !known;

    const badge = hasError ? (
      <span className="editor-pill editor-pill--error">Cần sửa</span>
    ) : severity === "info" ? (
      <span className="editor-pill">Nhắc nhẹ</span>
    ) : (
      <span className="editor-pill editor-pill--warn">Lỗi</span>
    );

    return {
      id: String(index),
      title: known ? description : `Tình huống không còn thuộc bước (${item.code})`,
      summary: item.message.trim() ? `“${item.message.trim()}”` : "Chưa nhập lời phản hồi",
      badge,
      hasError,
      actions: !readOnly ? (
        <button
          type="button"
          className="btn btn--small btn--ghost"
          aria-label={`Xóa phản hồi ${n}`}
          onClick={() => {
            onChange(items.filter((_, i) => i !== index));
            setOpenIds([]);
          }}
        >
          Xóa
        </button>
      ) : undefined,
      content: (
        <div className="feedback-item__grid">
          <Field
            label={`Tình huống lỗi ${n}`}
            error={
              !known ? (
                <span role="alert">{`Không điều kiện nào của bước trả mã ${item.code}: chọn tình huống khác hoặc xóa phản hồi này.`}</span>
              ) : undefined
            }
          >
            {(props) => (
              <select
                {...props}
                className="input"
                disabled={readOnly}
                value={item.code}
                onChange={(event) => set(index, { code: event.target.value })}
              >
                {!known && (
                  <option value={item.code}>
                    Không điều kiện nào của bước trả tình huống này ({item.code})
                  </option>
                )}
                {options.map((option) => (
                  <option key={option.code} value={option.code}>
                    {option.description}
                    {option.global ? " (điều kiện chung)" : ""}
                  </option>
                ))}
              </select>
            )}
          </Field>

          <span className="editor-code-muted">
            Mã hệ thống: <code>{item.code}</code>
          </span>

          <div className="field">
            <span className="field__label">Mức độ của phản hồi {n}</span>
            <SegmentedControl
              label={`Mức độ của phản hồi ${n}`}
              options={SEVERITY_OPTIONS}
              value={severity}
              disabled={readOnly}
              onChange={(next) => set(index, { severity: next })}
            />
          </div>

          <Field
            label={`Lời phản hồi ${n}`}
            error={errors.map((issue) => issue.message).join(" ") || undefined}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={3}
                disabled={readOnly}
                value={item.message}
                placeholder={`Nhắc học viên chỗ sai cho tình huống “${description}”, không nêu đáp án.`}
                onChange={(event) => set(index, { message: event.target.value })}
              />
            )}
          </Field>

          <div className="feedback-item__preview" data-severity={severity}>
            <div className="feedback-item__preview-head">
              <strong>Xem trước trên cửa sổ gia sư</strong>
              <span>{severity === "info" ? "Nhắc nhẹ, vẫn cho qua" : "Lỗi, phải sửa"}</span>
            </div>
            <p>{item.message.trim() || "Chưa nhập lời phản hồi."}</p>
          </div>
        </div>
      ),
    };
  });

  return (
    <section
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label={`Phản hồi khi học viên làm sai của bước ${String(stepIndex + 1)}`}
    >
      <header className="editor-panel__head">
        <h3>Khi học viên làm sai, gia sư sẽ nói gì?</h3>
        <p className="muted small">Lỗi nào chưa viết riêng thì gia sư dùng câu có sẵn.</p>
      </header>

      {items.length === 0 ? (
        <EmptyState
          compact
          title="Chưa có phản hồi riêng"
          description="Khi học viên làm sai, gia sư sẽ dùng lời nhắc mặc định."
        />
      ) : (
        <Accordion
          items={accordionItems}
          openIds={openIds}
          onOpenChange={setOpenIds}
          multiple={false}
          keepMounted
          headingLevel={4}
        />
      )}

      {listIssues.map((issue) => (
        <p key={issue.message} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}

      {!readOnly && (
        <div>
          <button
            type="button"
            className="btn btn--small"
            disabled={free.length === 0}
            title={free.length === 0 ? "Mọi tình huống lỗi của bước đã có phản hồi." : undefined}
            onClick={addItem}
          >
            + Viết phản hồi cho lỗi khác
          </button>
        </div>
      )}
    </section>
  );
}
