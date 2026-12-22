import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import "./ui.css";

export interface MenuItem {
  id: string;
  label: string;
  icon?: ReactNode;
  /** Mô tả phụ ngắn dưới nhãn mục. */
  description?: string;
  /** Hành động nguy hiểm (xóa, bỏ bản nháp): tô màu đỏ. */
  danger?: boolean;
  disabled?: boolean;
  /** Vẽ đường kẻ ngăn cách phía trên mục này. */
  separatorBefore?: boolean;
  onSelect: () => void;
}

export interface MenuProps {
  /** Nội dung nút mở menu (chữ hoặc biểu tượng). */
  trigger: ReactNode;
  /** Nhãn cho trình đọc màn hình khi nút mở chỉ là biểu tượng (ví dụ "Thao tác khác"). */
  triggerLabel?: string;
  /** Nhãn cho danh sách menu. */
  menuLabel?: string;
  items: readonly MenuItem[];
  align?: "left" | "right";
  variant?: "default" | "primary" | "ghost";
  size?: "default" | "small";
  disabled?: boolean;
  className?: string;
}

/**
 * Menu thả xuống chuẩn WAI-ARIA (`menu` / `menuitem`).
 * Hỗ trợ phím ↑ / ↓ / Home / End / Esc, tự đóng khi bấm ra ngoài và trả con trỏ về nút mở khi đóng.
 */
export function Menu({
  trigger,
  triggerLabel,
  menuLabel,
  items,
  align = "right",
  variant = "default",
  size = "default",
  disabled = false,
  className = "",
}: MenuProps) {
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const [initialFocus, setInitialFocus] = useState<"first" | "last">("first");
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<Map<string, HTMLButtonElement | null>>(new Map());
  const itemsRef = useRef(items);
  const enabledItems = items.filter((item) => !item.disabled);

  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

  useEffect(() => {
    if (!open) return;
    const enabled = itemsRef.current.filter((item) => !item.disabled);
    const target = initialFocus === "last" ? enabled[enabled.length - 1] : enabled[0];
    if (target) itemRefs.current.get(target.id)?.focus();
  }, [open, initialFocus]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  function closeAndReturnFocus() {
    setOpen(false);
    triggerRef.current?.focus();
  }

  function handleTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (disabled) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setInitialFocus("first");
      setOpen(true);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setInitialFocus("last");
      setOpen(true);
    } else if (event.key === "Escape" && open) {
      event.preventDefault();
      closeAndReturnFocus();
    }
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      closeAndReturnFocus();
      return;
    }
    if (event.key === "Tab") {
      setOpen(false);
      return;
    }
    if (enabledItems.length === 0) return;

    const currentIndex = enabledItems.findIndex(
      (item) => itemRefs.current.get(item.id) === document.activeElement,
    );
    if (event.key === "ArrowDown") {
      event.preventDefault();
      const nextIndex = currentIndex < 0 ? 0 : (currentIndex + 1) % enabledItems.length;
      const next = enabledItems[nextIndex];
      if (next) itemRefs.current.get(next.id)?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      const prevIndex = currentIndex <= 0 ? enabledItems.length - 1 : currentIndex - 1;
      const prev = enabledItems[prevIndex];
      if (prev) itemRefs.current.get(prev.id)?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      const first = enabledItems[0];
      if (first) itemRefs.current.get(first.id)?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      const last = enabledItems[enabledItems.length - 1];
      if (last) itemRefs.current.get(last.id)?.focus();
    }
  }

  function selectItem(item: MenuItem) {
    if (item.disabled) return;
    // Trả focus về nút mở trước khi gọi onSelect: nếu onSelect mở Modal/Drawer thì hộp thoại sẽ nhận focus và ghi nhớ nút mở.
    closeAndReturnFocus();
    item.onSelect();
  }

  const triggerClass = [
    "btn",
    variant === "primary" ? "btn--primary" : variant === "ghost" ? "btn--ghost" : "",
    size === "small" ? "btn--small" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div ref={rootRef} className={`ui-menu${className ? ` ${className}` : ""}`}>
      <button
        ref={triggerRef}
        type="button"
        className={triggerClass}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={triggerLabel}
        disabled={disabled}
        onClick={() => {
          if (open) {
            closeAndReturnFocus();
          } else {
            setInitialFocus("first");
            setOpen(true);
          }
        }}
        onKeyDown={handleTriggerKeyDown}
      >
        {trigger}
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label={menuLabel ?? triggerLabel}
          className={`ui-menu__list ui-menu__list--${align}`}
          onKeyDown={handleMenuKeyDown}
        >
          {items.map((item) => (
            <div key={item.id} role="none">
              {item.separatorBefore && <div role="separator" className="ui-menu__sep" />}
              <button
                ref={(el) => {
                  itemRefs.current.set(item.id, el);
                }}
                type="button"
                role="menuitem"
                tabIndex={-1}
                disabled={item.disabled}
                className={`ui-menu__item${item.danger ? " ui-menu__item--danger" : ""}`}
                onClick={() => selectItem(item)}
              >
                {item.icon && (
                  <span className="ui-menu__icon" aria-hidden="true">
                    {item.icon}
                  </span>
                )}
                <span className="ui-menu__text">
                  <span>{item.label}</span>
                  {item.description && <span className="ui-menu__desc">{item.description}</span>}
                </span>
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
