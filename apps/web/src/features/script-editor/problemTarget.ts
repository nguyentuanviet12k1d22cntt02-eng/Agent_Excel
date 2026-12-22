/**
 * Ánh xạ đường dẫn lỗi của Backend (`AuthoringIssue`) sang đúng khu vực, bước, thẻ và khối trong bố cục 3 cột
 * để nút "Đến chỗ sửa" mở chính xác vị trí và đặt con trỏ vào ô sai.
 */
import { type AuthoringDoc, type AuthoringIssue, issueStepIndex } from "./authoring";

export type StepTabId = "content" | "hints" | "feedback" | "other";
export type WholeTabId = "overview" | "global_checks" | "references" | "completion";

export type ProblemTarget =
  | { area: "step"; stepIndex: number; tab: StepTabId; blockId?: string }
  | { area: "whole"; wholeTab: WholeTabId };

export const WHOLE_TAB_LABELS: Record<WholeTabId, string> = {
  overview: "Tổng quan",
  global_checks: "Điều kiện toàn bài",
  references: "Nguồn trích dẫn",
  completion: "Màn hình hoàn thành",
};

export function stepTabOfPath(path: string): StepTabId {
  if (/\/(hints|reference_ids)(\/|$)/.test(path)) return "hints";
  if (/\/feedback(\/|$)/.test(path)) return "feedback";
  if (/\/(signals|skills)(\/|$)/.test(path)) return "other";
  return "content";
}

export function wholeTabOfPath(path: string): WholeTabId | undefined {
  if (/^\/(exercise|meta)(\/|$)/.test(path)) return "overview";
  if (/^\/global_checks(\/|$)/.test(path)) return "global_checks";
  if (/^\/references(\/|$)/.test(path)) return "references";
  if (/^\/completion(\/|$)/.test(path)) return "completion";
  return undefined;
}

export function resolveProblemTarget(doc: AuthoringDoc, issue: AuthoringIssue): ProblemTarget {
  const stepIndex = issueStepIndex(doc, issue.path);
  if (stepIndex !== undefined) {
    const tab = stepTabOfPath(issue.path);
    return {
      area: "step",
      stepIndex,
      tab,
      ...(tab === "content" && issue.block_id ? { blockId: issue.block_id } : {}),
    };
  }
  return { area: "whole", wholeTab: wholeTabOfPath(issue.path) ?? "overview" };
}

/** Đếm số lỗi chặn lưu theo từng thẻ của một bước (để chấm đỏ trên thanh thẻ). */
export function stepTabErrors(stepIssues: readonly AuthoringIssue[]): Record<StepTabId, number> {
  const counts: Record<StepTabId, number> = { content: 0, hints: 0, feedback: 0, other: 0 };
  for (const issue of stepIssues) {
    if (issue.level !== "error") continue;
    counts[stepTabOfPath(issue.path)] += 1;
  }
  return counts;
}

/** Đếm số lỗi chặn lưu theo từng thẻ của mục Cả bài. */
export function wholeTabErrors(issues: readonly AuthoringIssue[]): Record<WholeTabId, number> {
  const counts: Record<WholeTabId, number> = {
    overview: 0,
    global_checks: 0,
    references: 0,
    completion: 0,
  };
  for (const issue of issues) {
    if (issue.level !== "error") continue;
    const tab = wholeTabOfPath(issue.path);
    if (tab) counts[tab] += 1;
  }
  return counts;
}
