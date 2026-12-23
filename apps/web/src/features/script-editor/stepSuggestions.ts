/**
 * Gợi ý bước từ chỗ khác nhau giữa file đề và file đáp án (GĐ9 bước 9.3), không cần LLM. Backend dựng sẵn từng
 * bước authoring/1 (`/step-suggestions`); Web chèn bản sao các bước được chọn vào nhóm trang tính của chúng.
 */
import type { components } from "@/api/schema";

import { copyStep, flatSteps, MAX_STEPS, takenIds, type AuthoringDoc, type AuthoringStep } from "./authoring";

export type StepSuggestions = components["schemas"]["StepSuggestions"];
export type StepSuggestion = Omit<StepSuggestions["steps"][number], "step"> & { step: AuthoringStep };
export type SuggestedChange = components["schemas"]["SuggestedChange"];
export type SuggestionTask = StepSuggestion["task"];

/** Tên loại thay đổi giữa đề và đáp án (diff của excel_core). */
export const CHANGE_LABELS: Record<string, string> = {
  value: "Giá trị",
  formula: "Công thức",
  number_format: "Định dạng số",
  font: "Phông chữ",
  fill: "Màu nền",
  border: "Viền",
  alignment: "Căn lề",
  merged: "Gộp ô",
  row_hidden: "Ẩn/hiện dòng",
  col_hidden: "Ẩn/hiện cột",
  row_height: "Chiều cao dòng",
  col_width: "Độ rộng cột",
  autofilter: "Bộ lọc",
  page_setup: "Trang in",
  chart: "Biểu đồ",
  freeze_panes: "Cố định khung",
  defined_name: "Tên vùng",
  excel_table: "Excel Table",
  pivot_table: "PivotTable",
  sheet_added: "Thêm trang tính",
  sheet_removed: "Xóa trang tính",
  col_inserted: "Chèn cột",
  col_deleted: "Xóa cột",
  row_inserted: "Chèn dòng",
  row_deleted: "Xóa dòng",
};

export const TASK_LABELS: Record<SuggestionTask, string> = {
  sheet: "Trang tính",
  structure: "Dòng, cột",
  type: "Kiểu dữ liệu",
  data: "Nhập dữ liệu",
  formula: "Công thức",
  sort: "Sắp xếp",
  format: "Định dạng",
  layout: "Dòng/cột",
  filter: "Lọc",
  chart: "Biểu đồ",
  page: "Trang in",
  freeze: "Cố định khung",
  table: "Excel Table",
  pivot: "PivotTable",
  name: "Tên vùng",
};

/** "Công thức E4:E9: trống → =SUM(…)" */
export function changeText(change: SuggestedChange): string {
  const where = change.range ? ` ${change.range}` : "";
  return `${CHANGE_LABELS[change.kind] ?? change.kind}${where}: ${change.before || "trống"} → ${change.after}`;
}

export type InsertResult = { doc: AuthoringDoc; stepIds: string[] } | { error: string };

/**
 * Chèn bản sao các bước gợi ý (mã bước, khối, điều kiện mới) vào cuối nhóm trang tính của từng bước; chưa có
 * nhóm của trang tính đó thì mở nhóm mới ở cuối. Bước không ghi trang tính vào nhóm của trang tính mặc định.
 */
export function insertSuggestedSteps(doc: AuthoringDoc, items: StepSuggestion[]): InsertResult {
  if (items.length === 0) return { error: "Chưa chọn bước nào." };
  const total = flatSteps(doc).length + items.length;
  if (total > MAX_STEPS)
    return {
      error: `Thêm ${String(items.length)} bước thì vượt quá ${String(MAX_STEPS)} bước của một bài. Bỏ chọn bớt bước.`,
    };
  const fallback = doc.exercise.sheet ?? "";
  const taken = takenIds(doc);
  const groups = doc.groups.map((group) => ({ ...group, steps: [...group.steps] }));
  const groupIds = new Set(groups.map((group) => group.id));
  const stepIds: string[] = [];
  for (const item of items) {
    const sheet = item.sheet ?? fallback;
    let target = groups.find((group) => (group.sheet ?? fallback) === sheet);
    if (!target) {
      let n = groups.length + 1;
      while (groupIds.has(`g${String(n)}`)) n++;
      target = { id: `g${String(n)}`, ...(sheet ? { sheet } : {}), steps: [] };
      groupIds.add(target.id);
      groups.push(target);
    }
    const step = copyStep(item.step, taken);
    target.steps.push(step);
    stepIds.push(step.id);
  }
  return { doc: { ...doc, groups }, stepIds };
}
