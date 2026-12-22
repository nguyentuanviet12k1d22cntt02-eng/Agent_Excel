/**
 * Điều kiện toàn bài (GĐ7 bước 7.2): bảo vệ dữ liệu, kiểm ở mọi bước — giữ nguyên dữ liệu gốc
 * (`data_unchanged`), giữ công thức có sẵn (`is_formula`). Không đạt thì gia sư báo thay đổi phá dữ liệu.
 */
import { parseRange } from "@/lib/a1";

import type { AuthoringDoc, Block } from "./authoring";
import { flatSteps } from "./authoring";

export type GlobalCheckType = "data_unchanged" | "is_formula";

export interface GlobalCheck {
  /** Loại lạ (mở từ dữ liệu cũ) vẫn giữ để hiện và đổi. */
  type: string;
  id?: string;
  sheet?: string;
  range?: string;
  description?: string;
}

export const GLOBAL_CHECK_TYPES: Record<GlobalCheckType, { label: string; desc: string }> = {
  data_unchanged: {
    label: "Dữ liệu gốc không bị sửa",
    desc: "Giá trị và công thức của vùng giữ nguyên như file đề.",
  },
  is_formula: {
    label: "Giữ công thức có sẵn",
    desc: "Mọi ô trong vùng vẫn là công thức, học viên không gõ đè kết quả.",
  },
};

/** Giới hạn của lược đồ authoring/1 (`global_checks.maxItems`) và v1 (`description.maxLength`). */
export const MAX_GLOBAL_CHECKS = 20;
export const MAX_DESCRIPTION = 300;

export function docGlobalChecks(doc: AuthoringDoc): GlobalCheck[] {
  return (doc.global_checks ?? []) as unknown as GlobalCheck[];
}

function compact(check: GlobalCheck): GlobalCheck {
  return Object.fromEntries(
    Object.entries(check).filter(([, value]) => value !== undefined && value !== ""),
  ) as unknown as GlobalCheck;
}

export function withGlobalChecks(doc: AuthoringDoc, checks: GlobalCheck[]): AuthoringDoc {
  const rest = Object.fromEntries(Object.entries(doc).filter(([key]) => key !== "global_checks"));
  return (checks.length > 0
    ? { ...rest, global_checks: checks.map(compact) }
    : rest) as unknown as AuthoringDoc;
}

/** Thêm điều kiện toàn bài đề xuất; bỏ điều kiện trùng loại, trang tính, vùng và phần vượt giới hạn. */
export function addGlobalChecks(doc: AuthoringDoc, suggested: GlobalCheck[]): AuthoringDoc {
  const main = doc.exercise.sheet ?? "";
  const key = (check: GlobalCheck) => JSON.stringify([check.type, check.sheet || main, normal(check.range)]);
  const current = docGlobalChecks(doc);
  const seen = new Set(current.map(key));
  const added = suggested
    .filter((check) => !seen.has(key(check)))
    .slice(0, Math.max(0, MAX_GLOBAL_CHECKS - current.length));
  return added.length > 0 ? withGlobalChecks(doc, [...current, ...added]) : doc;
}

function normal(range: string | undefined): string {
  return (range ?? "").trim().toUpperCase();
}

type Box = NonNullable<ReturnType<typeof parseRange>>;

const inside = (a: Box, b: Box) => a.c1 >= b.c1 && a.c2 <= b.c2 && a.r1 >= b.r1 && a.r2 <= b.r2;
const overlaps = (a: Box, b: Box) => a.c1 <= b.c2 && b.c1 <= a.c2 && a.r1 <= b.r2 && b.r1 <= a.r2;

/**
 * Đề xuất điều kiện giữ dữ liệu từ vùng nguồn của các bước (khối Chọn vùng vai trò nguồn). Bỏ vùng đã nằm trong
 * một điều kiện giữ dữ liệu, và vùng chồng lên ô học viên phải làm (vùng mục tiêu, ô công thức, vùng sao chép):
 * giữ nguyên những ô đó thì điều kiện trượt trên đáp án.
 */
export function suggestedRanges(doc: AuthoringDoc): { sheet?: string; range: string; step: number }[] {
  const main = doc.exercise.sheet ?? "";
  const boxes = (items: { sheet: string; range: string }[]) =>
    items.flatMap(({ sheet, range }) => {
      const box = parseRange(normal(range));
      return box ? [{ sheet, box }] : [];
    });
  const guarded = boxes(
    docGlobalChecks(doc)
      .filter((check) => check.type === "data_unchanged")
      .map((check) => ({ sheet: check.sheet || main, range: check.range ?? "" })),
  );
  const steps = flatSteps(doc).map(({ step, group }, index) => ({
    step,
    index,
    groupSheet: doc.groups[group]?.sheet || main,
  }));
  const sheetOf = (block: Block, groupSheet: string) =>
    "sheet" in block && typeof block.sheet === "string" && block.sheet ? block.sheet : groupSheet;
  const worked = boxes(
    steps.flatMap(({ step, groupSheet }) =>
      step.blocks.flatMap((block) => {
        const learner =
          (block.kind === "range" && (block.role ?? "target") === "target") ||
          block.kind === "formula" ||
          block.kind === "fill";
        return learner && "range" in block && typeof block.range === "string"
          ? [{ sheet: sheetOf(block, groupSheet), range: block.range }]
          : [];
      }),
    ),
  );
  const out: { sheet?: string; range: string; step: number }[] = [];
  for (const { step, index, groupSheet } of steps) {
    for (const block of step.blocks) {
      if (block.kind !== "range" || block.role !== "source") continue;
      const range = normal(block.range);
      const box = parseRange(range);
      const sheet = sheetOf(block, groupSheet);
      if (!box) continue;
      const covered = [...guarded, ...boxes(out.map((s) => ({ sheet: s.sheet ?? main, range: s.range })))];
      if (covered.some((g) => g.sheet === sheet && inside(box, g.box))) continue;
      if (worked.some((w) => w.sheet === sheet && overlaps(box, w.box))) continue;
      out.push({ ...(sheet !== main ? { sheet } : {}), range, step: index });
    }
  }
  return out;
}
