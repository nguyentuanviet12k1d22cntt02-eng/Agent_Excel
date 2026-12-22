import type { ReactNode } from "react";

import "./ui.css";

export interface EmptyStateProps {
  /** Câu ngắn mô tả trạng thái chưa có dữ liệu. */
  title: string;
  /** Hướng dẫn ngắn giảng viên cần làm gì tiếp theo. */
  description?: ReactNode;
  /** Biểu tượng SVG nét mảnh tùy chọn. */
  icon?: ReactNode;
  /** Nút hành động làm ngay (hoặc cụm nút). */
  action?: ReactNode;
  /** Phiên bản gọn cho cột hẹp hoặc bên trong thẻ. */
  compact?: boolean;
  className?: string;
}

/** Trạng thái trống: nói rõ đang trống gì, cần làm gì và có nút làm ngay. */
export function EmptyState({
  title,
  description,
  icon,
  action,
  compact = false,
  className = "",
}: EmptyStateProps) {
  return (
    <div className={`ui-empty${compact ? " ui-empty--compact" : ""}${className ? ` ${className}` : ""}`}>
      {icon && (
        <span className="ui-empty__icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <p className="ui-empty__title">{title}</p>
      {description && <p className="ui-empty__desc">{description}</p>}
      {action && <div className="ui-empty__action">{action}</div>}
    </div>
  );
}
