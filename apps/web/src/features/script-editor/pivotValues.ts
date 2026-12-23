/** Số liệu ở khu vực Values của PivotTable: kiểu dữ liệu, tên cách tính và lời tóm tắt. */
export interface PivotValueSpec {
  field: string;
  function?: string;
  label?: string;
}

/** Cách tính trong Value Field Settings: mã của lược đồ → tên trên Excel. */
export const PIVOT_FUNCTIONS: readonly (readonly [string, string])[] = [
  ["sum", "Tổng (Sum)"],
  ["count", "Đếm (Count)"],
  ["average", "Trung bình (Average)"],
  ["max", "Lớn nhất (Max)"],
  ["min", "Nhỏ nhất (Min)"],
  ["product", "Tích (Product)"],
  ["count_numbers", "Đếm số (Count Numbers)"],
  ["stdev", "Độ lệch chuẩn (StdDev)"],
  ["stdevp", "Độ lệch chuẩn tổng thể (StdDevp)"],
  ["var", "Phương sai (Var)"],
  ["varp", "Phương sai tổng thể (Varp)"],
  ["distinct_count", "Đếm không trùng (Distinct Count)"],
];

export function describePivotValues(value: unknown): string {
  if (!Array.isArray(value)) return "";
  return (value as PivotValueSpec[])
    .map((item) => {
      const name = PIVOT_FUNCTIONS.find(([id]) => id === item.function)?.[1].replace(/ \(.*/, "");
      const base = name ? `${name} ${item.field}` : item.field;
      return item.label ? `${base} ghi “${item.label}”` : base;
    })
    .join(", ");
}
