import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";

import type { OperationInput } from "./authoring";
import type { Criterion } from "./criteriaCatalog";
import { AXIS_TEXT } from "./lines";
import { AxisSelect, LinesField } from "./LinesNodeConfig";
import { NodeFormHeader } from "./NodeFormParts";
import type { NodeField } from "./saveReadiness";
import { type OperationPreview, useOperationPreview } from "./scriptApi";
import {
  type CheckpointNode,
  newBlockId,
  OPERATION_LABELS,
  type OperationAction,
  type OperationNode,
  type StepContentNode,
} from "./stepContentNodes";
import type { EditorUiState } from "./useEditorUiState";
import { useFieldReveal } from "./useFieldReveal";

const CHANGE_LABELS: Record<string, string> = {
  col_hidden: "Ẩn/hiện cột",
  row_hidden: "Ẩn/hiện dòng",
  col_inserted: "Chèn cột",
  row_inserted: "Chèn dòng",
  col_deleted: "Xóa cột",
  row_deleted: "Xóa dòng",
  col_width: "Độ rộng cột",
  row_height: "Chiều cao dòng",
};

/**
 * Khối Thao tác cấu trúc (GĐ4 bước 4.2): ẩn, hiện, chèn, xóa, đổi kích thước cột/dòng theo bố cục lúc làm bước.
 * Backend làm lần lượt các thao tác của bài trên file đề để xem trạng thái sau thao tác này và đề xuất Điểm kiểm tra.
 */
