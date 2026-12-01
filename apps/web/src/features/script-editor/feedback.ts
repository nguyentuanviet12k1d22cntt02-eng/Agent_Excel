/**
 * Phản hồi theo mã lỗi của một bước (GĐ3 bước 3.3). Chỉ cho chọn mã mà điều kiện của bước (kể cả điều kiện
 * chung của bài) trả được, giống tầng 2 của excel_core (script/cross_reference.py `_code_issues`).
 */
import type { AuthoringDoc, AuthoringStep } from "./authoring";
import { describeCode } from "./errorCodes";
import { codesForCheckType } from "./scriptSchema";

export type Severity = "error" | "info";

export interface FeedbackItem {
  code: string;
  message: string;
  severity?: Severity;
}

function typesOf(list: unknown): string[] {
  if (!Array.isArray(list)) return [];
  return list.flatMap((item: unknown) => {
    const type = (item as { type?: unknown } | null)?.type;
    return typeof type === "string" ? [type] : [];
  });
}

/** Loại điều kiện của bước theo thứ tự khối; bước không có điều kiện nào thì là nút Đã xong. */
export function stepCheckTypes(step: AuthoringStep): string[] {
  const types = step.blocks.flatMap((block): string[] => {
    switch (block.kind) {
      case "checkpoint":
      case "verify":
        return typesOf(block.criteria);
      case "raw":
        return typesOf((block as { checks?: unknown }).checks);
      case "confirm":
        return ["observation_only"];
      case "question":
        return ["learner_answer"];
      default:
        return [];
    }
  });
  return types.length > 0 ? types : ["observation_only"];
}

export interface CodeOption {
  code: string;
  description: string;
  /** Chỉ có trong điều kiện chung của bài. */
  global: boolean;
}

/** Mã lỗi giảng viên được soạn phản hồi cho bước này: mã của điều kiện trong bước trước, rồi mã chung. */
export function feedbackCodes(doc: AuthoringDoc, step: AuthoringStep): CodeOption[] {
  const own = new Set(stepCheckTypes(step).flatMap(codesForCheckType));
  const global = new Set(typesOf(doc.global_checks).flatMap(codesForCheckType));
  return [
    ...[...own].map((code) => ({ code, description: describeCode(code), global: false })),
    ...[...global]
      .filter((code) => !own.has(code))
      .map((code) => ({ code, description: describeCode(code), global: true })),
  ];
}

export function stepFeedback(step: AuthoringStep): FeedbackItem[] {
  return (step.feedback ?? []) as unknown as FeedbackItem[];
}

/** Ghi danh sách phản hồi vào bước; danh sách rỗng thì bỏ khỏi tài liệu. */
export function withFeedback(step: AuthoringStep, items: FeedbackItem[]): AuthoringStep {
  const rest = Object.fromEntries(Object.entries(step).filter(([key]) => key !== "feedback")) as Omit<
    AuthoringStep,
    "feedback"
  > as AuthoringStep;
  if (items.length === 0) return rest;
  const feedback = items.map(({ code, message, severity }) => ({
    code,
    message,
    ...(severity === "info" ? { severity } : {}),
  }));
  return { ...rest, feedback };
}

// ---------------------------------------------------------------- tín hiệu (GĐ3 bước 3.4)

/** Mặc định và giới hạn theo luat-goi-y.md mục 3 và lược đồ v1 (`step_signals`). */
export const SIGNAL_DEFAULTS = { idle_seconds: 60, max_auto_level: 3 } as const;
export const IDLE_LIMITS = { min: 15, max: 600 } as const;

export interface StepSignals {
  idle_seconds?: number;
  max_auto_level?: number;
  immediate_codes?: string[];
}

export function stepSignals(step: AuthoringStep): StepSignals {
  return step.signals ?? {};
}

/** Ghi tín hiệu vào bước; trường bỏ trống dùng mặc định nên không ghi, hết trường thì bỏ khỏi bước. */
export function withSignals(step: AuthoringStep, signals: StepSignals): AuthoringStep {
  const rest = Object.fromEntries(Object.entries(step).filter(([key]) => key !== "signals")) as Omit<
    AuthoringStep,
    "signals"
  > as AuthoringStep;
  const kept = Object.fromEntries(
    Object.entries(signals).filter(
      ([, value]) => value !== undefined && !(Array.isArray(value) && value.length === 0),
    ),
  );
  return Object.keys(kept).length > 0 ? { ...rest, signals: kept } : rest;
}

// ---------------------------------------------------------------- bước không tự kiểm (GĐ3 bước 3.5)

/** Bước có ít nhất một điều kiện gia sư tự chấm được (không chỉ nút Đã xong). */
export function hasAutoCheck(step: AuthoringStep): boolean {
  return stepCheckTypes(step).some((type) => type !== "observation_only");
}

/** Các bước chỉ dựa vào nút Đã xong, theo thứ tự trên sơ đồ (giống cảnh báo `no_auto_check` khi biên dịch). */
export function stepsWithoutAutoCheck(doc: AuthoringDoc): { index: number; title: string }[] {
  return doc.groups
    .flatMap((group) => group.steps)
    .flatMap((step, index) =>
      hasAutoCheck(step) ? [] : [{ index, title: step.title?.trim() || "Bước chưa có tên" }],
    );
}
