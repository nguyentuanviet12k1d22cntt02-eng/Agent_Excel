/**
 * Kết quả "Kiểm trên đề và đáp án" của bản đang soạn (GĐ8 bước 8.1): mỗi điều kiện một trạng thái, gắn vào khối
 * (`block_id`) hoặc điều kiện toàn bài (`/global_checks/<i>`); nhận xét gắn vào bước hoặc cả bài.
 */
import type { components } from "@/api/schema";

export type DraftSelfCheck = components["schemas"]["DraftSelfCheck"];
export type CheckResult = DraftSelfCheck["results"][number];
export type CheckState = CheckResult["state"];

export const STATE_ORDER: CheckState[] = ["failed", "no_data", "needs_excel", "passed"];

export const STATE_META: Record<CheckState, { label: string; icon: string }> = {
  passed: { label: "Đạt", icon: "✓" },
  failed: { label: "Chưa đạt", icon: "✕" },
  needs_excel: { label: "Cần kiểm trên Excel", icon: "◎" },
  no_data: { label: "Không đủ dữ liệu", icon: "?" },
};

/** Kết quả theo khối (`block_id`). */
export function resultsByBlock(report: DraftSelfCheck | null): Map<string, CheckResult[]> {
  const out = new Map<string, CheckResult[]>();
  for (const result of report?.results ?? []) {
    if (!result.block_id) continue;
    out.set(result.block_id, [...(out.get(result.block_id) ?? []), result]);
  }
  return out;
}

/** Kết quả của điều kiện toàn bài thứ `index`. */
export function globalResult(report: DraftSelfCheck | null, index: number): CheckResult | undefined {
  return report?.results.find((result) => result.path === `/global_checks/${String(index)}`);
}

/** Trạng thái nặng nhất của một nhóm kết quả (Chưa đạt > Không đủ dữ liệu > Cần kiểm trên Excel > Đạt). */
export function worstState(results: CheckResult[]): CheckState | undefined {
  return STATE_ORDER.find((state) => results.some((result) => result.state === state));
}

/** "2 Đạt · 1 Chưa đạt" theo thứ tự nặng trước. */
export function describeCounts(results: CheckResult[]): string {
  return STATE_ORDER.flatMap((state) => {
    const n = results.filter((result) => result.state === state).length;
    return n > 0 ? [`${String(n)} ${STATE_META[state].label}`] : [];
  }).join(" · ");
}
