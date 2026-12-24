import { type DragEvent, type KeyboardEvent, useState } from "react";

import type { Script, Step } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { Menu, type MenuItem } from "@/components/Menu";

import type { StepReviewInfo } from "./aiReview";
import { groupLabel } from "./authoring";
import type { SheetStepGroup } from "./authoring";
import {
  AlertTriangleIcon,
  ArrowDownIcon,
  ArrowUpIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  MoreIcon,
  PlusIcon,
  SettingsIcon,
  ShieldCheckIcon,
} from "./components/EditorIcons";

type DragState = { kind: "step"; index: number } | { kind: "group"; index: number };
type DropSlot = { groupIndex: number; beforeIndex: number };

export type SidebarArea = "step" | "whole" | "tryout" | "evidence";

function isLowerHalf(event: DragEvent<HTMLElement>): boolean {
  const rect = event.currentTarget.getBoundingClientRect();
  return rect.height > 0 && event.clientY > rect.top + rect.height / 2;
}

export interface StepSidebarProps {
  script: Script;
  groups: readonly SheetStepGroup[];
  activeArea: SidebarArea;
  currentIndex: number;
  errorCounts?: ReadonlyMap<number, number>;
  aiReviews?: ReadonlyMap<string, StepReviewInfo>;
  wholeErrorCount?: number;
  readOnly: boolean;
  canAdd: boolean;
  /** Các mục cho menu "Thêm bước ▾" (trống khi ở chế độ chỉ xem). */
  addMenuItems?: readonly MenuItem[];
  /** Nhãn mục kiểm tra ở đáy cột trái ("Chấm thử" ở trang soạn, "Chạy thử" ở trang chỉ xem). */
  tryOutLabel: string;
  tryOutBadge?: string;
  /** Hiện mục "Bằng chứng duyệt" (trang chỉ xem khi bản không phải draft). */
  showEvidence?: boolean;
  onSelectStep: (index: number) => void;
  onNextReview?: () => void;
  onSelectArea: (area: Exclude<SidebarArea, "step">) => void;
  onMoveStep?: (from: number, to: number) => void;
  onMoveGroup?: (from: number, to: number) => void;
  onMoveStepToGroup?: (from: number, groupIndex: number, beforeIndex: number) => void;
  onEditStep?: (index: number) => void;
  onDuplicateStep?: (index: number) => void;
  onDeleteStep?: (index: number) => void;
  onAddEmptyStep?: () => void;
}

/**
 * Cột trái (260px): danh sách bước gom theo trang tính, kéo thả bước và nhóm trang tính, menu ⋯ của từng bước,
 * nút "Thêm bước ▾", cùng lối vào mục Cả bài, Chấm thử/Chạy thử và Bằng chứng duyệt.
 */
