import { type DragEvent, type KeyboardEvent, type ReactNode, useState } from "react";

import { isAfterCard } from "./dragSlot";

import type { Script, Step } from "@/api/types";

import { DiagramCard } from "./components/DiagramCard";
import { DiagramShell } from "./components/DiagramShell";
import type { SheetStepGroup } from "./sheetGroups";

import "./blockCanvas.css";

type BlockDrag = { kind: "new" } | { kind: "step"; index: number } | { kind: "group"; index: number };
type DropSlot = { groupIndex: number; beforeIndex: number };

export function BlockCanvas({
  script,
  errorCounts,
  currentIndex,
  groups,
  onSelect,
  onAdd,
  onMove,
  onMoveGroup,
  onMoveToGroup,
  onDuplicate,
  canAdd,
  readOnly,
  onDelete,
  onEdit,
  actions,
  expandSlot,
  children,
}: {
  script: Script;
  /** Số lỗi chặn lưu của từng bước (chỉ số bước → số lỗi): khối được khoanh đỏ. */
  errorCounts?: Map<number, number>;
  currentIndex: number;
  groups: SheetStepGroup[];
  onSelect: (index: number) => void;
  onAdd: (slot?: DropSlot) => void;
  onMove: (from: number, to: number) => void;
  /** Đổi thứ tự ưu tiên của cả nhóm trang tính (vị trí nhóm cũ → mới). */
  onMoveGroup?: (from: number, to: number) => void;
  /** Kéo bước sang nhóm trang tính khác (trước bước `beforeIndex`). Không có thì chỉ kéo trong nhóm. */
  onMoveToGroup?: (from: number, groupIndex: number, beforeIndex: number) => void;
  /** Nhân bản bước (nút trên khối bước). */
  onDuplicate?: (index: number) => void;
  onDelete?: (index: number) => void;
  /** Sửa thông tin của khối bước (tên bước): nút bút chì hoặc bấm đúp vào khối. */
  onEdit?: (index: number) => void;
  canAdd: boolean;
  readOnly: boolean;
  actions?: ReactNode;
  /** Có thì bước đang chọn mở thành khung và gọi hàm này với ô trống để vẽ sơ đồ nội dung của bước vào đó. */
  expandSlot?: (element: HTMLDivElement | null) => void;
  children?: ReactNode;
}) {
  const [drag, setDrag] = useState<BlockDrag | null>(null);
  const [slot, setSlot] = useState<DropSlot | null>(null);
  const [laneSlot, setLaneSlot] = useState<number | null>(null);
  const [notice, setNotice] = useState("");

  function start(event: DragEvent<HTMLElement>, block: BlockDrag) {
    event.dataTransfer.setData(
      "text/plain",
      block.kind === "new" ? "Khối bước mới" : block.kind === "group" ? "Nhóm trang tính" : "Khối kịch bản",
    );
    event.dataTransfer.effectAllowed = block.kind === "new" ? "copy" : "move";
    setNotice("");
    setDrag(block);
  }

  function end() {
    setDrag(null);
    setSlot(null);
    setLaneSlot(null);
  }

  const canMoveGroups = onMoveGroup !== undefined && !readOnly && groups.length > 1;

  function overLane(event: DragEvent<HTMLElement>, groupIndex: number) {
    if (!canMoveGroups || drag?.kind !== "group") return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setLaneSlot(groupIndex);
  }

  function dropLane(event: DragEvent<HTMLElement>, groupIndex: number) {
    if (!canMoveGroups || drag?.kind !== "group") return;
    event.preventDefault();
    end();
    moveGroup(drag.index, groupIndex);
  }

  function moveGroup(from: number, to: number) {
    if (!onMoveGroup || from === to || to < 0 || to >= groups.length) return;
    onMoveGroup(from, to);
    setNotice(`Đã chuyển nhóm ${groups[from]?.sheet ?? ""} tới vị trí ${String(to + 1)}.`);
  }

  function accepts(groupIndex: number) {
    if (readOnly || drag === null || drag.kind === "group") return false;
    if (drag.kind === "new") return canAdd;
    const group = groups[groupIndex];
    if (!group) return false;
    return (drag.index >= group.start && drag.index < group.end) || onMoveToGroup !== undefined;
  }

  const groupOf = (index: number) => groups.findIndex(({ start, end }) => index >= start && index < end);

  function over(event: DragEvent<HTMLElement>, groupIndex: number, beforeIndex: number) {
    if (!accepts(groupIndex) || drag === null) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = drag.kind === "new" ? "copy" : "move";
    setSlot((previous) =>
      previous?.groupIndex === groupIndex && previous.beforeIndex === beforeIndex
        ? previous
        : { groupIndex, beforeIndex },
    );
  }

  function drop(event: DragEvent<HTMLElement>, groupIndex: number, beforeIndex: number) {
    if (!accepts(groupIndex) || drag === null) return;
    event.preventDefault();
    end();
    if (drag.kind === "new") onAdd({ groupIndex, beforeIndex });
    else if (groupOf(drag.index) !== groupIndex) {
      onMoveToGroup?.(drag.index, groupIndex, beforeIndex);
      setNotice(`Đã chuyển bước sang nhóm ${groups[groupIndex]?.sheet ?? ""}.`);
    } else {
      const target = beforeIndex > drag.index ? beforeIndex - 1 : beforeIndex;
      if (target === drag.index) return;
      onMove(drag.index, target);
      const group = groups[groupIndex];
      if (group) setNotice(`Đã chuyển khối tới vị trí ${String(target - group.start + 1)}.`);
    }
  }

  /** Bàn phím trên khối bước: Alt+↑/↓ đổi thứ tự trong nhóm, Delete xóa (có hỏi lại). */
  function keyOnStep(event: KeyboardEvent<HTMLElement>, index: number, groupIndex: number) {
    // Chỉ khi đang đứng trên chính khối bước (không phải ô nhập trong sơ đồ nội dung lồng bên trong)
    const target = event.target as HTMLElement;
    if (readOnly || !target.classList.contains("block-canvas__card")) return;
    const group = groups[groupIndex];
    if (!group) return;
    if (event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      const to = index + (event.key === "ArrowUp" ? -1 : 1);
      if (to < group.start || to >= group.end) return;
      event.preventDefault();
      onMove(index, to);
      setNotice(`Đã chuyển khối tới vị trí ${String(to - group.start + 1)}.`);
    } else if (event.key === "Delete" && onDelete) {
      event.preventDefault();
      onDelete(index);
    }
  }

  function node(step: Step, index: number, order: number, groupIndex: number) {
    const selected = currentIndex === index;
    const title = step.title || "Bước chưa có tên";
    const target = step.targets.cells.find(({ role }) => role === "target");
    const before = slot?.groupIndex === groupIndex && slot.beforeIndex === index;
    const after = slot?.groupIndex === groupIndex && slot.beforeIndex === index + 1;
    const errors = errorCounts?.get(index) ?? 0;
    const expanded = selected && expandSlot !== undefined;
    return (
      <li
        key={step.id}
        className="block-canvas__node"
        data-expanded={expanded || undefined}
        data-invalid={errors > 0 || undefined}
        data-dragging={drag?.kind === "step" && drag.index === index}
        data-drop-before={before}
        data-drop-after={after}
        onDragOver={(event) => over(event, groupIndex, index + Number(isAfterCard(event)))}
        onDrop={(event) => drop(event, groupIndex, index + Number(isAfterCard(event)))}
        onKeyDown={(event) => keyOnStep(event, index, groupIndex)}
      >
        <DiagramCard
          order={order}
          title={title}
          metadata={
            <>
              {target?.range && <code>{target.range}</code>}
              {errors > 0 && <span className="step-process__problem">⚠ {errors} lỗi</span>}
            </>
          }
          selected={selected}
          draggable={!readOnly}
          onDragStart={(event) => start(event, { kind: "step", index })}
          onDragEnd={end}
          onClick={() => onSelect(index)}
          onDoubleClick={onEdit && !readOnly ? () => onEdit(index) : undefined}
        />
        {onEdit && !readOnly && (
          <button
            type="button"
            className="block-canvas__edit-btn"
            title="Sửa tên bước"
            aria-label={`Sửa bước ${String(order)}: ${title}`}
            onClick={(event) => {
              event.stopPropagation();
              onEdit(index);
            }}
          >
            <svg
              width="13"
              height="13"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M12 20h9" />
              <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
            </svg>
          </button>
        )}
        {onDuplicate && !readOnly && canAdd && (
          <button
            type="button"
            className="block-canvas__copy-btn"
            title="Nhân bản bước này"
            aria-label={`Nhân bản bước ${String(order)}: ${title}`}
            onClick={(event) => {
              event.stopPropagation();
              onDuplicate(index);
            }}
          >
            <svg
              width="13"
              height="13"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <rect x="9" y="9" width="13" height="13" rx="2" />
              <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
            </svg>
          </button>
        )}
        {onDelete && !readOnly && (
          <button
            type="button"
            className="block-canvas__delete-btn"
            title="Xóa bước này"
            aria-label={`Xóa bước ${String(order)}: ${title}`}
            onClick={(event) => {
              event.stopPropagation();
              onDelete(index);
            }}
          >
            <svg
              width="13"
              height="13"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <polyline points="3 6 5 6 21 6" />
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
            </svg>
          </button>
        )}
        {expanded && <div className="block-canvas__expanded" ref={expandSlot} />}
      </li>
    );
  }

  return (
    <DiagramShell
      label="Sơ đồ kịch bản"
      title="Sơ đồ kịch bản"
      description="Thêm bước và kéo khối để sắp xếp quy trình. Bước đang chọn mở ra sơ đồ nội dung ngay trong khung."
      actions={
        <>
          <button
            type="button"
            className="btn btn--primary block-canvas__add"
            draggable={canAdd}
            disabled={!canAdd}
            onDragStart={(event) => start(event, { kind: "new" })}
            onDragEnd={end}
            onClick={() => onAdd()}
          >
            <span aria-hidden="true">+</span> Thêm bước
          </button>
          {actions}
        </>
      }
      status={children}
    >
      <div className="block-canvas__board">
        {groups.length === 0 ? (
          <div
            className="block-canvas__empty"
            data-drop={slot?.groupIndex === -1}
            onDragOver={(event) => over(event, -1, 0)}
            onDrop={(event) => drop(event, -1, 0)}
          >
            Thả khối <strong>Thêm bước</strong> vào đây để bắt đầu.
          </div>
        ) : (
          groups.map(({ sheet, start: from, end: to }, groupIndex) => (
            <section
              key={`${sheet}-${String(groupIndex)}`}
              className="block-canvas__lane"
              aria-label={sheet}
              data-dragging={(drag?.kind === "group" && drag.index === groupIndex) || undefined}
              data-drop={
                (laneSlot === groupIndex && drag?.kind === "group" && drag.index !== groupIndex) || undefined
              }
              onDragOver={(event) => overLane(event, groupIndex)}
              onDrop={(event) => dropLane(event, groupIndex)}
            >
              <div className="block-canvas__lane-head">
                <h3
                  draggable={canMoveGroups}
                  title={canMoveGroups ? "Kéo tên nhóm để đổi thứ tự ưu tiên giữa các trang tính" : undefined}
                  onDragStart={(event) => start(event, { kind: "group", index: groupIndex })}
                  onDragEnd={end}
                >
                  {sheet} <span>{to - from} khối</span>
                </h3>
                {canMoveGroups && (
                  <span className="block-canvas__lane-actions">
                    <button
                      type="button"
                      className="btn btn--small"
                      disabled={groupIndex === 0}
                      aria-label={`Đưa nhóm ${sheet} lên trước`}
                      title="Đưa cả nhóm lên trước (ưu tiên làm trước)"
                      onClick={() => moveGroup(groupIndex, groupIndex - 1)}
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      className="btn btn--small"
                      disabled={groupIndex === groups.length - 1}
                      aria-label={`Đưa nhóm ${sheet} xuống sau`}
                      title="Đưa cả nhóm xuống sau"
                      onClick={() => moveGroup(groupIndex, groupIndex + 1)}
                    >
                      ↓
                    </button>
                  </span>
                )}
              </div>
              <ol
                className="block-canvas__nodes"
                data-has-expanded={
                  expandSlot !== undefined && currentIndex >= from && currentIndex < to ? true : undefined
                }
              >
                {script.steps
                  .slice(from, to)
                  .map((step, offset) => node(step, from + offset, offset + 1, groupIndex))}
                {(drag?.kind === "new" ||
                  (drag?.kind === "step" &&
                    onMoveToGroup !== undefined &&
                    groupOf(drag.index) !== groupIndex)) && (
                  <li
                    className="block-canvas__drop"
                    data-drop={slot?.groupIndex === groupIndex && slot.beforeIndex === to}
                    onDragOver={(event) => over(event, groupIndex, to)}
                    onDrop={(event) => drop(event, groupIndex, to)}
                  >
                    {drag.kind === "new" ? "Thêm ở cuối" : "Chuyển xuống cuối nhóm này"}
                  </li>
                )}
              </ol>
            </section>
          ))
        )}
      </div>
      <p className="sr-only" aria-live="polite">
        {notice}
      </p>
    </DiagramShell>
  );
}
