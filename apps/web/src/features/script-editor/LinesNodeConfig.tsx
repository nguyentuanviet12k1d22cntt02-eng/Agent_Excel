import { useState } from "react";

import { Field } from "@/components/Field";
import { SegmentedControl } from "@/components/SegmentedControl";

import { AXIS_TEXT, type Axis, formatLines, parseLines } from "./lines";
import { AdvancedSection, NodeFormHeader } from "./NodeFormParts";
import type { NodeField } from "./saveReadiness";
import type { LinesNode } from "./stepContentNodes";
import type { EditorUiState } from "./useEditorUiState";
import { hintWithRequired, useFieldReveal } from "./useFieldReveal";

const AXIS_OPTIONS = [
  { value: "cols" as const, label: "Cột" },
  { value: "rows" as const, label: "Dòng" },
];

/**
 * Ô gõ danh sách cột/dòng (dùng chung cho Chọn cột/dòng và Thao tác cấu trúc). Giữ nguyên chữ đang gõ ("D, "
 * chưa xong); danh sách đổi từ nơi khác (hoàn tác, đổi trục) thì gõ lại theo danh sách mới.
 */
export function LinesField({
  label,
  axis,
  lines,
  error,
  needsFill = false,
  onBlur,
  readOnly,
  draftKey,
  uiState,
  onChange,
}: {
  label: string;
  axis: Axis;
  lines: string[];
  error?: string;
  needsFill?: boolean;
  onBlur?: () => void;
  readOnly: boolean;
  draftKey?: string;
  uiState?: EditorUiState;
  onChange: (lines: string[]) => void;
}) {
  const savedDraft = draftKey ? uiState?.getTextDraft(draftKey) : undefined;
  const [text, setText] = useState(() => {
    if (savedDraft !== undefined && formatLines(parseLines(savedDraft, axis).lines) === formatLines(lines)) {
      return savedDraft;
    }
    return formatLines(lines);
  });
  const [shown, setShown] = useState({ lines, axis });
  if (shown.lines !== lines || shown.axis !== axis) {
    setShown({ lines, axis });
    if (formatLines(parseLines(text, axis).lines) !== formatLines(lines)) {
      setText(formatLines(lines));
    }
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
          : hintWithRequired(
              needsFill,
              parsed.lines.length > 0
                ? `✓ ${String(parsed.lines.length)} ${words.one}: ${formatLines(parsed.lines)}`
                : `Ví dụ: ${words.example}`,
            )
      }
      error={typed ?? error}
    >
      {(props) => (
        <input
          {...props}
          type="text"
          className="input node-form__input--a1"
          disabled={readOnly}
          value={text}
          placeholder={words.example}
          onBlur={onBlur}
          onChange={(event) => {
            const raw = event.target.value;
            setText(raw);
            if (draftKey) uiState?.setTextDraft(draftKey, raw);
            onChange(parseLines(raw, axis).lines);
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
      {() => (
        <SegmentedControl
          label={label}
          options={AXIS_OPTIONS}
          value={axis}
          disabled={readOnly}
          onChange={onChange}
        />
      )}
    </Field>
  );
}

/** Khối Chọn cột/dòng (GĐ4 bước 4.1): trục, danh sách cột/dòng (cho phép không liền nhau), lời dẫn. */
export function LinesNodeConfig({
  node,
  errors,
  readOnly,
  pristine = false,
  uiState,
  revealSignal = 0,
  onChange,
}: {
  node: LinesNode;
  errors: Partial<Record<NodeField, string>>;
  readOnly: boolean;
  pristine?: boolean;
  uiState?: EditorUiState;
  revealSignal?: number;
  onChange: (updated: LinesNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const linesField = fieldState("lines", errors.lines, node.lines.length === 0);
  const words = AXIS_TEXT[node.axis];
  const headingAxis = node.axis === "cols" ? "Cột" : "Dòng";
  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Chọn cột/dòng"
        title={
          node.lines.length > 0 ? `${headingAxis} ${node.lines.join(", ")}` : `Dẫn học viên chọn ${words.one}`
        }
        summary={`Học viên chọn đúng các ${words.one} này trên trang tính.`}
        help={{
          label: "Cách chọn nhiều cột hoặc dòng",
          content: `Vùng chọn của học viên phải phủ đúng các ${words.one} này (bấm tiêu đề, kéo hay chọn ô đều được). Các ${words.one} không liền nhau thì học viên giữ phím Ctrl khi chọn.`,
        }}
      />

      <div className="node-form__body">
        <AxisSelect
          axis={node.axis}
          readOnly={readOnly}
          onChange={(axis) => onChange({ ...node, axis, lines: [] })}
        />

        <LinesField
          label={`Các ${words.one} cần chọn`}
          axis={node.axis}
          lines={node.lines}
          error={linesField.error}
          needsFill={linesField.needsFill}
          onBlur={linesField.onBlur}
          readOnly={readOnly}
          draftKey={`lines:${node.id}:${node.axis}`}
          uiState={uiState}
          onChange={(lines) => onChange({ ...node, lines })}
        />

        <AdvancedSection
          hasNonDefault={Boolean(node.instruction.trim())}
          hasError={Boolean(errors.message)}
          revealSignal={revealSignal}
        >
          <Field
            label="Lời dẫn"
            hint={`Để trống: “Chọn ${words.one} ${formatLines(node.lines) || "…"}.”`}
            error={errors.message}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(event) => onChange({ ...node, instruction: event.target.value })}
                placeholder="Ví dụ: Chọn tiêu đề cột D → E, giữ Ctrl rồi chọn thêm cột H."
              />
            )}
          </Field>
        </AdvancedSection>
      </div>
    </div>
  );
}
