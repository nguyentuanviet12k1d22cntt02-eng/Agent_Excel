import { type DragEvent, useState } from "react";

import type { Step } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState } from "@/components/EmptyState";
import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";

import type { AuthoringIssue } from "./authoring";
import {
  AlertTriangleIcon,
  ArrowDownIcon,
  ArrowUpIcon,
  CopyIcon,
  PlusIcon,
  TrashIcon,
} from "./components/EditorIcons";
import { move } from "./listOps";
import { stepProblems } from "./saveReadiness";
import { type CheckResult, describeCounts, worstState } from "./selfCheck";
import {
  createDefaultNode,
  duplicateNode,
  MAX_CHECKPOINTS,
  NODE_KIND_META,
  type StepContentNode,
  type StepNodeKind,
  summarizeNode,
} from "./stepContentNodes";

import "./nodeForm.css";

const NODE_KIND_ORDER: StepNodeKind[] = [
  "notice",
  "sheet",
  "range",
  "lines",
  "formula",
  "fill",
  "operation",
  "function",
  "dialog",
  "checkpoint",
  "verify",
  "confirm",
  "question",
];

function isLowerHalf(event: DragEvent<HTMLElement>): boolean {
  const rect = event.currentTarget.getBoundingClientRect();
  return rect.height > 0 && event.clientY > rect.top + rect.height / 2;
}

export interface StepBlocksListProps {
  step: Step;
  stepIndex: number;
  /** Trang tính mặc định của bước (dùng khi khối Chọn vùng không ghi riêng trang tính). */
  stepSheet?: string;
  sheets: string[];
  nodes: StepContentNode[];
  selectedNodeId: string | null;
  readOnly: boolean;
  issues?: AuthoringIssue[];
  checkResults?: Map<string, CheckResult[]>;
  checkLabel?: string;
  onSelectNode: (nodeId: string) => void;
  onChangeNodes?: (nodes: StepContentNode[]) => void;
  onNodeAdded?: (nodeId: string) => void;
}

/**
 * Danh sách khối theo chiều dọc trong thẻ "Nội dung" ở cột giữa: kéo thả đổi thứ tự, chèn vào giữa, nhân bản,
 * xóa khối. Bấm khối nào cột phải đổi ngay cấu hình của khối đó, không cuộn trang.
 */
