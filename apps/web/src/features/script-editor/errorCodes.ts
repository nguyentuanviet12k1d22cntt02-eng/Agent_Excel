/**
 * Danh mục mã lỗi của điều kiện kiểm chứng (GĐ3 bước 3.1), đọc thẳng từ dữ liệu dùng chung với excel_core
 * (data/error_codes.json). Loại điều kiện nào trả mã nào vẫn lấy từ lược đồ: `codesForCheckType`.
 */
import catalog from "@excel-data/error_codes.json";

const DESCRIPTIONS: Record<string, string | undefined> = catalog.codes;

/** Mô tả tiếng Việt của mã lỗi; mã lạ trả về chính mã đó. */
export function describeCode(code: string): string {
  return DESCRIPTIONS[code] ?? code;
}

export function hasCodeDescription(code: string): boolean {
  return DESCRIPTIONS[code] !== undefined;
}
