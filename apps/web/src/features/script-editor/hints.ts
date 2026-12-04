/**
 * Gợi ý 4 cấp của một bước trong tài liệu soạn (GĐ3 bước 3.2, luat-goi-y.md).
 *
 * Cấp 1–2 do giảng viên viết. Cấp 3 (khoanh vị trí) và cấp 4 (các thao tác) mặc định tự sinh từ khối của
 * bước (`auto`), giảng viên có thể tắt để tự soạn. `autoHighlight`/`autoActions` chỉ để XEM TRƯỚC: chúng bám
 * theo bộ biên dịch excel_core/authoring/compile.py (test so với ca conformance), kết quả thật do Backend dựng.
 */
import type { CellTarget, UiTarget } from "@/api/types";
import { parseRange } from "@/lib/a1";

import type { AuthoringDoc, AuthoringStep, Block } from "./authoring";
import { dialogInstruction } from "./dialogCatalog";
import { breakdown, formulaText } from "./formulaText";

export type HintLevel = 1 | 2 | 3 | 4;
export const HINT_LEVELS: HintLevel[] = [1, 2, 3, 4];
export const MAX_ACTIONS = 10;

export interface HintMark {
  cells?: CellTarget;
  ui?: UiTarget;
}

/** Gợi ý một cấp như trong tài liệu soạn (`step.hints["1"]`…). */
export interface AuthoringHint {
  text?: string;
  reference_ids?: string[];
  auto?: boolean;
  highlight?: HintMark[];
  actions?: string[];
  guide?: unknown[];
  alternative?: string;
}

export const HINT_META: Record<HintLevel, { title: string; purpose: string; fallback: string }> = {
  1: {
    title: "Cấp 1 · Định hướng",
    purpose: "Nhắc mục tiêu, kiến thức liên quan. Không nêu tên công cụ.",
    fallback: "Đọc kỹ yêu cầu của bước trước khi làm.",
  },
  2: {
    title: "Cấp 2 · Công cụ",
    purpose: "Nêu lệnh, hàm hoặc nút cần dùng.",
    fallback: "Xem lại công cụ cần dùng cho bước này.",
  },
  3: {
    title: "Cấp 3 · Chỉ vị trí",
    purpose: "Gia sư khoanh các ô và nút cần dùng trên Excel.",
    fallback: "Làm tại các vị trí được khoanh.",
  },
  4: {
    title: "Cấp 4 · Hướng dẫn chi tiết",
    purpose: "Liệt kê từng thao tác theo thứ tự. Chỉ hiện khi học viên xin hoặc bế tắc lâu.",
    fallback: "Làm lần lượt các thao tác sau.",
  },
};

const V1_RANGE = /^[A-Z]{1,3}[1-9][0-9]{0,6}(:[A-Z]{1,3}[1-9][0-9]{0,6})?$/;

