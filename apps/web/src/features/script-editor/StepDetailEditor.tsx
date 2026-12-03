import { type DragEvent, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import type { Step } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";

import { DiagramCard } from "./components/DiagramCard";
import { CollapseIcon, EditIcon } from "./components/EditorIcons";
import { NodeConfigPanel } from "./NodeConfigPanel";
import type { AuthoringIssue, OperationInput } from "./authoring";
import {
  createDefaultNode,
  duplicateNode,
  MAX_CHECKPOINTS,
  NODE_KIND_META,
  type StepContentNode,
  type StepNodeKind,
  summarizeNode,
} from "./stepContentNodes";
import { isAfterCard } from "./dragSlot";
import { fieldErrorsByNode, stepProblems } from "./saveReadiness";
import { move } from "./listOps";

import "./stepDetail.css";
import { type CheckResult, describeCounts, worstState } from "./selfCheck";

function TrashIcon({ size = 13 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={size <= 12 ? 2.5 : 2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points="3 6 5 6 21 6" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
    </svg>
  );
}

function ArrowIcon({ direction }: { direction: "left" | "right" }) {
  return (
    <svg
      width={12}
      height={12}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points={direction === "left" ? "15 18 9 12 15 6" : "9 18 15 12 9 6"} />
    </svg>
  );
}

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

export function StepDetailEditor({
  exerciseId,
  step,
  index,
  sheets,
  readOnly,
  issues = [],
  nodes,
  focus,
  checkResults,
  checkLabel = "Tự kiểm",
  onChangeNodes,
  onDeleteStep,
  diagramHost,
  operationSequence,
}: {
  /** Mọi thao tác cấu trúc của bài (khối đang sửa của bước này) và vị trí của khối `blockId`. */
  operationSequence?: (
    nodes: StepContentNode[],
    blockId: string,
  ) => { operations: OperationInput[]; index: number };
  /** Ô trong khung của bước đang chọn (trên sơ đồ kịch bản): sơ đồ nội dung được vẽ lồng vào đó. */
  diagramHost?: HTMLElement | null;
  exerciseId?: string;
  step: Step;
  index: number;
  total?: number;
  sheets: string[];
  readOnly: boolean;
  /** Lỗi và cảnh báo của Backend thuộc bước này (gắn khối bằng block_id). */
  issues?: AuthoringIssue[];
  /** Kết quả "Kiểm trên đề và đáp án" theo khối (GĐ8 bước 8.1). */
  checkResults?: Map<string, CheckResult[]>;
  /** Tiền tố của nhãn kết quả trên thẻ khối ("Tự kiểm", "Trên Excel"). */
  checkLabel?: string;
  /** Các khối của bước theo thứ tự trên sơ đồ (khối của tài liệu soạn). */
  nodes: StepContentNode[];
  onChangeNodes?: (nodes: StepContentNode[]) => void;
  /** "Mở chỗ cần sửa": chọn khối này và đưa con trỏ vào ô đang báo lỗi. `seq` đổi mỗi lần bấm. */
  focus?: { blockId: string; seq: number } | null;
  onDeleteStep?: () => void;
  onClose?: () => void;
}) {
  const [collapsedStepId, setCollapsedStepId] = useState<string | null>(null);
  const isCollapsed = collapsedStepId === step.id;
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [addAt, setAddAt] = useState<number | null>(null);
  const [deletingNode, setDeletingNode] = useState<StepContentNode | null>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dropBefore, setDropBefore] = useState<number | null>(null);
  const configSectionRef = useRef<HTMLDivElement | null>(null);

  const primaryCell = step.targets.cells[0];
  const currentSheet = primaryCell?.sheet ?? sheets[0] ?? "";
  const activeNode = nodes.find((n) => n.id === selectedNodeId) ?? nodes[0];
  const problems = stepProblems(nodes, issues);
  const problemNodes = new Set(problems.map((p) => p.nodeId).filter(Boolean));
  const fieldErrors = fieldErrorsByNode(problems);
  // Lỗi của bước không gắn được vào khối nào (ví dụ đã xóa khối Yêu cầu bước): báo đỏ ở đầu sơ đồ
  const stepLevel = problems.filter((p) => p.blocking && !p.nodeId);

  // Đến chỗ lỗi: mỗi lần bấm (seq mới) thì chọn đúng khối và mở sơ đồ; sau khi vẽ thì đặt con trỏ vào ô lỗi
  const [handledFocus, setHandledFocus] = useState(0);
  if (focus && focus.seq !== handledFocus) {
    setHandledFocus(focus.seq);
    setSelectedNodeId(focus.blockId);
    setCollapsedStepId(null);
  }
  useEffect(() => {
    if (!focus) return;
    const frame = window.requestAnimationFrame(() => {
      const panel = configSectionRef.current;
      if (panel && typeof panel.scrollIntoView === "function") panel.scrollIntoView({ block: "nearest" });
      panel?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [focus]);

  function focusConfigPanel() {
    const el = configSectionRef.current;
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  function commitNodes(nextNodes: StepContentNode[]) {
    onChangeNodes?.(nextNodes);
  }

  function handleUpdateNode(updated: StepContentNode) {
    const nextNodes = nodes.map((n) => (n.id === updated.id ? updated : n));
    commitNodes(nextNodes);
  }

  function moveNode(from: number, to: number) {
    if (from === to || to < 0 || to >= nodes.length) return;
    const nextNodes = move(nodes, from, to - from);
    const moved = nodes[from];
    if (moved) setSelectedNodeId(moved.id);
    commitNodes(nextNodes);
  }

  function endDrag() {
    setDragIndex(null);
    setDropBefore(null);
  }

  function dragOver(event: DragEvent<HTMLElement>, order: number) {
    if (readOnly || dragIndex === null) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setDropBefore(order + Number(isAfterCard(event)));
  }

  function dropOn(event: DragEvent<HTMLElement>, before: number) {
    if (readOnly || dragIndex === null) return;
    event.preventDefault();
    const from = dragIndex;
    endDrag();
    moveNode(from, before > from ? before - 1 : before);
  }

  function handleConfirmDelete() {
    if (!deletingNode) return;
    const nextNodes = nodes.filter((n) => n.id !== deletingNode.id);
    commitNodes(nextNodes);
    setDeletingNode(null);
    setSelectedNodeId(nextNodes[0]?.id ?? null);
  }

  const diagram = (
    <>
      <div
        className="step-process-canvas"
        role="region"
        aria-label={`Sơ đồ nội dung bước ${String(index + 1)}`}
      >
        <header className="block-canvas__toolbar">
          <div>
            <h2>
              Sơ đồ nội dung của bước
              {isCollapsed && <span className="step-process__collapsed-badge">Đã thu gọn</span>}
            </h2>
            <p className="muted small">
              Thêm node để chọn loại nội dung và cấu hình chi tiết ở bảng phía dưới. Kéo thả khối hoặc bấm ◀ ▶
              trên khối để đổi thứ tự.
            </p>
          </div>
          <div className="row step-process__toolbar-actions">
            {!readOnly && (
              <>
                <button
                  type="button"
                  className={`btn btn--primary${stepLevel.length > 0 ? " step-process__nudge" : ""}`}
                  onClick={() => setAddAt(nodes.length)}
                  title="Thêm khối mới vào quy trình bước"
                >
                  <span aria-hidden="true">+</span> Thêm
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={!activeNode}
                  onClick={() => {
                    if (!activeNode) return;
                    setSelectedNodeId(activeNode.id);
                    focusConfigPanel();
                  }}
                  title="Đi tới giao diện cấu hình khối đang chọn"
                >
                  <EditIcon /> Cấu hình
                </button>
                <button
                  type="button"
                  className="btn btn--danger"
                  onClick={() => {
                    if (activeNode) setDeletingNode(activeNode);
                    else onDeleteStep?.();
                  }}
                  disabled={!activeNode && !onDeleteStep}
                  title={activeNode ? "Xóa khối đang chọn" : "Xóa bước khỏi kịch bản"}
                >
                  <TrashIcon /> {activeNode ? "Xóa" : "Xóa bước"}
                </button>
              </>
            )}
            <button
              type="button"
              className="step-process__toggle-btn"
              data-collapsed={isCollapsed ? "true" : "false"}
              aria-expanded={!isCollapsed}
              aria-label={isCollapsed ? "Mở rộng sơ đồ nội dung" : "Thu gọn sơ đồ nội dung"}
              title={isCollapsed ? "Mở rộng sơ đồ" : "Thu gọn sơ đồ"}
              onClick={() => setCollapsedStepId((prev) => (prev === step.id ? null : step.id))}
            >
              <CollapseIcon />
            </button>
          </div>
        </header>

        <div className="step-process-body" data-collapsed={isCollapsed ? "true" : "false"}>
          <div className="step-process-body__inner">
            <div className="block-canvas__board">
              <section className="block-canvas__lane" aria-label="Quy trình nội dung bước">
                <h3>
                  Trang tính: {currentSheet} <span>{nodes.length} khối quy trình</span>
                </h3>
                {stepLevel.map((problem) => (
                  <p
                    key={`${problem.path ?? ""}:${problem.message}`}
                    className="step-process__missing"
                    role="alert"
                  >
                    ⚠ {problem.where}: {problem.message} {problem.fix}
                  </p>
                ))}
                {nodes.length === 0 ? (
                  <div className="block-canvas__empty">
                    Chưa có khối nội dung nào. Bấm nút <strong>+ Thêm</strong> để tạo khối cho bước này.
                  </div>
                ) : (
                  <ol className="block-canvas__nodes">
                    {nodes.map((node, order) => {
                      const summary = summarizeNode(node);
                      return (
                        <li
                          key={node.id}
                          className="block-canvas__node"
                          data-kind={node.kind}
                          data-invalid={problemNodes.has(node.id) || undefined}
                          data-dragging={dragIndex === order}
                          data-drop-before={dragIndex !== null && dropBefore === order}
                          data-drop-after={dragIndex !== null && dropBefore === order + 1}
                          onDragOver={(event) => dragOver(event, order)}
                          onDrop={(event) => dropOn(event, order + Number(isAfterCard(event)))}
                        >
                          {order > 0 && !readOnly && (
                            <button
                              type="button"
                              className="step-process__insert"
                              title="Chèn khối mới vào đây"
                              aria-label={`Chèn khối giữa khối ${String(order)} và ${String(order + 1)}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setAddAt(order);
                              }}
                            >
                              +
                            </button>
                          )}
                          <DiagramCard
                            order={order + 1}
                            label={summary.tag}
                            title={summary.title}
                            metadata={
                              <>
                                <code>{summary.meta}</code>
                                {problemNodes.has(node.id) && (
                                  <span className="step-process__problem">⚠ Cần sửa</span>
                                )}
                                <BlockCheckBadge results={checkResults?.get(node.id)} label={checkLabel} />
                              </>
                            }
                            selected={activeNode?.id === node.id}
                            draggable={!readOnly && nodes.length > 1}
                            onDragStart={(event) => {
                              event.dataTransfer.effectAllowed = "move";
                              event.dataTransfer.setData("text/plain", node.id);
                              setDragIndex(order);
                            }}
                            onDragEnd={endDrag}
                            onClick={() => setSelectedNodeId(node.id)}
                            onDoubleClick={focusConfigPanel}
                          />
                          {!readOnly && (
                            <div className="step-process__card-actions">
                              {nodes.length > 1 && (
                                <>
                                  <button
                                    type="button"
                                    className="step-process__action-btn"
                                    title="Đưa khối lên trước"
                                    aria-label={`Đưa khối ${String(order + 1)} lên trước`}
                                    disabled={order === 0}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      moveNode(order, order - 1);
                                    }}
                                  >
                                    <ArrowIcon direction="left" />
                                  </button>
                                  <button
                                    type="button"
                                    className="step-process__action-btn"
                                    title="Đưa khối ra sau"
                                    aria-label={`Đưa khối ${String(order + 1)} ra sau`}
                                    disabled={order === nodes.length - 1}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      moveNode(order, order + 1);
                                    }}
                                  >
                                    <ArrowIcon direction="right" />
                                  </button>
                                </>
                              )}
                              {!(node.kind === "notice" && node.role === "task") && (
                                <button
                                  type="button"
                                  className="step-process__action-btn"
                                  title={`Nhân bản ${summary.tag}`}
                                  aria-label={`Nhân bản khối ${String(order + 1)}`}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    const copy = duplicateNode(node, nodes);
                                    commitNodes([
                                      ...nodes.slice(0, order + 1),
                                      copy,
                                      ...nodes.slice(order + 1),
                                    ]);
                                    setSelectedNodeId(copy.id);
                                  }}
                                >
                                  ⧉
                                </button>
                              )}
                              <button
                                type="button"
                                className="step-process__action-btn step-process__action-btn--delete"
                                title={`Xóa ${summary.tag}`}
                                aria-label={`Xóa ${summary.tag}`}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedNodeId(node.id);
                                  setDeletingNode(node);
                                }}
                              >
                                <TrashIcon size={12} />
                              </button>
                            </div>
                          )}
                        </li>
                      );
                    })}

                    {!readOnly && (
                      <li
                        className="block-canvas__node"
                        data-drop-before={dragIndex !== null && dropBefore === nodes.length}
                        onDragOver={(event) => {
                          if (dragIndex === null) return;
                          event.preventDefault();
                          setDropBefore(nodes.length);
                        }}
                        onDrop={(event) => dropOn(event, nodes.length)}
                      >
                        <button
                          type="button"
                          className="block-canvas__card step-process__add-card"
                          title="Thêm khối mới vào quy trình bước"
                          onClick={() => setAddAt(nodes.length)}
                        >
                          <span className="step-process__add-icon" aria-hidden="true">
                            +
                          </span>
                          <strong>Thêm khối</strong>
                          <span className="block-canvas__metadata">
                            <code>Thông báo / Chức năng / Vùng</code>
                          </span>
                        </button>
                      </li>
                    )}
                  </ol>
                )}
              </section>
            </div>

            <div className="block-canvas__status">
              <span className="small muted">
                Bấm vào một khối trên sơ đồ để mở và chỉnh sửa cấu hình riêng ở phần phía dưới trang.
              </span>
            </div>
          </div>
        </div>
      </div>
    </>
  );

  // Giao diện cấu hình riêng dưới trang cho từng loại node
  const config = (
    <div ref={configSectionRef} className="step-config-section">
      <NodeConfigPanel
        exerciseId={exerciseId}
        stepIndex={index}
        node={activeNode}
        fieldErrors={activeNode ? fieldErrors.get(activeNode.id) : undefined}
        step={step}
        nodes={nodes}
        sheets={sheets}
        readOnly={readOnly}
        onChange={handleUpdateNode}
        sequence={operationSequence ? (blockId) => operationSequence(nodes, blockId) : undefined}
        onInsertAfter={
          readOnly
            ? undefined
            : (inserted) => {
                const at = activeNode ? nodes.indexOf(activeNode) + 1 : nodes.length;
                commitNodes([...nodes.slice(0, at), inserted, ...nodes.slice(at)]);
                setSelectedNodeId(inserted.id);
              }
        }
      />
    </div>
  );

  return (
    <>
      {diagramHost ? createPortal(diagram, diagramHost) : diagram}
      {config}

      {addAt !== null && (
        <AddNodeKindDialog
          stepIndex={index}
          checkpointsFull={nodes.filter((n) => n.kind === "checkpoint").length >= MAX_CHECKPOINTS}
          operationTaken={nodes.some((n) => n.kind === "operation")}
          onClose={() => setAddAt(null)}
          onAdd={(kind) => {
            const newNode = createDefaultNode(kind, nodes, step, sheets);
            const at = Math.min(addAt, nodes.length);
            const nextNodes = [...nodes.slice(0, at), newNode, ...nodes.slice(at)];
            commitNodes(nextNodes);
            setSelectedNodeId(newNode.id);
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
    </>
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
  /** Bước đã có một thao tác cấu trúc (mỗi bước tối đa một). */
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
      <div className="grid gap-4">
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
                            : `Bước này đã đủ ${String(MAX_CHECKPOINTS)} cờ kiểm tra.`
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

/** Nhãn kết quả tự kiểm trên thẻ khối: trạng thái nặng nhất và số điều kiện theo trạng thái. */
function BlockCheckBadge({ results, label }: { results?: CheckResult[]; label: string }) {
  const state = results ? worstState(results) : undefined;
  if (!results || !state) return null;
  return (
    <span
      className="self-check__tag"
      data-state={state}
      title={results.map((result) => result.message).join(" · ")}
    >
      {label}: {describeCounts(results)}
    </span>
  );
}