export function StepBlocksList({
  step,
  stepIndex,
  stepSheet,
  sheets,
  nodes,
  selectedNodeId,
  readOnly,
  issues = [],
  checkResults,
  checkLabel = "Tự kiểm",
  onSelectNode,
  onChangeNodes,
  onNodeAdded,
}: StepBlocksListProps) {
  const [addAt, setAddAt] = useState<number | null>(null);
  const [deletingNode, setDeletingNode] = useState<StepContentNode | null>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dropBefore, setDropBefore] = useState<number | null>(null);

  const fallbackSheet = stepSheet || step.targets.cells[0]?.sheet || sheets[0] || "";
  const activeNode = nodes.find((n) => n.id === selectedNodeId) ?? nodes[0];
  const problems = stepProblems(nodes, issues);
  const problemNodes = new Set(problems.map((p) => p.nodeId).filter(Boolean));
  const stepLevel = problems.filter((p) => p.blocking && !p.nodeId);

  function commit(nextNodes: StepContentNode[]) {
    onChangeNodes?.(nextNodes);
  }

  function moveNode(from: number, to: number) {
    if (from === to || to < 0 || to >= nodes.length) return;
    const nextNodes = move(nodes, from, to - from);
    const moved = nodes[from];
    if (moved) onSelectNode(moved.id);
    commit(nextNodes);
  }

  function endDrag() {
    setDragIndex(null);
    setDropBefore(null);
  }

  function onDragOverRow(event: DragEvent<HTMLElement>, order: number) {
    if (readOnly || dragIndex === null) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setDropBefore(order + Number(isLowerHalf(event)));
  }

  function onDropRow(event: DragEvent<HTMLElement>, before: number) {
    if (readOnly || dragIndex === null) return;
    event.preventDefault();
    const from = dragIndex;
    endDrag();
    moveNode(from, before > from ? before - 1 : before);
  }

  function handleConfirmDelete() {
    if (!deletingNode) return;
    const nextNodes = nodes.filter((n) => n.id !== deletingNode.id);
    commit(nextNodes);
    setDeletingNode(null);
    const nextSelected = nextNodes[0]?.id;
    if (nextSelected) onSelectNode(nextSelected);
  }

  return (
    <section className="step-blocks" aria-label={`Nội dung bước ${String(stepIndex + 1)}`}>
      {stepLevel.map((problem) => (
        <div key={`${problem.path ?? ""}:${problem.message}`} className="alert alert--error" role="alert">
          <strong>{problem.where}:</strong> {problem.message} {problem.fix}
        </div>
      ))}

      {nodes.length === 0 ? (
        <EmptyState
          compact
          title="Chưa có khối nội dung nào"
          description="Thêm khối yêu cầu, chọn vùng, nhập công thức hoặc điểm kiểm tra cho bước này."
          action={
            !readOnly ? (
              <button type="button" className="btn btn--primary" onClick={() => setAddAt(0)}>
                <PlusIcon /> Thêm khối
              </button>
            ) : undefined
          }
        />
      ) : (
        <ol className="step-blocks__list">
          {nodes.map((node, order) => {
            const summary = summarizeNode(node, fallbackSheet);
            const selected = activeNode?.id === node.id;
            const invalid = problemNodes.has(node.id);
            const results = checkResults?.get(node.id);
            const state = results ? worstState(results) : undefined;
            return (
              <li
                key={node.id}
                className="step-blocks__item"
                data-kind={node.kind}
                data-selected={selected ? "true" : undefined}
                data-invalid={invalid ? "true" : undefined}
                data-dragging={dragIndex === order ? "true" : undefined}
                data-drop-before={dragIndex !== null && dropBefore === order ? "true" : undefined}
                data-drop-after={dragIndex !== null && dropBefore === order + 1 ? "true" : undefined}
                onDragOver={(event) => onDragOverRow(event, order)}
                onDrop={(event) => onDropRow(event, order + Number(isLowerHalf(event)))}
              >
                {order > 0 && !readOnly && (
                  <div className="step-blocks__insert-row">
                    <button
                      type="button"
                      className="step-blocks__insert-btn"
                      title="Chèn khối mới vào giữa"
                      aria-label={`Chèn khối giữa khối ${String(order)} và ${String(order + 1)}`}
                      onClick={() => setAddAt(order)}
                    >
                      <PlusIcon size={12} />
                    </button>
                  </div>
                )}

                <div className="step-blocks__row">
                  <button
                    type="button"
                    className="step-blocks__card"
                    aria-label={`${String(order + 1)}. ${summary.tag}: ${summary.title}`}
                    aria-current={selected ? "true" : undefined}
                    draggable={!readOnly && nodes.length > 1}
                    onDragStart={(event) => {
                      event.dataTransfer.effectAllowed = "move";
                      event.dataTransfer.setData("text/plain", node.id);
                      setDragIndex(order);
                    }}
                    onDragEnd={endDrag}
                    onClick={() => onSelectNode(node.id)}
                  >
                    <span className="step-blocks__order" aria-hidden="true">
                      {order + 1}
                    </span>
                    <span className="step-blocks__body">
                      <span className="step-blocks__top">
                        <span className="step-blocks__tag">{summary.tag}</span>
                        {summary.meta && <span className="step-blocks__meta">{summary.meta}</span>}
                      </span>
                      <strong className="step-blocks__title">{summary.title}</strong>
                      {(invalid || (results && state)) && (
                        <span className="step-blocks__badges">
                          {invalid && (
                            <span className="step-blocks__problem">
                              <AlertTriangleIcon size={12} /> Cần sửa
                            </span>
                          )}
                          {results && state && (
                            <span
                              className="self-check__tag"
                              data-state={state}
                              title={results.map((r) => r.message).join(" · ")}
                            >
                              {checkLabel}: {describeCounts(results)}
                            </span>
                          )}
                        </span>
                      )}
                    </span>
                  </button>

                  {!readOnly && (
                    <div className="step-blocks__actions">
                      {nodes.length > 1 && (
                        <>
                          <button
                            type="button"
                            className="step-blocks__action-btn"
                            title="Đưa khối lên trước"
                            aria-label={`Đưa khối ${String(order + 1)} lên trước`}
                            disabled={order === 0}
                            onClick={() => moveNode(order, order - 1)}
                          >
                            <ArrowUpIcon />
                          </button>
                          <button
                            type="button"
                            className="step-blocks__action-btn"
                            title="Đưa khối ra sau"
                            aria-label={`Đưa khối ${String(order + 1)} ra sau`}
                            disabled={order === nodes.length - 1}
                            onClick={() => moveNode(order, order + 1)}
                          >
                            <ArrowDownIcon />
                          </button>
                        </>
                      )}
                      {!(node.kind === "notice" && node.role === "task") && (
                        <button
                          type="button"
                          className="step-blocks__action-btn"
                          title={`Nhân bản ${summary.tag}`}
                          aria-label={`Nhân bản khối ${String(order + 1)}`}
                          onClick={() => {
                            const copy = duplicateNode(node, nodes);
                            commit([...nodes.slice(0, order + 1), copy, ...nodes.slice(order + 1)]);
                            onSelectNode(copy.id);
                          }}
                        >
                          <CopyIcon />
                        </button>
                      )}
                      <button
                        type="button"
                        className="step-blocks__action-btn step-blocks__action-btn--danger"
                        title={`Xóa khối ${String(order + 1)}: ${summary.tag}`}
                        aria-label={`Xóa khối ${String(order + 1)}: ${summary.tag}`}
                        onClick={() => {
                          onSelectNode(node.id);
                          setDeletingNode(node);
                        }}
                      >
                        <TrashIcon />
                      </button>
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}

      {!readOnly && nodes.length > 0 && (
        <div
          className="step-blocks__footer"
          data-drop-before={dragIndex !== null && dropBefore === nodes.length ? "true" : undefined}
          onDragOver={(event) => {
            if (dragIndex === null) return;
            event.preventDefault();
            setDropBefore(nodes.length);
          }}
          onDrop={(event) => onDropRow(event, nodes.length)}
        >
          <button type="button" className="btn step-blocks__add" onClick={() => setAddAt(nodes.length)}>
            <PlusIcon /> Thêm khối
          </button>
        </div>
      )}

      {addAt !== null && (
        <AddNodeKindDialog
          stepIndex={stepIndex}
          checkpointsFull={nodes.filter((n) => n.kind === "checkpoint").length >= MAX_CHECKPOINTS}
          operationTaken={nodes.some((n) => n.kind === "operation")}
          onClose={() => setAddAt(null)}
          onAdd={(kind) => {
            const newNode = createDefaultNode(kind, nodes, step, sheets);
            const at = Math.min(addAt, nodes.length);
            commit([...nodes.slice(0, at), newNode, ...nodes.slice(at)]);
            onNodeAdded?.(newNode.id);
            onSelectNode(newNode.id);
            setAddAt(null);
          }}
        />
      )}

      {deletingNode && (
        <ConfirmDialog
          title={`Xóa ${summarizeNode(deletingNode).tag}`}
          danger
          confirmLabel="Xóa khối"
          onConfirm={handleConfirmDelete}
          onCancel={() => setDeletingNode(null)}
        >
          <p>
            Bạn có chắc chắn muốn xóa khối <strong>{summarizeNode(deletingNode).tag}</strong>: &ldquo;
            <em>{summarizeNode(deletingNode).title}</em>&rdquo; khỏi bước này?
          </p>
        </ConfirmDialog>
      )}
    </section>
  );
}

function AddNodeKindDialog({
  stepIndex,
  checkpointsFull,
  operationTaken = false,
  onClose,
  onAdd,
}: {
  stepIndex: number;
  checkpointsFull: boolean;
  operationTaken?: boolean;
  onClose: () => void;
  onAdd: (kind: StepNodeKind) => void;
}) {
  const [kind, setKind] = useState<StepNodeKind>("notice");

  return (
    <Modal
      title={`Thêm khối mới vào Bước ${String(stepIndex + 1)}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Hủy
          </button>
          <button type="button" className="btn btn--primary" onClick={() => onAdd(kind)}>
            Thêm khối
          </button>
        </>
      }
    >
      <div className="stack">
        <Field label="Chọn loại khối muốn thêm">
          {(fieldProps) => (
            <div {...fieldProps} className="add-kind-list" role="radiogroup" aria-label="Loại khối muốn thêm">
              {NODE_KIND_ORDER.map((itemKind, idx) => {
                const meta = NODE_KIND_META[itemKind];
                const checked = kind === itemKind;
                const taken =
                  (itemKind === "checkpoint" && checkpointsFull) ||
                  (itemKind === "operation" && operationTaken);
                return (
                  <label
                    key={itemKind}
                    className="add-kind-option"
                    data-kind={itemKind}
                    data-selected={checked ? "true" : "false"}
                  >
                    <input
                      type="radio"
                      name="nodeKind"
                      value={itemKind}
                      checked={checked}
                      disabled={taken}
                      onChange={() => setKind(itemKind)}
                    />
                    <div>
                      <strong>
                        {idx + 1}. {meta.label}
                      </strong>
                      <p className="muted small">
                        {taken
                          ? itemKind === "operation"
                            ? "Mỗi bước chỉ có một thao tác cấu trúc."
                            : `Bước này đã đủ ${String(MAX_CHECKPOINTS)} điểm kiểm tra.`
                          : meta.shortDesc}
                      </p>
                    </div>
                  </label>
                );
              })}
            </div>
          )}
        </Field>
      </div>
    </Modal>
  );
}
