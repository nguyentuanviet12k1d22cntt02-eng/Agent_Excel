import { useEffect, useId, useRef, type ReactNode } from "react";

import { isTopDialog, registerDialog } from "./dialogStack";

import "./ui.css";

export interface DrawerProps {
  open: boolean;
  title: ReactNode;
  subtitle?: ReactNode;
  /** Cạnh màn hình mà ngăn kéo mở ra (mặc định "right"). */
  side?: "left" | "right";
  /** Độ rộng ngăn kéo: narrow (300px), default (400px), wide (720px). */
  size?: "narrow" | "default" | "wide";
  /** Nút phụ trên thanh tiêu đề (đặt cạnh nút Đóng). */
  headerActions?: ReactNode;
  /** Thanh nút ở chân ngăn kéo. */
  footer?: ReactNode;
  /** Tạm khóa đóng bằng Esc hoặc bấm nền khi đang xử lý. */
  busy?: boolean;
  onClose: () => void;
  children: ReactNode;
}

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  'input:not([disabled]):not([type="hidden"])',
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(", ");

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => element.closest("[hidden]") === null,
  );
}

function CloseIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  );
}

/**
 * Ngăn kéo trượt cạnh trái/phải chuẩn hộp thoại (`role="dialog"`, `aria-modal="true"`).
 * Giữ focus bên trong khi mở (Tab / Shift+Tab vòng lại), đóng bằng Esc hoặc bấm nền, trả focus về nút mở.
 */
export function Drawer({
  open,
  title,
  subtitle,
  side = "right",
  size = "default",
  headerActions,
  footer,
  busy = false,
  onClose,
  children,
}: DrawerProps) {
  const titleId = useId();
  const dialogId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  const busyRef = useRef(busy);

  useEffect(() => {
    onCloseRef.current = onClose;
    busyRef.current = busy;
  }, [onClose, busy]);

  useEffect(() => {
    if (!open) return;
    const unregister = registerDialog(dialogId);
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const panel = panelRef.current;
    if (panel) {
      const focusable = getFocusableElements(panel);
      const initial = focusable.find((el) => !el.classList.contains("ui-drawer__close")) ?? focusable[0];
      (initial ?? panel).focus();
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || !isTopDialog(dialogId)) return;
      if (event.key === "Escape") {
        if (!busyRef.current) {
          event.preventDefault();
          onCloseRef.current();
        }
        return;
      }
      if (event.key !== "Tab") return;
      const currentPanel = panelRef.current;
      if (!currentPanel) return;
      const focusable = getFocusableElements(currentPanel);
      if (focusable.length === 0) {
        event.preventDefault();
        currentPanel.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (!first || !last) return;
      const active = document.activeElement;
      if (event.shiftKey) {
        if (active === first || active === currentPanel || !currentPanel.contains(active)) {
          event.preventDefault();
          last.focus();
        }
      } else if (active === last || !currentPanel.contains(active)) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      unregister();
      previous?.focus();
    };
  }, [open, dialogId]);

  if (!open) return null;

  const sizeClass = size === "wide" ? " ui-drawer--wide" : size === "narrow" ? " ui-drawer--narrow" : "";

  return (
    <div
      className={`ui-drawer-backdrop ui-drawer-backdrop--${side}`}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div
        ref={panelRef}
        className={`ui-drawer${sizeClass}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <div className="ui-drawer__header">
          <div className="ui-drawer__title-group">
            <h2 id={titleId} className="ui-drawer__title">
              {title}
            </h2>
            {subtitle && <p className="ui-drawer__subtitle">{subtitle}</p>}
          </div>
          <div className="ui-drawer__header-actions">
            {headerActions}
            <button
              type="button"
              className="btn btn--ghost btn--small ui-drawer__close"
              aria-label="Đóng"
              disabled={busy}
              onClick={onClose}
            >
              <CloseIcon />
            </button>
          </div>
        </div>
        <div className="ui-drawer__body">{children}</div>
        {footer && <div className="ui-drawer__footer">{footer}</div>}
      </div>
    </div>
  );
}
