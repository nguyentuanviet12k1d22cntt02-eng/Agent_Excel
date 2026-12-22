import {
  useEffect,
  useId,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import "./ui.css";

export interface HelpTipProps {
  /** Nhãn trình đọc màn hình cho nút (?), ví dụ "Giải thích về điểm kiểm tra". */
  label: string;
  /** Nội dung hướng dẫn chi tiết. */
  children: ReactNode;
  align?: "left" | "right";
  className?: string;
}

function QuestionIcon() {
  return (
    <svg
      width="13"
      height="13"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </svg>
  );
}

/**
 * Biểu tượng (?) mở khung giải thích bằng chuột hoặc bàn phím (Enter / Space).
 * Đóng bằng Esc (giữ focus ở nút), bấm ra ngoài hoặc rời focus khỏi khung.
 */
export function HelpTip({ label, children, align = "left", className = "" }: HelpTipProps) {
  const contentId = useId();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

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

  function handleKeyDown(event: KeyboardEvent<HTMLSpanElement>) {
    if (event.key === "Escape" && open) {
      event.preventDefault();
      setOpen(false);
      buttonRef.current?.focus();
    }
  }

  function handleBlur(event: FocusEvent<HTMLSpanElement>) {
    if (!open) return;
    const next = event.relatedTarget;
    if (!(next instanceof Node) || !rootRef.current?.contains(next)) {
      setOpen(false);
    }
  }

  return (
    <span
      ref={rootRef}
      className={`ui-helptip${className ? ` ${className}` : ""}`}
      onKeyDown={handleKeyDown}
      onBlur={handleBlur}
    >
      <button
        ref={buttonRef}
        type="button"
        className="ui-helptip__btn"
        aria-label={label}
        aria-expanded={open}
        aria-controls={open ? contentId : undefined}
        aria-describedby={open ? contentId : undefined}
        onClick={() => setOpen((previous) => !previous)}
      >
        <QuestionIcon />
      </button>
      {open && (
        <div
          id={contentId}
          role="region"
          aria-label={label}
          className={`ui-helptip__popover ui-helptip__popover--${align}`}
        >
          {children}
        </div>
      )}
    </span>
  );
}
