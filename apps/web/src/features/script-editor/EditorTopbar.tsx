import type { ReactNode } from "react";
import { Link } from "react-router";

import { Menu, type MenuItem } from "@/components/Menu";
import { ProgressSteps, type ProgressStepItem } from "@/components/ProgressSteps";

import { ArrowLeftIcon, MenuListIcon, MoreIcon, RedoIcon, UndoIcon } from "./components/EditorIcons";

export interface EditorTopbarProps {
  exerciseId: string;
  exerciseTitle: string;
  /** Hiển thị nút mở ngăn kéo danh sách bước khi màn hình < 900px. */
  showLeftToggle: boolean;
  onOpenLeft: () => void;
  /** Trạng thái lưu (trang soạn) hoặc nhãn bản chỉ xem (trang phiên bản). */
  statusSlot: ReactNode;
  /** Nút Hoàn tác / Làm lại (chỉ có ở trang soạn). */
  undoRedo?: {
    canUndo: boolean;
    canRedo: boolean;
    disabled: boolean;
    onUndo: () => void;
    onRedo: () => void;
  };
  /** Nút "N lỗi cần sửa" + popover (nếu có lỗi). */
  problemsSlot?: ReactNode;
  /** Các nút phụ đứng trước nút chính (ví dụ Kiểm tra, Sửa bản này, Từ chối). */
  secondaryActions?: ReactNode;
  /** Nút hành động chính duy nhất trên thanh trên. */
  primaryAction?: ReactNode;
  /** Danh sách mục trong menu ⋯. */
  moreItems: readonly MenuItem[];
  /** Dải tiến trình 5 chặng ở hàng thứ hai. */
  progressSteps: readonly ProgressStepItem[];
  progressNote?: ReactNode;
  progressTone?: "muted" | "success" | "warning";
}

/** Thanh trên 2 tầng của trình soạn và trang chỉ xem kịch bản. */
export function EditorTopbar({
  exerciseId,
  exerciseTitle,
  showLeftToggle,
  onOpenLeft,
  statusSlot,
  undoRedo,
  problemsSlot,
  secondaryActions,
  primaryAction,
  moreItems,
  progressSteps,
  progressNote,
  progressTone = "muted",
}: EditorTopbarProps) {
  return (
    <header className="studio-topbar">
      <div className="studio-topbar__main">
        <div className="studio-topbar__left">
          {showLeftToggle && (
            <button
              type="button"
              className="btn btn--ghost btn--small"
              aria-label="Mở danh sách bước"
              onClick={onOpenLeft}
            >
              <MenuListIcon />
            </button>
          )}
          <nav className="studio-topbar__crumb" aria-label="Đường dẫn">
            <Link to="/exercises" className="studio-topbar__back">
              <ArrowLeftIcon /> Bài tập
            </Link>
            <span className="studio-topbar__sep" aria-hidden="true">
              /
            </span>
            <Link to={`/exercises/${exerciseId}`} className="studio-topbar__title" title={exerciseTitle}>
              {exerciseTitle}
            </Link>
          </nav>
          <div className="studio-topbar__status">{statusSlot}</div>
          {undoRedo && (
            <div className="studio-topbar__history" role="group" aria-label="Hoàn tác và làm lại">
              <button
                type="button"
                className="btn btn--ghost btn--small"
                disabled={undoRedo.disabled || !undoRedo.canUndo}
                onClick={undoRedo.onUndo}
                aria-label="Hoàn tác"
                title="Hoàn tác lần sửa trước (Ctrl+Z)"
              >
                <UndoIcon />
              </button>
              <button
                type="button"
                className="btn btn--ghost btn--small"
                disabled={undoRedo.disabled || !undoRedo.canRedo}
                onClick={undoRedo.onRedo}
                aria-label="Làm lại"
                title="Làm lại lần sửa vừa hoàn tác (Ctrl+Y)"
              >
                <RedoIcon />
              </button>
            </div>
          )}
        </div>

        <div className="studio-topbar__right">
          {problemsSlot}
          {secondaryActions}
          {primaryAction}
          {moreItems.length > 0 && (
            <Menu
              trigger={<MoreIcon />}
              triggerLabel="Thao tác khác"
              menuLabel="Thao tác khác"
              items={moreItems}
              align="right"
            />
          )}
        </div>
      </div>

      <div className="studio-topbar__progress">
        <ProgressSteps steps={progressSteps} note={progressNote} noteTone={progressTone} />
      </div>
    </header>
  );
}
