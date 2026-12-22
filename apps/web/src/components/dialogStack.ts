/**
 * Ngăn xếp các hộp thoại đang mở (Modal và Drawer): chỉ hộp thoại trên cùng xử lý phím Esc và giữ focus,
 * tránh đóng nhầm hộp thoại bên dưới khi mở chồng nhiều lớp.
 */
const openDialogs: string[] = [];

export function registerDialog(id: string): () => void {
  openDialogs.push(id);
  return () => {
    const index = openDialogs.lastIndexOf(id);
    if (index >= 0) openDialogs.splice(index, 1);
  };
}

export function isTopDialog(id: string): boolean {
  return openDialogs[openDialogs.length - 1] === id;
}
