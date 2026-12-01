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
