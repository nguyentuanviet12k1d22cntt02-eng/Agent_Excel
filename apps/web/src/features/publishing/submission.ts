/**
 * Điều kiện gửi duyệt (GĐ8 bước 8.4): qua tầng 1–2; tầng 3 đạt hoặc có ghi chú miễn trừ; điều kiện chỉ chấm
 * được trên Desktop đã đạt khi chạy thử trên Excel ở đúng phiên bản. Backend kiểm, Web hiện và thu ghi chú.
 */
import type { components } from "@/api/schema";

import { criterionType } from "@/features/script-editor/criteriaCatalog";

export type SubmissionCheck = components["schemas"]["SubmissionCheck"];
export type SubmissionItem = SubmissionCheck["items"][number];

/** Mục cần ghi chú miễn trừ (đang thiếu hoặc đã có). */
export function waiverItems(check: SubmissionCheck): SubmissionItem[] {
  return check.items.filter((item) => item.requirement === "needs_waiver" || item.requirement === "waived");
}

/** Điều kiện chỉ chấm được trên Excel, chưa đạt ở lần chạy thử nào của phiên bản này. */
export function previewItems(check: SubmissionCheck): SubmissionItem[] {
  return check.items.filter((item) => item.requirement === "needs_preview");
}

/** Ghi chú ban đầu: ghi chú đã lưu ở lần gửi duyệt trước. */
export function initialNotes(check: SubmissionCheck): Record<string, string> {
  return Object.fromEntries(waiverItems(check).map((item) => [item.key, item.waiver ?? ""]));
}

/** Còn gì chặn gửi duyệt với các ghi chú đang nhập (khớp kiểm tra của Backend). */
export function missing(check: SubmissionCheck, notes: Record<string, string>) {
  return {
    blocking: check.blocking.length,
    previews: previewItems(check).length,
    waivers: waiverItems(check).filter((item) => !(notes[item.key] ?? "").trim()).length,
  };
}

export function canSubmit(check: SubmissionCheck, notes: Record<string, string>): boolean {
  const left = missing(check, notes);
  return left.blocking + left.previews + left.waivers === 0;
}

/** Ghi chú gửi lên Backend: chỉ những mục cần miễn trừ, bỏ ghi chú rỗng. */
export function waiversOf(check: SubmissionCheck, notes: Record<string, string>) {
  return waiverItems(check)
    .map((item) => ({ key: item.key, note: (notes[item.key] ?? "").trim() }))
    .filter((waiver) => waiver.note);
}

/** "Bước 2 “Sao chép công thức” · Giá trị đúng", "Điều kiện toàn bài · …", "Cả bài". */
export function describeItem(item: SubmissionItem, steps: readonly { id: string; title: string }[]): string {
  const index = steps.findIndex((step) => step.id === item.step_id);
  const where =
    index >= 0
      ? `Bước ${String(index + 1)} “${steps[index]?.title ?? ""}”`
      : item.kind === "check"
        ? "Điều kiện toàn bài"
        : "Cả bài";
  const label = item.type ? (criterionType(item.type)?.label ?? item.type) : null;
  return label ? `${where} · ${label}` : where;
}

/** Tóm tắt bằng chứng cho người duyệt. */
export function evidence(check: SubmissionCheck) {
  const checks = check.items.filter((item) => item.kind === "check");
  return {
    total: checks.length,
    passedOnFiles: checks.filter((item) => item.self_check === "passed").length,
    excelOnly: checks.filter((item) => item.self_check === "needs_excel"),
    passedOnExcel: checks.filter((item) => item.excel === "passed").length,
    waived: check.items.filter((item) => item.requirement === "waived"),
  };
}
