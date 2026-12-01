import { useState } from "react";

import { Field } from "@/components/Field";

import { AXIS_TEXT, type Axis, formatLines, parseLines } from "./lines";
import type { NodeField } from "./saveReadiness";
import type { LinesNode } from "./stepContentNodes";

/**
 * Ô gõ danh sách cột/dòng (dùng chung cho Chọn cột/dòng và Thao tác cấu trúc). Giữ nguyên chữ đang gõ ("D, "
 * chưa xong); danh sách đổi từ nơi khác (hoàn tác, đổi trục) thì gõ lại theo danh sách mới.
 */
export function LinesField({
  label,
  axis,
  lines,
  error,
  readOnly,
  onChange,
}: {
  label: string;
  axis: Axis;
  lines: string[];
  error?: string;
  readOnly: boolean;
  onChange: (lines: string[]) => void;
}) {
  const [text, setText] = useState(formatLines(lines));
  const [shown, setShown] = useState({ lines, axis });
  if (shown.lines !== lines || shown.axis !== axis) {
    setShown({ lines, axis });
    if (formatLines(parseLines(text, axis).lines) !== formatLines(lines)) setText(formatLines(lines));
  }
  const parsed = parseLines(text, axis);
  const words = AXIS_TEXT[axis];
  const typed =
    parsed.invalid.length > 0
      ? `Không đọc được: ${parsed.invalid.join(", ")} (ví dụ ${words.example}).`
      : parsed.duplicated.length > 0
        ? `Bị trùng: ${parsed.duplicated.join(", ")}.`
        : undefined;
  return (
    <Field
      label={label}
      hint={
        typed || error
          ? undefined
          : parsed.lines.length > 0
            ? `✓ ${String(parsed.lines.length)} ${words.one}: ${formatLines(parsed.lines)}`
            : `Ví dụ: ${words.example}`
      }
      error={typed ?? error}
    >
      {(props) => (
        <input
          {...props}
          className="input"
          disabled={readOnly}
          value={text}
          placeholder={words.example}
          onChange={(event) => {
            setText(event.target.value);
            onChange(parseLines(event.target.value, axis).lines);
          }}
        />
      )}
    </Field>
  );
}

export function AxisSelect({
  axis,
  readOnly,
  onChange,
  label = "Chọn theo",
}: {
  axis: Axis;
  readOnly: boolean;
  onChange: (axis: Axis) => void;
  label?: string;
}) {
  return (
    <Field label={label}>
      {(props) => (
        <select
          {...props}
          className="input"
          disabled={readOnly}
          value={axis}
          onChange={(event) => onChange(event.target.value as Axis)}
        >
          <option value="cols">Cột</option>
          <option value="rows">Dòng</option>
        </select>
      )}
    </Field>
  );
}

/** Khối Chọn cột/dòng (GĐ4 bước 4.1): trục, danh sách cột/dòng (cho phép không liền nhau), lời dẫn. */
export function LinesNodeConfig({
  node,
  errors,
  readOnly,
  onChange,
}: {
  node: LinesNode;
  errors: Partial<Record<NodeField, string>>;
  readOnly: boolean;
  onChange: (updated: LinesNode) => void;
}) {
  const words = AXIS_TEXT[node.axis];
  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Chọn cột/dòng</span>
          <h3>Dẫn học viên chọn cả {words.one}</h3>
          <p className="muted small">
            Vùng chọn của học viên phải phủ đúng các {words.one} này (bấm tiêu đề, kéo hay chọn ô đều được).
            Các {words.one} không liền nhau thì học viên giữ Ctrl khi chọn.
          </p>
        </div>
      </header>
      <div className="node-config__grid">
        <div className="node-config__col">
          <AxisSelect
            axis={node.axis}
            readOnly={readOnly}
            onChange={(axis) => onChange({ ...node, axis, lines: [] })}
          />
          <LinesField
            label={`Các ${words.one} cần chọn`}
            axis={node.axis}
            lines={node.lines}
            error={errors.lines}
            readOnly={readOnly}
            onChange={(lines) => onChange({ ...node, lines })}
          />
        </div>
        <div className="node-config__col">
          <Field
            label="Lời dẫn"
            hint={`Để trống: “Chọn ${words.one} ${formatLines(node.lines) || "…"}.”`}
            error={errors.message}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(event) => onChange({ ...node, instruction: event.target.value })}
                placeholder="Ví dụ: Chọn tiêu đề cột D → E, giữ Ctrl rồi chọn thêm cột H."
              />
            )}
          </Field>
        </div>
      </div>
    </div>
  );
}