export function OperationNodeConfig({
  node,
  nodes,
  errors,
  readOnly,
  pristine = false,
  revealSignal = 0,
  exerciseId,
  sequence,
  uiState,
  onChange,
  onInsertAfter,
}: {
  node: OperationNode;
  nodes: StepContentNode[];
  errors: Partial<Record<NodeField, string>>;
  readOnly: boolean;
  pristine?: boolean;
  revealSignal?: number;
  exerciseId?: string;
  /** Mọi thao tác của bài và vị trí của khối này (để Backend mô phỏng); không có thì không xem trước được. */
  sequence?: (blockId: string) => { operations: OperationInput[]; index: number };
  uiState?: EditorUiState;
  onChange: (updated: OperationNode) => void;
  onInsertAfter?: (node: StepContentNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const linesField = fieldState("lines", errors.lines, node.lines.length === 0);
  const preview = useOperationPreview(exerciseId ?? "");
  const words = AXIS_TEXT[node.axis];
  const result = preview.data;

  function run() {
    if (!sequence) return;
    const { operations, index } = sequence(node.id);
    if (index < 0) return;
    preview.mutate({ operations, index });
  }

  function addCheckpoint(found: OperationPreview) {
    const checkpoint: CheckpointNode = {
      id: newBlockId(nodes.map((n) => n.id)),
      kind: "checkpoint",
      sheet: found.sheet,
      range: "",
      criteria: found.checks as unknown as Criterion[],
      existing: [],
      passMessage: `Đã ${OPERATION_LABELS[node.action].toLowerCase()} đúng ${words.one}.`,
      failMessage: "",
    };
    onInsertAfter?.(checkpoint);
  }

  const resultSizes = (result?.operation.sizes ?? {}) as Record<string, number>;
  const sizesDiffer =
    node.action === "resize" &&
    node.lines.some((line) => resultSizes[line] !== undefined && resultSizes[line] !== node.sizes[line]);

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Thao tác cấu trúc"
        title={`${OPERATION_LABELS[node.action]} ${words.one} ${node.lines.join(", ") || "…"}`}
        summary="Ghi cột/dòng theo bố cục tại thời điểm học viên làm bước này."
        help={{
          label: "Giải thích về thao tác cấu trúc",
          content:
            "Ghi cột/dòng sau khi các thao tác của bước trước đã thực hiện (đúng như đề bài ghi). Hệ thống sẽ mô phỏng lần lượt trên file đề để biết trạng thái mong đợi và đề xuất tiêu chí kiểm tra.",
        }}
      />

      <div className="node-form__body">
        <Field label="Thao tác">
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={node.action}
              onChange={(event) => onChange({ ...node, action: event.target.value as OperationAction })}
            >
              {(Object.keys(OPERATION_LABELS) as OperationAction[]).map((action) => (
                <option key={action} value={action}>
                  {OPERATION_LABELS[action]}
                </option>
              ))}
            </select>
          )}
        </Field>

        <AxisSelect
          label="Trên"
          axis={node.axis}
          readOnly={readOnly}
          onChange={(axis) => onChange({ ...node, axis, lines: [], sizes: {} })}
        />

        <LinesField
          label={node.action === "insert" ? `Chèn vào trước ${words.one}` : `Các ${words.one}`}
          axis={node.axis}
          lines={node.lines}
          error={linesField.error}
          needsFill={linesField.needsFill}
          onBlur={linesField.onBlur}
          readOnly={readOnly}
          draftKey={`operation:${node.id}:${node.axis}`}
          uiState={uiState}
          onChange={(lines) => onChange({ ...node, lines })}
        />

        {node.action === "insert" && (
          <Field label={`Số ${words.one} chèn`}>
            {(props) => (
              <input
                {...props}
                className="input node-form__input--num"
                type="number"
                min={1}
                max={100}
                disabled={readOnly}
                value={node.count ?? 1}
                onChange={(event) =>
                  onChange({ ...node, count: Math.max(1, Number(event.target.value) || 1) })
                }
              />
            )}
          </Field>
        )}

        {node.action === "resize" && (
          <fieldset className="operation-form__sizes" aria-invalid={errors.sizes ? true : undefined}>
            <legend>
              {node.axis === "cols" ? "Độ rộng sau thao tác (ký tự)" : "Chiều cao sau thao tác (pt)"}
            </legend>
            {node.lines.length === 0 && <p className="small muted">Nhập {words.one} trước.</p>}
            {node.lines.map((line) => (
              <label key={line} className="operation-form__size-row">
                <span>
                  {words.one} {line}
                </span>
                <input
                  className="input node-form__input--num"
                  type="number"
                  min={0}
                  step={0.01}
                  aria-label={`Kích thước ${words.one} ${line}`}
                  disabled={readOnly}
                  value={node.sizes[line] ?? ""}
                  onChange={(event) => {
                    const rest = Object.fromEntries(
                      Object.entries(node.sizes).filter(([key]) => key !== line),
                    );
                    const value = event.target.value;
                    onChange({ ...node, sizes: value === "" ? rest : { ...rest, [line]: Number(value) } });
                  }}
                />
              </label>
            ))}
            {errors.sizes && <p className="field__error">{errors.sizes}</p>}
            <p className="small muted">
              Đề không ghi số đo thì bấm “Xem trạng thái sau thao tác” để lấy theo đáp án.
            </p>
          </fieldset>
        )}

        <div className="node-form__actions">
          <button
            type="button"
            className="btn"
            disabled={!exerciseId || !sequence || preview.isPending || node.lines.length === 0}
            onClick={run}
          >
            {preview.isPending ? "Đang mô phỏng…" : "Xem trạng thái sau thao tác"}
          </button>
        </div>

        <ErrorAlert error={preview.error} title="Chưa mô phỏng được thao tác" />

        {result && (
          <div className="operation-form__preview" role="region" aria-label="Trạng thái sau thao tác">
            <span className="small muted">Trên trang {result.sheet}, sau thao tác:</span>
            <ul>
              {result.changes.map((change, i) => (
                <li key={`${change.kind}:${change.range ?? ""}:${String(i)}`}>
                  {CHANGE_LABELS[change.kind] ?? change.kind} {change.range}
                  {change.before || change.after ? ` (${change.before || "—"} → ${change.after || "—"})` : ""}
                </li>
              ))}
            </ul>
            {sizesDiffer && !readOnly && (
              <div>
                <button
                  type="button"
                  className="btn btn--small"
                  onClick={() => onChange({ ...node, sizes: { ...node.sizes, ...resultSizes } })}
                >
                  Dùng số đo theo đáp án
                </button>
              </div>
            )}
            <span className="small muted">
              Điều kiện đề xuất cho Điểm kiểm tra (đạt sau thao tác, trượt trước):
            </span>
            {result.checks.length > 0 ? (
              <ul aria-label="Điều kiện đề xuất">
                {result.checks.map((check, i) => (
                  <li key={i}>{String(check.description ?? check.type)}</li>
                ))}
              </ul>
            ) : (
              <p className="small muted">
                Không đề xuất được điều kiện: thêm Điểm kiểm tra và chọn tiêu chí bằng tay.
              </p>
            )}
            {result.checks.length > 0 && onInsertAfter && !readOnly && (
              <div>
                <button
                  type="button"
                  className="btn btn--primary btn--small"
                  onClick={() => addCheckpoint(result)}
                >
                  Thêm Điểm kiểm tra với {result.checks.length} điều kiện
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
