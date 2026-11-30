/** Thao tác thuần trên danh sách dùng chung trong trình soạn. */

export function move<T>(items: readonly T[], index: number, delta: number): T[] {
  const to = index + delta;
  if (delta === 0 || index < 0 || index >= items.length || to < 0 || to >= items.length) return [...items];
  const next = [...items];
  const [item] = next.splice(index, 1);
  if (item !== undefined) next.splice(to, 0, item);
  return next;
}
