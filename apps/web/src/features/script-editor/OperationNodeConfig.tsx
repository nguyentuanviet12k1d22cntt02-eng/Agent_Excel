import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";

import type { OperationInput } from "./authoring";
import type { Criterion } from "./criteriaCatalog";
import { AXIS_TEXT } from "./lines";
import { AxisSelect, LinesField } from "./LinesNodeConfig";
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
 * Backend làm lần lượt các thao tác của bài trên file đề để xem trạng thái sau thao tác này và đề xuất Red Flag.
 */
export function OperationNodeConfig({
  node,
  nodes,
  errors,
  readOnly,
  exerciseId,
  sequence,
  onChange,
  onInsertAfter,
}: {
  node: OperationNode;
  nodes: StepContentNode[];
  errors: Partial<Record<NodeField, string>>;
  readOnly: boolean;
  exerciseId?: string;
  /** Mọi thao tác của bài và vị trí của khối này (để Backend mô phỏng); không có thì không xem trước được. */
  sequence?: (blockId: string) => { operations: OperationInput[]; index: number };
  onChange: (updated: OperationNode) => void;
  onInsertAfter?: (node: StepContentNode) => void;
}) {
  const preview = useOperationPreview(exerciseId ?? "");
  const words = AXIS_TEXT[node.axis];
  const result = preview.data;

  function run() {
    if (!sequence) return;
    const { operations, index } = sequence(node.id);
    if (index < 0) return;
    preview.mutate({ operations, index });
  }

  function addFlag(found: OperationPreview) {
    const flag: CheckpointNode = {
      id: newBlockId(nodes.map((n) => n.id)),
      kind: "checkpoint",
      sheet: found.sheet,
      range: "",
      criteria: found.checks as unknown as Criterion[],
      existing: [],
      passMessage: `Đã ${OPERATION_LABELS[node.action].toLowerCase()} đúng ${words.one}.`,
      failMessage: "",
    };
    onInsertAfter?.(flag);
  }

  const resultSizes = (result?.operation.sizes ?? {}) as Record<string, number>;
  const sizesDiffer =
    node.action === "resize" &&
    node.lines.some((line) => resultSizes[line] !== undefined && resultSizes[line] !== node.sizes[line]);

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Thao tác cấu trúc</span>
          <h3>
            {OPERATION_LABELS[node.action]} {words.one} {node.lines.join(", ") || "…"}
          </h3>
          <p className="muted small">
            Ghi cột/dòng theo bố cục <strong>lúc làm bước này</strong> (sau các thao tác của bước trước), như
            đề bài ghi. Tự kiểm và chấm thử làm lần lượt các thao tác trên file đề để biết trạng thái mong đợi
            sau từng bước.
          </p>
        </div>
      </header>
      <div className="node-config__grid">
        <div className="node-config__col">
          <Field label="Thao tác">
            {(props) => (
              <select
                {...props}
                className="input"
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
            error={errors.lines}
            readOnly={readOnly}
            onChange={(lines) => onChange({ ...node, lines })}
          />
          {node.action === "insert" && (
            <Field label={`Số ${words.one} chèn`}>
              {(props) => (
                <input
                  {...props}
                  className="input"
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
            <fieldset className="hints-editor__marks" aria-invalid={errors.sizes ? true : undefined}>
              <legend className="small">
                {node.axis === "cols" ? "Độ rộng sau thao tác (số ký tự)" : "Chiều cao sau thao tác (pt)"}
              </legend>
              {node.lines.length === 0 && <p className="small muted">Nhập {words.one} trước.</p>}
              {node.lines.map((line) => (
                <label key={line} className="hints-editor__mark">
                  {words.one} {line}
                  <input
                    className="input operation-config__size"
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
        </div>
        <div className="node-config__col">
          <div>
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
            <div className="hints-editor__preview" role="region" aria-label="Trạng thái sau thao tác">
              <span className="small muted">Trên trang {result.sheet}, sau thao tác:</span>
              <ul>
                {result.changes.map((change, i) => (
                  <li key={`${change.kind}:${change.range ?? ""}:${String(i)}`}>
                    {CHANGE_LABELS[change.kind] ?? change.kind} {change.range}
                    {change.before || change.after
                      ? ` (${change.before || "—"} → ${change.after || "—"})`
                      : ""}
                  </li>
                ))}
              </ul>
              {sizesDiffer && (
                <button
                  type="button"
                  className="btn btn--small"
                  disabled={readOnly}
                  onClick={() => onChange({ ...node, sizes: { ...node.sizes, ...resultSizes } })}
                >
                  Dùng số đo theo đáp án
                </button>
              )}
              <span className="small muted">
                Điều kiện đề xuất cho Red Flag (đạt sau thao tác, trượt trước):
              </span>
              {result.checks.length > 0 ? (
                <ul aria-label="Điều kiện đề xuất">
                  {result.checks.map((check, i) => (
                    <li key={i}>{String(check.description ?? check.type)}</li>
                  ))}
                </ul>
              ) : (
                <p className="small muted">
                  Không đề xuất được điều kiện: thêm Red Flag và chọn tiêu chí bằng tay.
                </p>
              )}
              {result.checks.length > 0 && onInsertAfter && (
                <button
                  type="button"
                  className="btn btn--primary btn--small"
                  disabled={readOnly}
                  onClick={() => addFlag(result)}
                >
                  Thêm Red Flag với {result.checks.length} điều kiện
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
