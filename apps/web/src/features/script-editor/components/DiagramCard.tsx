import type { DragEventHandler, ReactNode } from "react";

export function DiagramCard({
  order,
  label,
  title,
  metadata,
  selected,
  draggable = false,
  onClick,
  onDoubleClick,
  onDragStart,
  onDragEnd,
  actions,
}: {
  order: number;
  label?: string;
  title: string;
  metadata?: ReactNode;
  selected: boolean;
  draggable?: boolean;
  onClick: () => void;
  onDoubleClick?: () => void;
  onDragStart?: DragEventHandler<HTMLButtonElement>;
  onDragEnd?: DragEventHandler<HTMLButtonElement>;
  actions?: ReactNode;
}) {
  const ariaLabel = label ? `${String(order)}. ${label}: ${title}` : `${String(order)}. ${title}`;
  return (
    <>
      <button
        type="button"
        className="block-canvas__card"
        aria-label={ariaLabel}
        aria-current={selected ? "true" : undefined}
        draggable={draggable}
        onDragStart={onDragStart}
        onDragEnd={onDragEnd}
        onClick={onClick}
        onDoubleClick={onDoubleClick}
        title={label ? `Bấm để chọn khối: ${label}` : undefined}
      >
        <span className="block-canvas__card-top">
          <span className="block-canvas__number" aria-hidden="true">
            {order}
          </span>
          {label ? (
            <span className="block-canvas__card-tag">{label}</span>
          ) : (
            <span className="block-canvas__grip" aria-hidden="true" />
          )}
        </span>
        <strong>{title}</strong>
        {metadata && <span className="block-canvas__metadata">{metadata}</span>}
      </button>
      {actions}
    </>
  );
}
