/**
 * Mẫu kịch bản (GĐ9 bước 9.1): lưu bước hoặc cả bài thành mẫu, áp dụng mẫu vào bản đang soạn. Mẫu là tài liệu
 * soạn authoring/1; áp dụng luôn chép (mã bước, mã khối, mã điều kiện mới) nên mẫu gốc không đổi.
 */
import type { components } from "@/api/schema";

import {
  AUTHORING_FORMAT,
  copyStep,
  flatSteps,
  MAX_STEPS,
  takenIds,
  type AuthoringDoc,
  type AuthoringGroup,
  type AuthoringStep,
  type Block,
} from "./authoring";

export type TemplateSummary = components["schemas"]["ScriptTemplateSummary"];
export type Template = Omit<components["schemas"]["ScriptTemplate"], "authoring"> & {
  authoring: AuthoringDoc;
};
export type TemplateKind = TemplateSummary["kind"];

type Reference = Record<string, unknown> & { id: string };

/** Mã nguồn trích dẫn một bước dùng (ở bước và ở từng cấp gợi ý). */
function referenceIdsOf(step: AuthoringStep): string[] {
  const ids = [...(step.reference_ids ?? [])];
  for (const hint of Object.values(step.hints ?? {})) {
    const list = (hint as { reference_ids?: unknown }).reference_ids;
    if (Array.isArray(list)) ids.push(...(list as string[]));
  }
  return [...new Set(ids)];
}

/** Tài liệu mẫu của một bước: chỉ bước đó (trong nhóm trang tính của nó) và các nguồn bước dùng. */
export function stepTemplateDoc(doc: AuthoringDoc, index: number): AuthoringDoc | null {
  const at = flatSteps(doc)[index];
  if (!at) return null;
  const sheet = doc.groups[at.group]?.sheet ?? doc.exercise.sheet;
  const used = new Set(referenceIdsOf(at.step));
  const references = (doc.references ?? []).filter((ref) => used.has(String(ref.id)));
  return {
    format: AUTHORING_FORMAT,
    exercise: sheet ? { sheet } : {},
    ...(references.length > 0 ? { references: structuredClone(references) } : {}),
    groups: [{ id: "g1", ...(sheet ? { sheet } : {}), steps: [structuredClone(at.step)] }],
  };
}

/** Tài liệu mẫu cả bài: toàn bộ bản đang soạn trừ tên bài (tên lấy theo bài khi áp dụng). */
export function scriptTemplateDoc(doc: AuthoringDoc): AuthoringDoc {
  const exercise = structuredClone(doc.exercise);
  delete exercise.title;
  return { ...structuredClone(doc), exercise };
}

const sameJson = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/**
 * Gộp nguồn của mẫu vào tài liệu: nguồn trùng mã và trùng nội dung thì dùng chung; trùng mã khác nội dung thì
 * thêm với mã mới. Trả về tài liệu và bảng đổi mã nguồn của mẫu.
 */
function mergeReferences(doc: AuthoringDoc, incoming: Reference[]): [AuthoringDoc, Map<string, string>] {
  const references = [...((doc.references ?? []) as Reference[])];
  const taken = new Set(references.map((ref) => ref.id));
  const renamed = new Map<string, string>();
  for (const ref of incoming) {
    const existing = references.find((item) => item.id === ref.id);
    if (existing && sameJson(existing, ref)) continue;
    let id = ref.id;
    if (taken.has(id)) {
      let n = 2;
      while (taken.has(`${ref.id.slice(0, 36)}_${String(n)}`)) n++;
      id = `${ref.id.slice(0, 36)}_${String(n)}`;
      renamed.set(ref.id, id);
    }
    taken.add(id);
    references.push({ ...structuredClone(ref), id });
  }
  return [references.length > 0 ? { ...doc, references } : doc, renamed];
}

function renameReferences(step: AuthoringStep, renamed: Map<string, string>): AuthoringStep {
  if (renamed.size === 0) return step;
  const map = (ids: string[]) => ids.map((id) => renamed.get(id) ?? id);
  const hints = step.hints
    ? Object.fromEntries(
        Object.entries(step.hints).map(([level, hint]) => {
          const list = (hint as { reference_ids?: unknown }).reference_ids;
          return [level, Array.isArray(list) ? { ...hint, reference_ids: map(list as string[]) } : hint];
        }),
      )
    : undefined;
  return {
    ...step,
    ...(step.reference_ids ? { reference_ids: map(step.reference_ids) } : {}),
    ...(hints ? { hints } : {}),
  };
}

