/**
 * Kết quả chạy thử trên Excel của một phiên bản (GĐ8 bước 8.3): Desktop ghi sau mỗi lần chạy thử, Backend gắn
 * mỗi điều kiện vào khối của tài liệu soạn. Một điều kiện tính **đã kiểm trên Excel** khi đạt ở ít nhất một lần
 * chạy thử.
 */
import type { components } from "@/api/schema";

import type { CheckResult, CheckState } from "./selfCheck";

export type PreviewRun = components["schemas"]["PreviewRun"];
type PreviewCheck = components["schemas"]["PreviewCheckResult"];

const STATE: Record<PreviewCheck["status"], CheckState | null> = {
  passed: "passed",
  failed: "failed",
  not_evaluable: "no_data",
  not_reached: null,
};

const MESSAGE: Record<CheckState, string> = {
  passed: "Đã đạt trên Excel khi chạy thử.",
  failed: "Chưa đạt trên Excel ở các lần chạy thử.",
  no_data: "Chưa chấm được trên Excel.",
  needs_excel: "",
};

/** Mọi điều kiện đã chấm tới qua các lần chạy thử: mỗi điều kiện một kết quả, đạt ở lần nào thì tính đạt. */
export function excelResults(runs: PreviewRun[]): CheckResult[] {
  const byPath = new Map<string, CheckResult>();
  const checks = runs.flatMap((run) => [
    ...(run.results.global_checks ?? []).map((check) => ({ check, stepId: null })),
    ...run.results.steps.flatMap((step) =>
      (step.checks ?? []).map((check) => ({ check, stepId: step.step_id })),
    ),
  ]);
  for (const { check, stepId } of checks) {
    const state = STATE[check.status];
    if (!state || !check.path) continue;
    const previous = byPath.get(check.path);
    if (previous?.state === "passed") continue;
    byPath.set(check.path, {
      path: check.path,
      block_id: check.block_id ?? null,
      step_id: stepId,
      type: check.type,
      state,
      message: MESSAGE[state],
    });
  }
  return [...byPath.values()];
}

/** Số bước đã qua trong một lần chạy thử. */
export function passedSteps(run: PreviewRun): number {
  return run.results.steps.filter((step) => step.status === "passed").length;
}

const LANGUAGE: Record<string, string> = { "en-US": "giao diện tiếng Anh", "vi-VN": "giao diện tiếng Việt" };

export function describeExcel(run: PreviewRun): string {
  const build = run.excel_build ? `Excel ${run.excel_build}` : "Excel";
  const language = run.ui_language ? (LANGUAGE[run.ui_language] ?? `giao diện ${run.ui_language}`) : "";
  return language ? `${build}, ${language}` : build;
}
