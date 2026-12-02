/**
 * Phần toàn bài của tài liệu soạn (GĐ7 bước 7.3): tổng quan (tên, tóm tắt, kỹ năng, ghi chú cho người duyệt),
 * kỹ năng của bước, màn hình hoàn thành. Danh sách kỹ năng theo ma trận T1.3 (`exercise.skills` của lược đồ v1).
 */
import type { AuthoringDoc, AuthoringStep } from "./authoring";

export type Skill =
  | "data_entry"
  | "cell_formatting"
  | "number_formatting"
  | "sheet_structure"
  | "page_setup"
  | "formula_basics"
  | "function_math_stat"
  | "function_logical"
  | "function_text"
  | "function_datetime"
  | "function_lookup"
  | "sort"
  | "filter"
  | "chart";

/** Nhãn tiếng Việt theo thứ tự của lược đồ, chia nhóm để hiện trên biểu mẫu. */
export const SKILL_GROUPS: readonly { label: string; skills: readonly (readonly [Skill, string])[] }[] = [
  {
    label: "Nhập liệu và định dạng",
    skills: [
      ["data_entry", "Nhập liệu"],
      ["cell_formatting", "Định dạng ô"],
      ["number_formatting", "Định dạng số"],
      ["sheet_structure", "Dòng, cột, trang tính"],
      ["page_setup", "Trang in"],
    ],
  },
  {
    label: "Công thức và hàm",
    skills: [
      ["formula_basics", "Công thức cơ bản"],
      ["function_math_stat", "Hàm toán học và thống kê"],
      ["function_logical", "Hàm logic"],
      ["function_text", "Hàm văn bản"],
      ["function_datetime", "Hàm ngày và giờ"],
      ["function_lookup", "Hàm tìm kiếm và tham chiếu"],
    ],
  },
  {
    label: "Dữ liệu và biểu đồ",
    skills: [
      ["sort", "Sắp xếp"],
      ["filter", "Lọc"],
      ["chart", "Biểu đồ"],
    ],
  },
];

export const SKILL_ORDER: Skill[] = SKILL_GROUPS.flatMap((group) => group.skills.map(([skill]) => skill));
const SKILL_LABEL = new Map<string, string>(SKILL_GROUPS.flatMap((group) => group.skills));

export function skillLabel(skill: string): string {
  return SKILL_LABEL.get(skill) ?? skill;
}

/** Sắp theo thứ tự danh sách, bỏ trùng (lược đồ đòi uniqueItems). */
export function sortSkills(skills: string[]): string[] {
  const rank = (skill: string) => {
    const i = SKILL_ORDER.indexOf(skill as Skill);
    return i < 0 ? SKILL_ORDER.length : i;
  };
  return [...new Set(skills)].sort((a, b) => rank(a) - rank(b));
}

/** Giới hạn của lược đồ: tóm tắt (authoring/1), ghi chú (meta.notes v1), câu chữ cho học viên (message v1). */
export const MAX_TITLE = 200;
export const MAX_SUMMARY = 1000;
export const MAX_NOTES = 2000;
export const MAX_MESSAGE = 600;

function without<T extends object>(value: T, key: string): T {
  return Object.fromEntries(Object.entries(value).filter(([k]) => k !== key)) as T;
}

type Exercise = AuthoringDoc["exercise"];

/** Sửa thông tin bài; tóm tắt rỗng, danh sách kỹ năng rỗng thì bỏ trường. */
export function withExercise(doc: AuthoringDoc, patch: Partial<Exercise>): AuthoringDoc {
  let exercise: Exercise = { ...doc.exercise, ...patch };
  if (!exercise.summary) exercise = without(exercise, "summary");
  if (!exercise.skills?.length) exercise = without(exercise, "skills");
  else exercise = { ...exercise, skills: sortSkills(exercise.skills) };
  return { ...doc, exercise };
}

export function metaNotes(doc: AuthoringDoc): string {
  const notes = doc.meta?.notes;
  return typeof notes === "string" ? notes : "";
}

/** Ghi chú cho người duyệt (`meta.notes`); các trường nguồn gốc khác của meta giữ nguyên. */
export function withMetaNotes(doc: AuthoringDoc, notes: string): AuthoringDoc {
  const meta = notes ? { ...doc.meta, notes } : without(doc.meta ?? {}, "notes");
  return Object.keys(meta).length > 0 ? { ...doc, meta } : without(doc, "meta");
}

export function withStepSkills(step: AuthoringStep, skills: string[]): AuthoringStep {
  return skills.length > 0 ? { ...step, skills: sortSkills(skills) } : without(step, "skills");
}

export interface CompletionCriterion {
  text: string;
  step_ids: string[];
}

export interface Completion {
  message?: string;
  criteria?: CompletionCriterion[];
}

export function docCompletion(doc: AuthoringDoc): Completion {
  return doc.completion ?? {};
}

/** Màn hình hoàn thành; lời chúc rỗng, không còn tiêu chí thì bỏ trường, không còn gì thì bỏ cả mục. */
export function withCompletion(doc: AuthoringDoc, completion: Completion): AuthoringDoc {
  let out: Completion = completion;
  if (!out.message) out = without(out, "message");
  if (!out.criteria?.length) out = without(out, "criteria");
  return Object.keys(out).length > 0
    ? { ...doc, completion: out as Record<string, unknown> }
    : without(doc, "completion");
}
