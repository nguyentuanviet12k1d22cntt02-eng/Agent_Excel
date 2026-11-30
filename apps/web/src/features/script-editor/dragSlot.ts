import type { DragEvent } from "react";

/** Con trỏ đang ở nửa sau của thẻ (thả vào sau thẻ thay vì trước). */
export function isAfterCard(event: DragEvent<HTMLElement>): boolean {
  const box = event.currentTarget.getBoundingClientRect();
  return event.clientX > box.left + box.width / 2;
}
