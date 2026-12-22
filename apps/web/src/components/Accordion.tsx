import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import "./ui.css";

export interface AccordionItem {
  id: string;
  /** Tiêu đề chính của mục. */
  title: ReactNode;
  /** Dòng tóm tắt ngắn hiện dưới tiêu đề (thường ẩn hoặc giữ khi mở tùy ngữ cảnh). */
  summary?: ReactNode;
  /** Nhãn trạng thái bên phải (ví dụ "Lỗi", "Nhắc nhẹ", chấm đỏ). */
  badge?: ReactNode;
  /** Nút thao tác phụ (ví dụ Menu ⋯ hoặc Xóa), đặt cạnh nút tiêu đề để không lồng nút. */
  actions?: ReactNode;
  /** Đánh dấu mục có lỗi cần sửa. */
  hasError?: boolean;
  /** Nội dung chi tiết khi mục được mở. */
  content: ReactNode;
}

export interface AccordionProps {
  items: readonly AccordionItem[];
  /** Danh sách id đang mở khi cha kiểm soát trạng thái. */
  openIds?: readonly string[];
  /** Danh sách id mở mặc định khi thành phần tự giữ trạng thái. */
  defaultOpenIds?: readonly string[];
  /** Gọi khi người dùng bấm mở/đóng một mục. */
  onOpenChange?: (openIds: string[]) => void;
  /** Cho phép mở nhiều mục cùng lúc (mặc định false: mở từng mục một). */
  multiple?: boolean;
  /** Giữ nội dung mục đóng trong DOM bằng `hidden` để không mất state cục bộ. */
  keepMounted?: boolean;
  /** Cấp thẻ tiêu đề ngữ nghĩa (mặc định h3). */
  headingLevel?: 2 | 3 | 4;
  className?: string;
}

function ChevronDownIcon() {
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
      <polyline points="6 9 12 15 18 9" />
    </svg>
  );
}

/**
 * Danh sách thu gọn theo mẫu WAI-ARIA Accordion.
 * Mặc định mở một mục một lần; hỗ trợ di chuyển giữa các tiêu đề bằng ↑ / ↓ / Home / End.
 */
export function Accordion({
  items,
  openIds,
  defaultOpenIds = [],
  onOpenChange,
  multiple = false,
  keepMounted = false,
  headingLevel = 3,
  className = "",
}: AccordionProps) {
  const baseId = useId();
  const [internalOpen, setInternalOpen] = useState<readonly string[]>(defaultOpenIds);
  const triggerRefs = useRef<Map<string, HTMLButtonElement | null>>(new Map());
  const currentOpen = openIds ?? internalOpen;

  function toggle(id: string) {
    const isOpen = currentOpen.includes(id);
    const next = isOpen ? currentOpen.filter((item) => item !== id) : multiple ? [...currentOpen, id] : [id];
    if (openIds === undefined) setInternalOpen(next);
    onOpenChange?.(next);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (items.length === 0) return;
    let targetIndex: number | null = null;
    if (event.key === "ArrowDown") targetIndex = (index + 1) % items.length;
    else if (event.key === "ArrowUp") targetIndex = (index - 1 + items.length) % items.length;
    else if (event.key === "Home") targetIndex = 0;
    else if (event.key === "End") targetIndex = items.length - 1;

    if (targetIndex !== null) {
      event.preventDefault();
      const target = items[targetIndex];
      if (target) triggerRefs.current.get(target.id)?.focus();
    }
  }

  const HeadingTag = headingLevel === 2 ? "h2" : headingLevel === 4 ? "h4" : "h3";

  return (
    <div className={`ui-accordion${className ? ` ${className}` : ""}`}>
      {items.map((item, index) => {
        const isOpen = currentOpen.includes(item.id);
        const headId = `${baseId}-head-${item.id}`;
        const panelId = `${baseId}-panel-${item.id}`;
        return (
          <div
            key={item.id}
            className={`ui-accordion__item${item.hasError ? " ui-accordion__item--error" : ""}`}
            data-open={isOpen ? "true" : "false"}
          >
            <div className="ui-accordion__head">
              <HeadingTag className="ui-accordion__heading">
                <button
                  ref={(el) => {
                    triggerRefs.current.set(item.id, el);
                  }}
                  id={headId}
                  type="button"
                  className="ui-accordion__trigger"
                  aria-expanded={isOpen}
                  aria-controls={panelId}
                  onClick={() => toggle(item.id)}
                  onKeyDown={(event) => handleKeyDown(event, index)}
                >
                  <span className="ui-accordion__meta">
                    <span className="ui-accordion__title">{item.title}</span>
                    {!isOpen && item.summary && <span className="ui-accordion__summary">{item.summary}</span>}
                  </span>
                  <span className="ui-accordion__right">
                    {item.badge}
                    <span className="ui-accordion__chevron">
                      <ChevronDownIcon />
                    </span>
                  </span>
                </button>
              </HeadingTag>
              {item.actions && <div className="ui-accordion__actions">{item.actions}</div>}
            </div>
            {(isOpen || keepMounted) && (
              <div
                id={panelId}
                role="region"
                aria-labelledby={headId}
                hidden={!isOpen}
                className="ui-accordion__panel"
              >
                {item.content}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
