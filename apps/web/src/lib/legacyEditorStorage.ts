/**
 * Dọn dữ liệu trình soạn cũ để trong localStorage (khóa "tutor-step-nodes-v2:*"). Từ bước 1.6 mọi thứ trên sơ
 * đồ được lưu trên máy chủ (docs/thiet-ke/soan-thu-cong.md mục 7); trình soạn không đọc hay ghi localStorage.
 */
const LEGACY_PREFIX = "tutor-step-nodes-v2:";

/** Xóa mọi khóa của trình soạn cũ, trả về số khóa đã xóa (0 nếu không có hoặc trình duyệt chặn). */
export function clearLegacyEditorStorage(): number {
  try {
    const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i)).filter(
      (key): key is string => key?.startsWith(LEGACY_PREFIX) ?? false,
    );
    for (const key of keys) localStorage.removeItem(key);
    return keys.length;
  } catch {
    return 0;
  }
}