/** Đổi trang tính của các vùng mục tiêu từ `from` sang `to` (như khi chuyển bước sang nhóm khác). */
function retargetSheet(step: AuthoringStep, from: string, to: string): AuthoringStep {
  if (from === to) return step;
  return {
    ...step,
    blocks: step.blocks.map((block) => {
      const sheet = (block as { sheet?: string }).sheet;
      return sheet === from ? ({ ...block, sheet: to } as Block) : block;
    }),
  };
}

export type ApplyResult = { doc: AuthoringDoc; stepIds: string[] } | { error: string };

/**
 * Chèn bản sao các bước của mẫu vào cuối nhóm trang tính `groupIndex` (không có thì nhóm trang tính mặc định
 * của bài, chưa có thì mở nhóm mới). Ô ở trang tính của mẫu chuyển sang trang tính của nhóm nhận.
 */
export function insertTemplateSteps(
  doc: AuthoringDoc,
  template: AuthoringDoc,
  groupIndex?: number,
): ApplyResult {
  const incoming = flatSteps(template);
  const total = flatSteps(doc).length + incoming.length;
  if (incoming.length === 0) return { error: "Mẫu chưa có bước nào." };
  if (total > MAX_STEPS)
    return {
      error: `Thêm ${String(incoming.length)} bước thì vượt quá ${String(MAX_STEPS)} bước của một bài.`,
    };
  const fallback = doc.exercise.sheet ?? "";
  const target =
    (groupIndex !== undefined ? doc.groups[groupIndex] : undefined) ??
    doc.groups.find((group) => (group.sheet ?? fallback) === fallback);
  const sheet = target?.sheet ?? fallback;
  const [merged, renamed] = mergeReferences(doc, (template.references ?? []) as Reference[]);
  const taken = takenIds(merged);
  const templateSheet = template.exercise.sheet ?? "";
  const steps = incoming.map(({ group, step }) => {
    const from = template.groups[group]?.sheet ?? templateSheet;
    return copyStep(retargetSheet(renameReferences(step, renamed), from, sheet), taken);
  });
  let groups: AuthoringGroup[];
  if (target) {
    groups = merged.groups.map((group) =>
      group === target ? { ...group, steps: [...group.steps, ...steps] } : group,
    );
  } else {
    const ids = new Set(merged.groups.map((group) => group.id));
    let n = merged.groups.length + 1;
    while (ids.has(`g${String(n)}`)) n++;
    groups = [...merged.groups, { id: `g${String(n)}`, ...(sheet ? { sheet } : {}), steps }];
  }
  return { doc: { ...merged, groups }, stepIds: steps.map((step) => step.id) };
}

/**
 * Bản đang soạn mới từ mẫu cả bài: tên bài và trang tính mặc định theo bài đang soạn; các khối, điều kiện toàn
 * bài đang ở trang tính mặc định của mẫu chuyển sang trang tính mặc định của bài.
 */
export function docFromScriptTemplate(template: AuthoringDoc, exercise: { title: string; sheet: string }) {
  const doc = structuredClone(template);
  const from = doc.exercise.sheet;
  const to = exercise.sheet;
  const move = <T extends Record<string, unknown>>(item: T): T =>
    from !== undefined && item.sheet === from ? { ...item, sheet: to } : item;
  return {
    ...doc,
    exercise: { ...doc.exercise, title: exercise.title, sheet: to },
    ...(doc.global_checks ? { global_checks: doc.global_checks.map(move) } : {}),
    groups: doc.groups.map((group) => ({
      ...(from !== undefined && (group.sheet ?? from) === from ? { ...group, sheet: to } : group),
      steps: group.steps.map((step) => ({
        ...step,
        blocks: step.blocks.map((block) => move(block as Record<string, unknown>) as Block),
      })),
    })),
  } satisfies AuthoringDoc;
}
