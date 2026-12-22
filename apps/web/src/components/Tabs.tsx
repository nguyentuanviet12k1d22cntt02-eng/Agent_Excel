import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";

import "./ui.css";

export interface TabItem<T extends string = string> {
  id: T;
  label: string;
  /** Số mục đã cấu hình hiển thị cạnh nhãn thẻ. */
  count?: number;
  /** Có lỗi cần sửa trong thẻ: hiện chấm đỏ kèm chữ cho trình đọc màn hình. */
  hasError?: boolean;
  /** Nội dung thẻ; bỏ trống khi cha tự vẽ vùng nội dung bên ngoài. */
  content?: ReactNode;
  disabled?: boolean;
}

export interface TabsProps<T extends string = string> {
  items: readonly TabItem<T>[];
  value: T;
  onChange: (value: T) => void;
  /** Nhãn trình đọc màn hình cho thanh thẻ. */
  label: string;
  /** Giữ thẻ không chọn trong DOM với thuộc tính `hidden` để không mất state cục bộ (mặc định true). */
  keepMounted?: boolean;
  /** Thanh thẻ gọn hơn cho thẻ phụ. */
  compact?: boolean;
  className?: string;
}

/**
 * Thanh thẻ chuẩn WAI-ARIA (`tablist` / `tab` / `tabpanel`).
 * Dùng được bằng phím ← / → / Home / End, có bộ đếm mục và chỉ báo lỗi kèm chữ cho trình đọc màn hình.
 */
export function Tabs<T extends string = string>({
  items,
  value,
  onChange,
  label,
  keepMounted = true,
  compact = false,
  className = "",
}: TabsProps<T>) {
  const baseId = useId();
  const tabRefs = useRef<Map<T, HTMLButtonElement | null>>(new Map());
  const hasPanels = items.some((item) => item.content !== undefined);
  const enabledItems = items.filter((item) => !item.disabled);
  const activeTabId = enabledItems.some((item) => item.id === value) ? value : enabledItems[0]?.id;

  function moveTo(target: TabItem<T> | undefined) {
    if (!target) return;
    tabRefs.current.get(target.id)?.focus();
    if (target.id !== value) onChange(target.id);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentId: T) {
    if (enabledItems.length === 0) return;
    const index = enabledItems.findIndex((item) => item.id === currentId);
    if (index < 0) return;

    if (event.key === "ArrowRight") {
      event.preventDefault();
      moveTo(enabledItems[(index + 1) % enabledItems.length]);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      moveTo(enabledItems[(index - 1 + enabledItems.length) % enabledItems.length]);
    } else if (event.key === "Home") {
      event.preventDefault();
      moveTo(enabledItems[0]);
    } else if (event.key === "End") {
      event.preventDefault();
      moveTo(enabledItems[enabledItems.length - 1]);
    }
  }

  return (
    <div className={`ui-tabs${compact ? " ui-tabs--compact" : ""}${className ? ` ${className}` : ""}`}>
      <div className="ui-tabs__list" role="tablist" aria-label={label}>
        {items.map((item) => {
          const selected = item.id === value;
          const tabId = `${baseId}-tab-${item.id}`;
          const panelId = `${baseId}-panel-${item.id}`;
          return (
            <button
              key={item.id}
              ref={(el) => {
                tabRefs.current.set(item.id, el);
              }}
              id={tabId}
              type="button"
              role="tab"
              className="ui-tabs__tab"
              aria-selected={selected}
              aria-controls={item.content !== undefined ? panelId : undefined}
              tabIndex={item.id === activeTabId ? 0 : -1}
              disabled={item.disabled}
              onClick={() => {
                if (!item.disabled && item.id !== value) onChange(item.id);
              }}
              onKeyDown={(event) => handleKeyDown(event, item.id)}
            >
              <span>{item.label}</span>
              {item.count !== undefined && (
                <>
                  {" "}
                  <span className="ui-tabs__count">{item.count}</span>
                </>
              )}
              {item.hasError && (
                <>
                  <span className="ui-tabs__dot" aria-hidden="true" />{" "}
                  <span className="sr-only">(có lỗi cần sửa)</span>
                </>
              )}
            </button>
          );
        })}
      </div>

      {hasPanels &&
        items.map((item) => {
          if (item.content === undefined) return null;
          const selected = item.id === value;
          if (!keepMounted && !selected) return null;
          return (
            <div
              key={item.id}
              id={`${baseId}-panel-${item.id}`}
              role="tabpanel"
              aria-labelledby={`${baseId}-tab-${item.id}`}
              hidden={!selected}
              className="ui-tabs__panel"
            >
              {item.content}
            </div>
          );
        })}
    </div>
  );
}
