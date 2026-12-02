/**
 * Nguồn trích dẫn của bài (GĐ7 bước 7.1): đoạn giáo trình tìm qua `/textbooks/search` hoặc nguồn nhập tay,
 * gắn vào bước (`step.reference_ids`) hoặc từng cấp gợi ý (`hints[cấp].reference_ids`). Nguồn dùng theo mã,
 * sửa tên hay đoạn trích thì mọi nơi dùng thấy ngay; xóa nguồn thì gỡ khỏi mọi nơi dùng.
 */
import type { Passage } from "@/api/types";

import type { AuthoringDoc, AuthoringStep } from "./authoring";
import { flatSteps } from "./authoring";
import { HINT_LEVELS, type HintLevel, stepHint, withHint } from "./hints";

export type ReferenceKind = "textbook" | "exercise_file" | "teacher_note";

export interface Reference {
  id: string;
  kind?: ReferenceKind;
  title?: string;
  location?: string;
  quote?: string;
  textbook_chunk_id?: string;
}

export const REFERENCE_KINDS: Record<ReferenceKind, string> = {
  textbook: "Giáo trình",
  exercise_file: "Hướng dẫn trong file bài tập",
  teacher_note: "Ghi chú của giảng viên",
};

/** Giới hạn của lược đồ authoring/1 (`$defs/reference`, `references.maxItems`). */
export const MAX_REFERENCES = 100;
export const MAX_TITLE = 200;
export const MAX_LOCATION = 200;
export const MAX_QUOTE = 1000;

export function docReferences(doc: AuthoringDoc): Reference[] {
  return (doc.references ?? []) as unknown as Reference[];
}

/** Tên ngắn để hiện trong danh sách chọn: tên nguồn, thêm vị trí nếu có. */
export function referenceLabel(ref: Reference): string {
  const title = ref.title?.trim() || "Nguồn chưa có tên";
  const location = ref.location?.trim();
  return location ? `${title} — ${location}` : title;
}

/** Mã nguồn mới theo mẫu id của lược đồ: "ref_" + số thứ tự chưa dùng. */
export function newReferenceId(doc: AuthoringDoc): string {
  const taken = new Set(docReferences(doc).map(({ id }) => id));
  for (let n = taken.size + 1; ; n++) {
    const id = `ref_${String(n)}`;
    if (!taken.has(id)) return id;
  }
}

function cut(text: string, max: number): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length <= max ? clean : `${clean.slice(0, max - 1).trimEnd()}…`;
}

/** Nguồn từ một đoạn giáo trình tìm được: tên giáo trình, đường dẫn tiêu đề + trang, đoạn trích (cắt gọn). */
export function referenceFromPassage(passage: Passage, id: string): Reference {
  const location = [passage.heading, passage.page ? `trang ${String(passage.page)}` : ""]
    .filter(Boolean)
    .join(", ");
  return {
    id,
    kind: "textbook",
    title: cut(passage.textbook_title, MAX_TITLE),
    ...(location ? { location: cut(location, MAX_LOCATION) } : {}),
    quote: cut(passage.content, MAX_QUOTE),
    textbook_chunk_id: passage.chunk_id,
  };
}

/** Bỏ trường rỗng để tài liệu soạn gọn (lược đồ không bắt buộc các trường này khi đang soạn). */
function compact(ref: Reference): Reference {
  return Object.fromEntries(
    Object.entries(ref).filter(([, value]) => value !== undefined && value !== ""),
  ) as unknown as Reference;
}

function withReferences(doc: AuthoringDoc, references: Reference[]): AuthoringDoc {
  const rest = Object.fromEntries(Object.entries(doc).filter(([key]) => key !== "references"));
  return (references.length > 0
    ? { ...rest, references: references.map(compact) }
    : rest) as unknown as AuthoringDoc;
}

export function addReference(doc: AuthoringDoc, ref: Reference): AuthoringDoc {
  return withReferences(doc, [...docReferences(doc), ref]);
}

export function updateReference(doc: AuthoringDoc, id: string, patch: Partial<Reference>): AuthoringDoc {
  return withReferences(
    doc,
    docReferences(doc).map((ref) => (ref.id === id ? { ...ref, ...patch, id } : ref)),
  );
}

/** Nơi dùng một nguồn: bước (`level` không có) hoặc cấp gợi ý của bước. */
export interface ReferenceUse {
  stepIndex: number;
  stepTitle: string;
  level?: HintLevel;
}

export function referenceUses(doc: AuthoringDoc, id: string): ReferenceUse[] {
  return flatSteps(doc).flatMap(({ step }, stepIndex) => {
    const stepTitle = step.title?.trim() || "Bước chưa có tên";
    const uses: ReferenceUse[] = step.reference_ids?.includes(id) ? [{ stepIndex, stepTitle }] : [];
    for (const level of HINT_LEVELS) {
      if (stepHint(step, level).reference_ids?.includes(id)) uses.push({ stepIndex, stepTitle, level });
    }
    return uses;
  });
}

export function describeUse(use: ReferenceUse): string {
  const step = `Bước ${String(use.stepIndex + 1)}`;
  return use.level ? `${step} (gợi ý cấp ${String(use.level)})` : step;
}

/** Thay danh sách nguồn của bước; rỗng thì bỏ trường. */
export function withStepReferences(step: AuthoringStep, ids: string[]): AuthoringStep {
  const rest = Object.fromEntries(
    Object.entries(step).filter(([key]) => key !== "reference_ids"),
  ) as unknown as AuthoringStep;
  return ids.length > 0 ? { ...rest, reference_ids: ids } : rest;
}

/** Thay danh sách nguồn của một cấp gợi ý; rỗng thì bỏ trường (gợi ý không còn gì thì về mặc định). */
export function withHintReferences(step: AuthoringStep, level: HintLevel, ids: string[]): AuthoringStep {
  const hint = stepHint(step, level);
  return withHint(step, level, { ...hint, reference_ids: ids.length > 0 ? ids : undefined });
}

function withoutId(ids: string[] | undefined, id: string): string[] {
  return (ids ?? []).filter((other) => other !== id);
}

/** Xóa nguồn khỏi bài và khỏi mọi bước, mọi cấp gợi ý đang dùng nó. */
export function removeReference(doc: AuthoringDoc, id: string): AuthoringDoc {
  const groups = doc.groups.map((group) => ({
    ...group,
    steps: group.steps.map((step) => {
      let next = step.reference_ids?.includes(id)
        ? withStepReferences(step, withoutId(step.reference_ids, id))
        : step;
      for (const level of HINT_LEVELS) {
        const ids = stepHint(next, level).reference_ids;
        if (ids?.includes(id)) next = withHintReferences(next, level, withoutId(ids, id));
      }
      return next;
    }),
  }));
  return withReferences(
    { ...doc, groups },
    docReferences(doc).filter((ref) => ref.id !== id),
  );
}

/** Đoạn giáo trình đã thêm thành nguồn chưa (theo mã đoạn). */
export function referenceOfPassage(doc: AuthoringDoc, chunkId: string): Reference | undefined {
  return docReferences(doc).find((ref) => ref.textbook_chunk_id === chunkId);
}