function clean(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function address(value: unknown): string | null {
  const text = clean(value).toUpperCase();
  return text && parseRange(text) && V1_RANGE.test(text) ? text : null;
}

/** Lời dẫn mặc định của thao tác thêm trang tính (như bộ biên dịch excel_core khi ô Lời dẫn để trống). */
export function addSheetText(sheet: string): string {
  return `Bấm nút + cạnh các tab ở đáy cửa sổ Excel, nhấp đúp vào tab mới rồi gõ tên ${sheet}.`;
}

export function stepHint(step: AuthoringStep, level: HintLevel): AuthoringHint {
  const hint: AuthoringHint = step.hints?.[String(level)] ?? {};
  return hint;
}

export function isAuto(hint: AuthoringHint): boolean {
  return hint.auto !== false;
}

type RibbonBlock = Extract<Block, { kind: "ribbon" }>;

/** Vùng mục tiêu của bước theo thứ tự khối (như `targets.cells` khi biên dịch). */
function targetCells(step: AuthoringStep): (CellTarget & { label?: string })[] {
  return step.blocks.flatMap((block): CellTarget[] => {
    const sheet =
      "sheet" in block && typeof block.sheet === "string" && block.sheet ? { sheet: block.sheet } : {};
    if (block.kind === "range" && block.in_targets !== false) {
      const range = address(block.range);
      return range ? [{ ...sheet, range, role: block.role ?? "target" }] : [];
    }
    // Nhập/Sao chép công thức: ô (vùng đích) vào vùng mục tiêu khi khối biên dịch được
    if (block.kind === "formula" && block.in_targets !== false) {
      const range = address(block.range);
      const ok = formulaText(block.function, block.arguments ?? [], block.formula) !== null;
      return range && ok ? [{ ...sheet, range, role: "target" }] : [];
    }
    if (block.kind === "fill" && block.in_targets !== false) {
      const range = address(block.range);
      return range && address(block.from) ? [{ ...sheet, range, role: "target" }] : [];
    }
    return [];
  });
}

function targetUi(step: AuthoringStep): UiTarget[] {
  return step.blocks
    .filter((block): block is RibbonBlock => block.kind === "ribbon" && block.in_targets !== false)
    .flatMap((block) => {
      const control = clean(block.control);
      const tab = clean(block.tab);
      return control ? [{ ...(tab ? { tab } : {}), control }] : [];
    });
}

/** Cấp 3 tự sinh: các vùng làm bài (không có thì vùng đầu tiên) rồi các nút trên Ribbon. */
export function autoHighlight(step: AuthoringStep): HintMark[] {
  const cells = targetCells(step);
  const targets = cells.filter((cell) => cell.role === "target");
  return uniqueMarks([
    ...(targets.length > 0 ? targets : cells.slice(0, 1)).map((cells) => ({ cells })),
    ...targetUi(step).map((ui) => ({ ui })),
  ]);
}

/** Bỏ vị trí trùng (cùng nút bấm hai lần trong luồng, ví dụ mở Format Cells cho hai vùng): khoanh một lần. */
function uniqueMarks(marks: HintMark[]): HintMark[] {
  return marks.filter((mark, index) => marks.findIndex((other) => sameMark(other, mark)) === index);
}

/** Mọi vị trí giảng viên có thể chọn để khoanh khi tự soạn cấp 3 (phải thuộc vùng mục tiêu của bước). */
export function highlightCandidates(step: AuthoringStep): HintMark[] {
  return uniqueMarks([
    ...targetCells(step).map((cells) => ({ cells })),
    ...targetUi(step).map((ui) => ({ ui })),
  ]);
}

/** Câu dẫn từng thao tác trong luồng của bước (như `guide[].text` khi biên dịch). */
export function guideTexts(step: AuthoringStep): string[] {
  return step.blocks.flatMap((block): string[] => {
    switch (block.kind) {
      case "sheet": {
        const sheet = clean(block.sheet);
        if (!sheet) return [];
        if (block.add) return [clean(block.instruction) || addSheetText(sheet)];
        return [clean(block.instruction) || `Bấm vào trang tính ${sheet} ở đáy cửa sổ Excel.`];
      }
      case "range": {
        const role = block.role ?? "target";
        if (!(block.in_guide ?? role === "target")) return [];
        const range = address(block.range);
        if (!range) return [];
        return [clean(block.instruction) || `Chọn vùng ${clean(block.label) || range}.`];
      }
      case "ribbon": {
        const control = clean(block.control);
        if (block.in_guide === false || !control) return [];
        const name = clean(block.label) || control;
        return [clean(block.instruction) || (block.observe ? `Quan sát nút ${name}.` : `Bấm ${name}.`)];
      }
      case "lines": {
        const lines = (block.lines ?? []).map((line) => clean(line).toUpperCase()).filter(Boolean);
        if (!block.axis || lines.length === 0) return [];
        const what = block.axis === "cols" ? "cột" : "dòng";
        return [clean(block.instruction) || `Chọn ${what} ${lines.join(", ")}.`];
      }
      case "formula": {
        const range = address(block.range);
        const formula = formulaText(block.function, block.arguments ?? [], block.formula);
        if (!range || formula === null) return [];
        const label = clean(block.label);
        return [clean(block.instruction) || `Chọn ${label || `ô ${range}`}, gõ ${formula} rồi Enter.`];
      }
      case "fill": {
        const source = address(block.from);
        const target = address(block.range);
        if (!source || !target) return [];
        const where = clean(block.label) || target;
        const fallback =
          block.method === "copy_paste"
            ? `Sao chép ô ${source} (Ctrl+C), chọn ${where} rồi dán (Ctrl+V).`
            : `Kéo nút điền ở góc dưới phải ô ${source} tới hết ${where}.`;
        return [clean(block.instruction) || fallback];
      }
      case "dialog": {
        const fallback = dialogInstruction(
          clean(block.dialog),
          clean(block.tab) || undefined,
          clean(block.control) || undefined,
        );
        if (fallback === null) return [];
        return [clean(block.instruction) || fallback];
      }
      case "raw": {
        const items = (block as { guide_items?: { text?: unknown }[] }).guide_items ?? [];
        return items.map((item) => clean(item.text));
      }
      default:
        return [];
    }
  });
}

/** Thao tác của gợi ý cấp 4: như câu dẫn, riêng công thức có hàm con thì tách nhỏ (GĐ5 bước 5.8). */
function actionTexts(step: AuthoringStep): string[] {
  return step.blocks.flatMap((block): string[] => {
    if (block.kind === "formula" && !clean(block.instruction) && clean(block.function)) {
      const range = address(block.range);
      if (range && formulaText(block.function, block.arguments ?? []) !== null) {
        const where = clean(block.label) || `ô ${range}`;
        const steps = breakdown(where, clean(block.function).toUpperCase(), block.arguments ?? []);
        if (steps.length > 0) return steps;
      }
    }
    return guideTexts({ ...step, blocks: [block] });
  });
}

/** Cấp 4 tự sinh: câu dẫn của luồng thao tác; luồng trống thì lấy yêu cầu bước. Tối đa 10 thao tác. */
export function autoActions(step: AuthoringStep): string[] {
  const guide = actionTexts(step);
  if (guide.length > 0) return guide.slice(0, MAX_ACTIONS);
  const task = step.blocks.find((block) => block.kind === "task");
  return [clean(task?.text) || HINT_META[4].fallback];
}

export function guideOverflow(step: AuthoringStep): number {
  return Math.max(0, actionTexts(step).length - MAX_ACTIONS);
}

/** Mô tả ngắn một vị trí khoanh: "Ô B2:F2 (Bai_1)" hoặc "Nút MergeCenter (TabHome)". */
export function describeMark(mark: HintMark): string {
  if (mark.cells) return `Vùng ${mark.cells.range}${mark.cells.sheet ? ` (${mark.cells.sheet})` : ""}`;
  if (mark.ui) return `Nút ${mark.ui.control}${mark.ui.tab ? ` (${mark.ui.tab})` : ""}`;
  return "?";
}

export function sameMark(a: HintMark, b: HintMark): boolean {
  if (a.cells && b.cells) {
    return a.cells.range === b.cells.range && (a.cells.sheet ?? "") === (b.cells.sheet ?? "");
  }
  if (a.ui && b.ui) return a.ui.control === b.ui.control && (a.ui.tab ?? "") === (b.ui.tab ?? "");
  return false;
}

/** Thay gợi ý một cấp của bước; gợi ý rỗng thì bỏ khỏi tài liệu (về mặc định). */
export function withHint(step: AuthoringStep, level: HintLevel, hint: AuthoringHint): AuthoringStep {
  const key = String(level);
  const entries = Object.entries(hint).filter(([, value]) => value !== undefined && value !== "");
  const hints = Object.fromEntries(Object.entries(step.hints ?? {}).filter(([k]) => k !== key));
  if (entries.length > 0) hints[key] = Object.fromEntries(entries);
  const rest = Object.fromEntries(Object.entries(step).filter(([k]) => k !== "hints")) as Omit<
    AuthoringStep,
    "hints"
  > as AuthoringStep;
  return Object.keys(hints).length > 0 ? { ...rest, hints } : rest;
}

/** Thay một bước (theo chỉ số trong `flatSteps`) bằng kết quả của `change`. */
export function changeStep(
  doc: AuthoringDoc,
  index: number,
  change: (step: AuthoringStep) => AuthoringStep,
): AuthoringDoc {
  let seen = 0;
  return {
    ...doc,
    groups: doc.groups.map((group) => ({
      ...group,
      steps: group.steps.map((step) => (seen++ === index ? change(step) : step)),
    })),
  };
}