export function StepSidebar({
  script,
  groups,
  activeArea,
  currentIndex,
  errorCounts,
  aiReviews,
  wholeErrorCount = 0,
  readOnly,
  canAdd,
  addMenuItems = [],
  tryOutLabel,
  tryOutBadge,
  showEvidence = false,
  onSelectStep,
  onNextReview,
  onSelectArea,
  onMoveStep,
  onMoveGroup,
  onMoveStepToGroup,
  onEditStep,
  onDuplicateStep,
  onDeleteStep,
  onAddEmptyStep,
}: StepSidebarProps) {
  const [drag, setDrag] = useState<DragState | null>(null);
  const [slot, setSlot] = useState<DropSlot | null>(null);
  const [laneSlot, setLaneSlot] = useState<number | null>(null);
  const [notice, setNotice] = useState("");

  const canMoveGroups = onMoveGroup !== undefined && !readOnly && groups.length > 1;
  const groupOf = (index: number) => groups.findIndex(({ start, end }) => index >= start && index < end);
  const hasAiReviews = (aiReviews?.size ?? 0) > 0;
  const remainingReviews = hasAiReviews
    ? script.steps.filter((step) => aiReviews?.get(step.id)?.state === "review").length
    : 0;

  function endDrag() {
    setDrag(null);
    setSlot(null);
    setLaneSlot(null);
  }

  function startDrag(event: DragEvent<HTMLElement>, state: DragState) {
    event.dataTransfer.setData("text/plain", state.kind === "group" ? "Nhóm trang tính" : "Bước kịch bản");
    event.dataTransfer.effectAllowed = "move";
    setNotice("");
    setDrag(state);
  }

  function moveGroup(from: number, to: number) {
    if (!onMoveGroup || from === to || to < 0 || to >= groups.length) return;
    onMoveGroup(from, to);
    setNotice(`Đã chuyển nhóm ${groups[from]?.sheet ?? ""} tới vị trí ${String(to + 1)}.`);
  }

  function acceptsStep(groupIndex: number): boolean {
    if (readOnly || drag?.kind !== "step") return false;
    const group = groups[groupIndex];
    if (!group) return false;
    return (drag.index >= group.start && drag.index < group.end) || onMoveStepToGroup !== undefined;
  }

  function onOverStep(event: DragEvent<HTMLElement>, groupIndex: number, beforeIndex: number) {
    if (!acceptsStep(groupIndex)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setSlot((prev) =>
      prev?.groupIndex === groupIndex && prev.beforeIndex === beforeIndex
        ? prev
        : { groupIndex, beforeIndex },
    );
  }

  function onDropStep(event: DragEvent<HTMLElement>, groupIndex: number, beforeIndex: number) {
    if (!acceptsStep(groupIndex) || drag?.kind !== "step") return;
    event.preventDefault();
    const from = drag.index;
    endDrag();
    if (groupOf(from) !== groupIndex) {
      onMoveStepToGroup?.(from, groupIndex, beforeIndex);
      setNotice(`Đã chuyển bước sang nhóm ${groups[groupIndex]?.sheet ?? ""}.`);
    } else if (onMoveStep) {
      const target = beforeIndex > from ? beforeIndex - 1 : beforeIndex;
      if (target === from) return;
      onMoveStep(from, target);
      const group = groups[groupIndex];
      if (group) setNotice(`Đã chuyển bước tới vị trí ${String(target - group.start + 1)}.`);
    }
  }

  function onKeyDownStep(event: KeyboardEvent<HTMLElement>, index: number, groupIndex: number) {
    if (readOnly) return;
    const target = event.target as HTMLElement;
    if (!target.classList.contains("studio-step__btn")) return;
    const group = groups[groupIndex];
    if (!group) return;
    if (event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown") && onMoveStep) {
      const to = index + (event.key === "ArrowUp" ? -1 : 1);
      if (to < group.start || to >= group.end) return;
      event.preventDefault();
      onMoveStep(index, to);
      setNotice(`Đã chuyển bước tới vị trí ${String(to - group.start + 1)}.`);
    } else if (event.key === "Delete" && onDeleteStep) {
      event.preventDefault();
      onDeleteStep(index);
    }
  }

  function renderStepRow(step: Step, index: number, order: number, groupIndex: number) {
    const group = groups[groupIndex];
    const selected = activeArea === "step" && currentIndex === index;
    const title = step.title || "Bước chưa có tên";
    const errors = errorCounts?.get(index) ?? 0;
    const aiReview = aiReviews?.get(step.id);
    const before = slot?.groupIndex === groupIndex && slot.beforeIndex === index;
    const after = slot?.groupIndex === groupIndex && slot.beforeIndex === index + 1;

    const stepMenuItems: MenuItem[] = [];
    if (!readOnly) {
      if (onEditStep) {
        stepMenuItems.push({ id: "rename", label: "Sửa tên", onSelect: () => onEditStep(index) });
      }
      if (onDuplicateStep) {
        stepMenuItems.push({
          id: "duplicate",
          label: "Nhân bản",
          disabled: !canAdd,
          onSelect: () => onDuplicateStep(index),
        });
      }
      if (onMoveStep && group) {
        stepMenuItems.push({
          id: "up",
          label: "Chuyển lên",
          disabled: index === group.start,
          separatorBefore: true,
          onSelect: () => onMoveStep(index, index - 1),
        });
        stepMenuItems.push({
          id: "down",
          label: "Chuyển xuống",
          disabled: index === group.end - 1,
          onSelect: () => onMoveStep(index, index + 1),
        });
      }
      if (onDeleteStep) {
        stepMenuItems.push({
          id: "delete",
          label: "Xóa bước",
          danger: true,
          separatorBefore: true,
          onSelect: () => onDeleteStep(index),
        });
      }
    }

    return (
      <li
        key={step.id}
        className="studio-step"
        data-selected={selected ? "true" : undefined}
        data-invalid={errors > 0 ? "true" : undefined}
        data-dragging={drag?.kind === "step" && drag.index === index ? "true" : undefined}
        data-drop-before={before ? "true" : undefined}
        data-drop-after={after ? "true" : undefined}
        onDragOver={(event) => onOverStep(event, groupIndex, index + Number(isLowerHalf(event)))}
        onDrop={(event) => onDropStep(event, groupIndex, index + Number(isLowerHalf(event)))}
        onKeyDown={(event) => onKeyDownStep(event, index, groupIndex)}
      >
        <button
          type="button"
          className="studio-step__btn"
          aria-label={`${String(order)}. ${title}`}
          aria-current={selected ? "true" : undefined}
          draggable={!readOnly}
          onDragStart={(event) => startDrag(event, { kind: "step", index })}
          onDragEnd={endDrag}
          onClick={() => onSelectStep(index)}
          onDoubleClick={onEditStep && !readOnly ? () => onEditStep(index) : undefined}
        >
          <span className="studio-step__order" aria-hidden="true">
            {order}
          </span>
          <span className="studio-step__title">{title}</span>
          {errors > 0 ? (
            <span className="studio-step__err" title={`${String(errors)} lỗi cần sửa`}>
              <AlertTriangleIcon size={12} /> {errors}
            </span>
          ) : aiReview ? (
            aiReview.state === "review" ? (
              <span className="studio-step__ai-dot" title="Cần xem">
                <span className="sr-only">Cần xem</span>
              </span>
            ) : (
              <span
                className="studio-step__ai-ok"
                title={aiReview.state === "checked" ? "Đã kiểm" : "Đã xem"}
              >
                <svg
                  width="13"
                  height="13"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <polyline points="20 6 9 17 4 12" />
                </svg>
                <span className="sr-only">{aiReview.state === "checked" ? "Đã kiểm" : "Đã xem"}</span>
              </span>
            )
          ) : null}
        </button>

        {stepMenuItems.length > 0 && (
          <div className="studio-step__menu">
            <Menu
              trigger={<MoreIcon size={14} />}
              triggerLabel={`Thao tác bước ${String(order)}: ${title}`}
              menuLabel={`Thao tác bước ${String(order)}`}
              items={stepMenuItems}
              variant="ghost"
              size="small"
              align="right"
            />
          </div>
        )}
      </li>
    );
  }

  return (
    <section className="studio-sidebar" aria-label="Sơ đồ kịch bản">
      <div className="studio-sidebar__section-head">
        <span className="studio-sidebar__heading">CÁC BƯỚC</span>
        <span className="muted small">{script.steps.length}</span>
      </div>

      {hasAiReviews && (
        <div
          className={remainingReviews > 0 ? "studio-review-bar" : "studio-review-bar studio-review-bar--done"}
        >
          <span className="studio-review-bar__text">
            {remainingReviews > 0 ? `Còn ${String(remainingReviews)} bước cần xem` : "Đã xem hết"}
          </span>
          {remainingReviews > 0 && onNextReview && (
            <button
              type="button"
              className="btn btn--ghost btn--small studio-review-bar__next"
              onClick={onNextReview}
            >
              Bước tiếp theo
            </button>
          )}
        </div>
      )}

      <div className="studio-sidebar__steps">
        {groups.length === 0 ? (
          <EmptyState
            compact
            title="Chưa có bước nào"
            description={
              readOnly
                ? "Phiên bản này chưa có bước hướng dẫn."
                : "Thêm bước đầu tiên để bắt đầu soạn kịch bản."
            }
            action={
              !readOnly && onAddEmptyStep ? (
                <button type="button" className="btn btn--primary btn--small" onClick={onAddEmptyStep}>
                  <PlusIcon /> Tạo bước đầu tiên
                </button>
              ) : undefined
            }
          />
        ) : (
          groups.map(({ sheet, visit, start, end }, groupIndex) => (
            <section
              key={`${sheet}-${String(groupIndex)}`}
              className="studio-group"
              aria-label={groupLabel({ sheet, visit })}
              data-dragging={drag?.kind === "group" && drag.index === groupIndex ? "true" : undefined}
              data-drop={
                laneSlot === groupIndex && drag?.kind === "group" && drag.index !== groupIndex
                  ? "true"
                  : undefined
              }
              onDragOver={(event) => {
                if (!canMoveGroups || drag?.kind !== "group") return;
                event.preventDefault();
                event.dataTransfer.dropEffect = "move";
                setLaneSlot(groupIndex);
              }}
              onDrop={(event) => {
                if (!canMoveGroups || drag?.kind !== "group") return;
                event.preventDefault();
                const from = drag.index;
                endDrag();
                moveGroup(from, groupIndex);
              }}
            >
              <div className="studio-group__head">
                <h3
                  className="studio-group__title"
                  draggable={canMoveGroups}
                  title={
                    canMoveGroups ? "Kéo tên trang tính để đổi thứ tự nhóm" : groupLabel({ sheet, visit })
                  }
                  onDragStart={(event) => startDrag(event, { kind: "group", index: groupIndex })}
                  onDragEnd={endDrag}
                >
                  Trang {groupLabel({ sheet, visit })}
                </h3>
                {canMoveGroups && (
                  <span className="studio-group__actions">
                    <button
                      type="button"
                      className="btn btn--ghost btn--small studio-group__move"
                      disabled={groupIndex === 0}
                      aria-label={`Đưa nhóm ${groupLabel({ sheet, visit })} lên trước`}
                      title="Đưa nhóm lên trước"
                      onClick={() => moveGroup(groupIndex, groupIndex - 1)}
                    >
                      <ArrowUpIcon size={12} />
                    </button>
                    <button
                      type="button"
                      className="btn btn--ghost btn--small studio-group__move"
                      disabled={groupIndex === groups.length - 1}
                      aria-label={`Đưa nhóm ${groupLabel({ sheet, visit })} xuống sau`}
                      title="Đưa nhóm xuống sau"
                      onClick={() => moveGroup(groupIndex, groupIndex + 1)}
                    >
                      <ArrowDownIcon size={12} />
                    </button>
                  </span>
                )}
              </div>

              <ol className="studio-group__list">
                {script.steps
                  .slice(start, end)
                  .map((step, offset) => renderStepRow(step, start + offset, offset + 1, groupIndex))}

                {drag?.kind === "step" &&
                  onMoveStepToGroup !== undefined &&
                  groupOf(drag.index) !== groupIndex && (
                    <li
                      className="studio-step__drop"
                      data-drop={
                        slot?.groupIndex === groupIndex && slot.beforeIndex === end ? "true" : undefined
                      }
                      onDragOver={(event) => onOverStep(event, groupIndex, end)}
                      onDrop={(event) => onDropStep(event, groupIndex, end)}
                    >
                      Chuyển xuống cuối trang này
                    </li>
                  )}
              </ol>
            </section>
          ))
        )}

        {!readOnly && addMenuItems.length > 0 && (
          <div className="studio-sidebar__add">
            <Menu
              trigger={
                <>
                  <PlusIcon /> Thêm bước <ChevronDownIcon />
                </>
              }
              menuLabel="Thêm bước"
              items={addMenuItems}
              align="left"
              disabled={!canAdd}
            />
          </div>
        )}
      </div>

      <nav className="studio-sidebar__footer" aria-label="Cấu hình toàn bài và kiểm tra">
        <button
          type="button"
          className="studio-nav-item"
          aria-current={activeArea === "whole" ? "page" : undefined}
          onClick={() => onSelectArea("whole")}
        >
          <SettingsIcon />
          <span className="studio-nav-item__label">Cả bài</span>
          {wholeErrorCount > 0 && (
            <span className="studio-step__err" title={`${String(wholeErrorCount)} lỗi ở phần Cả bài`}>
              <AlertTriangleIcon size={12} /> {wholeErrorCount}
            </span>
          )}
        </button>

        <button
          type="button"
          className="studio-nav-item"
          aria-current={activeArea === "tryout" ? "page" : undefined}
          onClick={() => onSelectArea("tryout")}
        >
          <CheckCircleIcon />
          <span className="studio-nav-item__label">{tryOutLabel}</span>
          {tryOutBadge && <span className="studio-nav-item__badge">{tryOutBadge}</span>}
        </button>

        {showEvidence && (
          <button
            type="button"
            className="studio-nav-item"
            aria-current={activeArea === "evidence" ? "page" : undefined}
            onClick={() => onSelectArea("evidence")}
          >
            <ShieldCheckIcon />
            <span className="studio-nav-item__label">Bằng chứng duyệt</span>
          </button>
        )}
      </nav>

      <p className="sr-only" aria-live="polite">
        {notice}
      </p>
    </section>
  );
}
