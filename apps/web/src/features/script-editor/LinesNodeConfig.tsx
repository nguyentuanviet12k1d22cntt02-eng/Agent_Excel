import { useState } from "react";

import { Field } from "@/components/Field";

import { type Axis, formatLines, parseLines } from "./lines";
import type { NodeField } from "./saveReadiness";
import type { LinesNode } from "./stepContentNodes";

const AXIS_TEXT: Record<Axis, { one: string; example: string }> = {
  cols: { one: "cột", example: "D, E, H hoặc D:F" },
  rows: { one: "dòng", example: "3, 4, 8 hoặc 3-5" },
};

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
  // Ô gõ giữ nguyên chữ đang gõ ("D, " chưa xong); danh sách đã lưu đổi từ nơi khác (hoàn tác) thì gõ lại theo
  const [text, setText] = useState(formatLines(node.lines));
  const [shown, setShown] = useState(node.lines);
  if (shown !== node.lines) {
    setShown(node.lines);
    if (formatLines(parseLines(text, node.axis).lines) !== formatLines(node.lines))
      setText(formatLines(node.lines));
  }
  const parsed = parseLines(text, node.axis);
  const words = AXIS_TEXT[node.axis];
  const typed =
    parsed.invalid.length > 0
      ? `Không đọc được: ${parsed.invalid.join(", ")} (ví dụ ${words.example}).`
      : parsed.duplicated.length > 0
        ? `Bị trùng: ${parsed.duplicated.join(", ")}.`
        : undefined;

  function commit(nextText: string, axis: Axis) {
    setText(nextText);
    const lines = parseLines(nextText, axis).lines;
    onChange({ ...node, axis, lines });
  }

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
          <Field label="Chọn theo">
            {(props) => (
              <select
                {...props}
                className="input"
                disabled={readOnly}
                value={node.axis}
                onChange={(event) => commit(text, event.target.value as Axis)}
              >
                <option value="cols">Cột</option>
                <option value="rows">Dòng</option>
              </select>
            )}
          </Field>
          <Field
            label={`Các ${words.one} cần chọn`}
            hint={
              typed || errors.lines
                ? undefined
                : parsed.lines.length > 0
                  ? `✓ ${String(parsed.lines.length)} ${words.one}: ${formatLines(parsed.lines)}`
                  : `Ví dụ: ${words.example}`
            }
            error={typed ?? errors.lines}
          >
            {(props) => (
              <input
                {...props}
                className="input"
                disabled={readOnly}
                value={text}
                placeholder={words.example}
                onChange={(event) => commit(event.target.value, node.axis)}
              />
            )}
          </Field>
        </div>
        <div className="node-config__col">
          <Field
            label="Lời dẫn"
            hint={`Để trống: “Chọn ${words.one} ${formatLines(parsed.lines) || "…"}.”`}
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
