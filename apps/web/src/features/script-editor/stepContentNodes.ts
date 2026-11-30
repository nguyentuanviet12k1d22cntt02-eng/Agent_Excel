import type { CellTarget, Step, UiTarget } from "@/api/types";
import { parseRange } from "@/lib/a1";

import { type Criterion, newCriterion } from "./criteriaCatalog";

export type StepNodeKind =
  "notice" | "sheet" | "function" | "range" | "checkpoint" | "verify" | "confirm" | "question";

/** Khối của tài liệu soạn chưa có biểu mẫu trên Web (phần giữ nguyên từ kịch bản cũ): chỉ đọc. */
export type LockedBlockKind = "raw";

export interface NoticeNode {
  id: string;
  kind: "notice";
  title: string;
  message: string;
  role: "task" | "note";
  /** Trang tính chứa vị trí thông báo. */
  sheet?: string;
  /** Ô hoặc vùng (A1) mà thông báo hiện cạnh; để trống thì hiện cạnh nhân vật gia sư. */
  anchor?: string;
}

/** Mở trang tính: gia sư khoanh tab trang tính ở đáy cửa sổ Excel (lưu thành thao tác `select_sheet`). */
export interface SheetNode {
  id: string;
  kind: "sheet";
  sheet: string;
  instruction: string;
}

export interface FunctionNode {
  id: string;
  kind: "function";
  control: string;
  tab?: string;
  label: string;
  instruction: string;
  /** Ghi vào targets.ui (mặc định có). */
  inTargets?: boolean;
  /** Thêm thao tác bấm nút vào luồng (mặc định có). */
  inGuide?: boolean;
}

export interface RangeNode {
  id: string;
  kind: "range";
  sheet: string;
  range: string;
  role: "target" | "source";
  label: string;
  instruction: string;
  /** Ghi vào targets.cells (mặc định có). */
  inTargets?: boolean;
  /** Thêm thao tác chọn vùng vào luồng (mặc định: có với vùng mục tiêu, không với vùng nguồn). */
  inGuide?: boolean;
}

/** Red Flag: điểm kiểm tra kiểm soát luồng của bước (lưu thành `step.checkpoints` + điều kiện chấm). */
export interface CheckpointNode {
  id: string;
  kind: "checkpoint";
  /** Trang tính và vùng mặc định cho tiêu chí mới và cho "Lấy từ đáp án". */
  sheet: string;
  range: string;
  /** Tiêu chí riêng của cờ: mỗi tiêu chí là một điều kiện chấm của lược đồ (id sinh khi lưu). */
  criteria: Criterion[];
  /** id các điều kiện sẵn có của bước dùng thêm làm bằng chứng. */
  existing: string[];
  passMessage: string;
  failMessage: string;
}

/** Khối Red Flag lưu ở trình duyệt theo dạng cũ (3 ô tick giá trị / công thức / định dạng số). */
interface LegacyCheckpoint {
  value?: boolean;
  formula?: boolean;
  format?: string;
}

/** Đổi khối Red Flag dạng cũ (3 ô tick giá trị / công thức / định dạng số) sang danh sách tiêu chí. */
export function normalizeCheckpoint(node: CheckpointNode): CheckpointNode {
  if (Array.isArray((node as Partial<CheckpointNode>).criteria)) return node;
  const legacy = node as CheckpointNode & LegacyCheckpoint;
  const scope = { sheet: legacy.sheet, range: legacy.range };
  const criteria: Criterion[] = [];
  if (parseRange(legacy.range.trim())) {
    if (legacy.value) criteria.push(newCriterion("value_equals", scope));
    if (legacy.formula) criteria.push(newCriterion("is_formula", scope));
    if (legacy.format) criteria.push(newCriterion("number_format", scope, { categories: [legacy.format] }));
  }
  const rest: Record<string, unknown> = { ...legacy };
  delete rest.value;
  delete rest.formula;
  delete rest.format;
  return { ...(rest as unknown as CheckpointNode), criteria };
}

/** Khối chỉ đọc: giữ nguyên khối của tài liệu soạn để không mất dữ liệu khi sửa các khối khác. */
export interface LockedNode {
  id: string;
  kind: "locked";
  block: { id: string; kind: LockedBlockKind } & Record<string, unknown>;
}

/** Kiểm chứng kết quả: bước đạt khi mọi điều kiện đạt (không phải cổng giữa luồng như Red Flag). */
export interface VerifyNode {
  id: string;
  kind: "verify";
  /** Trang tính và vùng mặc định cho điều kiện mới và cho "Lấy từ đáp án". */
  sheet: string;
  range: string;
  criteria: Criterion[];
}

/** Chung cho khối thành điều kiện học viên tự làm trên Desktop (giữ mã, trang tính, mô tả của kịch bản cũ). */
interface SessionCheckFields {
  checkId?: string;
  checkSheet?: string;
  description?: string;
}

/** Học viên tự bấm "Đã xong" (observation_only). */
export interface ConfirmNode extends SessionCheckFields {
  id: string;
  kind: "confirm";
  confirmText: string;
}

/** Câu hỏi học viên trả lời trên Desktop (learner_answer). */
export interface QuestionNode extends SessionCheckFields {
  id: string;
  kind: "question";
  prompt: string;
  answer: string;
  correctMessage: string;
  wrongMessage: string;
}

export type StepContentNode =
  | NoticeNode
  | SheetNode
  | FunctionNode
  | RangeNode
  | CheckpointNode
  | VerifyNode
  | ConfirmNode
  | QuestionNode
  | LockedNode;

/** Lược đồ cho tối đa 5 thông báo thường mỗi bước. */
export const MAX_NOTICES = 5;

export const NODE_KIND_META: Record<StepNodeKind, { label: string; shortDesc: string }> = {
  notice: {
    label: "Hiển thị thông báo thường",
    shortDesc: "Hiển thị lời nhắc, yêu cầu hoặc ghi chú bằng chữ cho học viên.",
  },
  sheet: {
    label: "Chọn trang tính",
    shortDesc:
      "Dẫn học viên mở đúng trang tính (bấm tab ở đáy cửa sổ Excel) trước khi thao tác trên trang đó.",
  },
  function: {
    label: "Chọn chức năng",
    shortDesc: "Chỉ định nút lệnh hoặc chức năng trên thanh Ribbon Excel.",
  },
  range: {
    label: "Chọn vùng",
    shortDesc: "Chỉ định trang tính và vùng ô mục tiêu hoặc dữ liệu tham chiếu.",
  },
  checkpoint: {
    label: "Red Flag · Điểm kiểm tra",
    shortDesc:
      "Cổng kiểm soát luồng đặt giữa các khối: cờ đúng thì không dẫn lại các thao tác trước cờ; cờ cuối đúng thì kết thúc bước; sai thì chỉ đúng ô sai để sửa.",
  },
  verify: {
    label: "Kiểm chứng kết quả",
    shortDesc:
      "Điều kiện bước phải đạt (không chặn giữa luồng như Red Flag): bước xong khi mọi điều kiện đạt.",
  },
  confirm: {
    label: "Học viên bấm Đã xong",
    shortDesc: "Bước quan sát, nhận xét: học viên tự bấm nút Đã xong, gia sư không chấm được trên file.",
  },
  question: {
    label: "Câu hỏi trả lời trên Desktop",
    shortDesc: "Học viên gõ câu trả lời ngắn trên cửa sổ gia sư; gia sư so với đáp án và giải thích.",
  },
};

/** Mã khối mới theo tài liệu soạn: "b" + 6 chữ thường/số, không trùng `taken` (soan-thu-cong.md mục 2.3). */
export function newBlockId(taken: Iterable<string> = []): string {
  const used = new Set(taken);
  const alphabet = "abcdefghijklmnopqrstuvwxyz0123456789";
  for (;;) {
    const bytes = crypto.getRandomValues(new Uint8Array(6));
    const id = `b${Array.from(bytes, (b) => alphabet[b % alphabet.length] ?? "a").join("")}`;
    if (!used.has(id)) return id;
  }
}

/**
 * Bản sao của một khối, đặt mã khối mới. Mã điều kiện ghi rõ trong khối được bỏ đi để không trùng với khối gốc
 * (tiêu chí của Red Flag tự sinh mã theo mã khối mới; khối chỉ đọc mất mã thì Red Flag không trỏ tới được nữa).
 */
export function duplicateNode(node: StepContentNode, nodes: StepContentNode[]): StepContentNode {
  const id = newBlockId(nodes.map((n) => n.id));
  const stripIds = (list: unknown) =>
    Array.isArray(list)
      ? (list as Record<string, unknown>[]).map((item) =>
          Object.fromEntries(Object.entries(item).filter(([key]) => key !== "id")),
        )
      : list;
  if (node.kind === "checkpoint" || node.kind === "verify") {
    return { ...structuredClone(node), id, criteria: stripIds(node.criteria) as Criterion[] };
  }
  if (node.kind === "confirm" || node.kind === "question") {
    const copy = { ...structuredClone(node), id };
    delete copy.checkId;
    return copy;
  }
  if (node.kind === "locked") {
    const block: Record<string, unknown> = { ...structuredClone(node.block), id };
    if ("criteria" in block) block.criteria = stripIds(block.criteria);
    if ("checks" in block) block.checks = stripIds(block.checks);
    delete block.check_id;
    return { id, kind: "locked", block: block as LockedNode["block"] };
  }
  return { ...structuredClone(node), id };
}

export function createDefaultNode(
  kind: StepNodeKind,
  nodes: StepContentNode[],
  step: Step,
  sheets: string[],
): StepContentNode {
  const id = newBlockId(nodes.map((node) => node.id));
  if (kind === "notice") {
    const hasTaskNode = nodes.some((n) => n.kind === "notice" && n.role === "task");
    return {
      id,
      kind: "notice",
      title: hasTaskNode ? "Thông báo thường" : "Yêu cầu bước",
      message: hasTaskNode ? "" : step.task,
      role: hasTaskNode ? "note" : "task",
      sheet: step.targets.cells[0]?.sheet ?? sheets[0] ?? "",
      anchor: "",
    };
  }
  if (kind === "sheet") {
    return {
      id,
      kind: "sheet",
      sheet: step.targets.cells[0]?.sheet ?? sheets[0] ?? "",
      instruction: "",
    };
  }
  if (kind === "function") {
    return {
      id,
      kind: "function",
      control: "",
      tab: "TabHome",
      label: "",
      instruction: "",
    };
  }
  if (kind === "confirm") {
    return { id, kind: "confirm", confirmText: "Quan sát xong thì bấm Đã xong để tiếp tục." };
  }
  if (kind === "question") {
    return { id, kind: "question", prompt: "", answer: "", correctMessage: "", wrongMessage: "" };
  }
  if (kind === "verify") {
    const target = step.targets.cells.find((c) => c.role === "target") ?? step.targets.cells[0];
    const scope = { sheet: target?.sheet ?? sheets[0] ?? "", range: target?.range ?? "" };
    return {
      id,
      kind: "verify",
      ...scope,
      criteria: target?.range ? [newCriterion("value_equals", scope)] : [],
    };
  }
  if (kind === "checkpoint") {
    const target = step.targets.cells.find((c) => c.role === "target") ?? step.targets.cells[0];
    return {
      id,
      kind: "checkpoint",
      sheet: target?.sheet ?? sheets[0] ?? "",
      range: target?.range ?? "",
      criteria: target?.range
        ? [newCriterion("value_equals", { sheet: target.sheet ?? sheets[0] ?? "", range: target.range })]
        : [],
      existing: [],
      passMessage: "Kết quả đã đúng. Bước này hoàn thành.",
      failMessage: "",
    };
  }
  const firstCell = step.targets.cells[0];
  const hasRangeNode = nodes.some((n) => n.kind === "range");
  return {
    id,
    kind: "range",
    sheet: firstCell?.sheet ?? sheets[0] ?? "",
    range: hasRangeNode ? "" : (firstCell?.range ?? ""),
    role: "target",
    label: firstCell?.label ?? "",
    instruction: "",
  };
}

export const MAX_CHECKPOINTS = 8;

/** guide chỉ gồm chọn vùng ô / bấm nút thì sơ đồ sinh lại được; có chọn cột-dòng hay quan sát thì giữ nguyên. */
function isFlowGuide(guide: Step["guide"]): boolean {
  return (guide ?? []).every(
    (item) => item.action === "select_sheet" || item.action === "select_cells" || item.action === "click",
  );
}

/**
 * Chỉ dùng để XEM phiên bản cũ chưa có tài liệu soạn (trang phiên bản, chỉ đọc). Trình soạn dùng khối của
 * tài liệu soạn (authoring.ts).
 *
 * Dựng danh sách node của Sơ đồ nội dung:
 * - Khi có `savedNodes` (ví dụ `[]` lúc mới tạo bước từ Sơ đồ kịch bản), giữ nguyên danh sách đó.
 * - Khi `savedNodes` là `undefined` (bước đã có sẵn từ phiên bản lưu trước), suy ra từ `step`:
 *   thông báo → các thao tác theo thứ tự `guide` (xen Red Flag đúng vị trí `after`) → vùng, nút còn lại.
 */
export function resolveStepNodes(
  step: Step,
  sheets: string[],
  savedNodes?: StepContentNode[],
): StepContentNode[] {
  if (savedNodes !== undefined) {
    return savedNodes.map((node) => (node.kind === "checkpoint" ? normalizeCheckpoint(node) : node));
  }

  const derived: StepContentNode[] = [];
  const defaultSheet = step.targets.cells[0]?.sheet ?? sheets[0] ?? "";

  if (step.task.trim()) {
    derived.push({
      id: "notice_1",
      kind: "notice",
      title: "Yêu cầu bước",
      message: step.task,
      role: "task",
      sheet: step.task_anchor?.sheet ?? defaultSheet,
      anchor: step.task_anchor?.range ?? "",
    });
  }

  (step.notices ?? []).forEach((notice, idx) => {
    derived.push({
      id: `notice_${String(idx + 2)}`,
      kind: "notice",
      title: "Thông báo thường",
      message: notice.text,
      role: "note",
      sheet: notice.anchor?.sheet ?? defaultSheet,
      anchor: notice.anchor?.range ?? "",
    });
  });

  const cells = [...step.targets.cells];
  const ui = [...(step.targets.ui ?? [])];
  const rangeNode = (cell: CellTarget, instruction = ""): RangeNode => ({
    id: `range_${String(derived.filter((n) => n.kind === "range").length + 1)}`,
    kind: "range",
    sheet: cell.sheet ?? defaultSheet,
    range: cell.range,
    role: cell.role,
    label: cell.label ?? "",
    instruction,
  });
  const functionNode = (target: UiTarget, instruction = ""): FunctionNode => ({
    id: `function_${String(derived.filter((n) => n.kind === "function").length + 1)}`,
    kind: "function",
    control: target.control,
    tab: target.tab,
    label: target.label ?? target.control,
    instruction,
  });
  const guideLength = step.guide?.length ?? 0;
  const flags = (step.checkpoints ?? []).map((_, idx) => checkpointNode(step, idx, defaultSheet));
  const flagsAt = (position: number) =>
    (step.checkpoints ?? []).forEach((checkpoint, idx) => {
      const flag = flags[idx];
      if (flag && Math.min(checkpoint.after, guideLength) === position) derived.push(flag);
    });

  const guide = isFlowGuide(step.guide) ? (step.guide ?? []) : [];
  guide.forEach((item, position) => {
    flagsAt(position);
    if (item.action === "select_sheet") {
      derived.push({
        id: `sheet_${String(derived.filter((n) => n.kind === "sheet").length + 1)}`,
        kind: "sheet",
        sheet: item.sheet,
        instruction: item.text,
      });
    } else if (item.action === "select_cells") {
      const at = cells.findIndex((c) => c.role === "target" && c.range === item.range);
      const [cell] = at >= 0 ? cells.splice(at, 1) : [{ range: item.range, role: "target" as const }];
      if (cell) derived.push(rangeNode(cell, item.text));
    } else if (item.action === "click") {
      const at = ui.findIndex((u) => u.control === item.control);
      const [target] = at >= 0 ? ui.splice(at, 1) : [{ control: item.control, tab: item.tab }];
      if (target) derived.push(functionNode(target, item.text));
    }
  });
  if (guide.length === 0) {
    cells.splice(0).forEach((cell) => {
      if (cell.range.trim()) derived.push(rangeNode(cell));
    });
    ui.splice(0).forEach((target) => derived.push(functionNode(target)));
  }
  for (let position = guide.length; position <= guideLength; position += 1) flagsAt(position);
  cells.forEach((cell) => {
    if (cell.range.trim()) derived.push(rangeNode(cell));
  });
  ui.forEach((target) => derived.push(functionNode(target)));

  return derived;
}

/** Gốc id của điều kiện do các khối Red Flag tạo ra (id tối đa 40 ký tự, duy nhất trong cả kịch bản). */
function checkpointBase(step: Step): string {
  return `${step.id.slice(0, 26)}_cp`;
}

/** Tiền tố id điều kiện của Red Flag thứ `index` (đếm từ 0) trong bước. */
export function checkpointPrefix(step: Step, index: number): string {
  return `${checkpointBase(step)}${String(index + 1)}_`;
}

function checkpointNode(step: Step, index: number, defaultSheet: string): CheckpointNode {
  const gate = step.checkpoints?.[index];
  const prefix = checkpointPrefix(step, index);
  const generated = step.checks.filter((c) => c.id?.startsWith(prefix));
  const criteria = generated.map((check) => {
    const rest: Record<string, unknown> = { ...check };
    delete rest.id;
    return rest as Criterion;
  });
  const first = criteria.find((c) => typeof c.range === "string");
  return {
    id: `checkpoint_${String(index + 1)}`,
    kind: "checkpoint",
    sheet: typeof first?.sheet === "string" ? first.sheet : defaultSheet,
    range: typeof first?.range === "string" ? first.range : "",
    criteria,
    existing: (gate?.checks ?? []).filter((id) => !generated.some((c) => c.id === id)),
    passMessage: gate?.pass_message ?? "",
    failMessage: gate?.fail_message ?? "",
  };
}

const LOCKED_LABELS: Record<LockedBlockKind, string> = { raw: "Phần giữ nguyên từ bản cũ" };

export function summarizeNode(node: StepContentNode): { tag: string; title: string; meta: string } {
  if (node.kind === "verify") {
    return {
      tag: "Kiểm chứng kết quả",
      title: `${String(node.criteria.length)} điều kiện`,
      meta: node.range.trim() ? `Kiểm ${node.range.trim()}` : "Bước đạt khi mọi điều kiện đạt",
    };
  }
  if (node.kind === "confirm") {
    return {
      tag: "Học viên bấm Đã xong",
      title: node.confirmText || "(Chưa nhập câu nhắc)",
      meta: "Không chấm trên file",
    };
  }
  if (node.kind === "question") {
    return {
      tag: "Câu hỏi trả lời trên Desktop",
      title: node.prompt || "(Chưa nhập câu hỏi)",
      meta: node.answer ? `Đáp án: ${node.answer}` : "Chưa nhập đáp án",
    };
  }
  if (node.kind === "locked") {
    const block = node.block;
    const count = (key: string) => (Array.isArray(block[key]) ? (block[key] as unknown[]).length : 0);
    const title = [
      count("guide_items") ? `${String(count("guide_items"))} thao tác` : "",
      count("checks") ? `${String(count("checks"))} điều kiện` : "",
      block.operation ? "thao tác cấu trúc" : "",
    ]
      .filter(Boolean)
      .join(", ");
    return { tag: LOCKED_LABELS[block.kind], title: title || "(trống)", meta: "Chỉ đọc · chưa có biểu mẫu" };
  }
  if (node.kind === "notice") {
    return {
      tag: "Thông báo thường",
      title: node.message.trim() || node.title || "(Chưa nhập nội dung thông báo)",
      meta: [
        node.role === "task" ? "Thông báo bước" : node.title || "Thông báo thường",
        node.anchor?.trim() ? `Tại ${node.sheet ? `${node.sheet}!` : ""}${node.anchor.trim()}` : null,
      ]
        .filter(Boolean)
        .join(" · "),
    };
  }
  if (node.kind === "sheet") {
    return {
      tag: "Chọn trang tính",
      title: node.sheet.trim() || "(Chưa chọn trang tính)",
      meta: "Bấm tab ở đáy cửa sổ Excel",
    };
  }
  if (node.kind === "function") {
    const title = node.label.trim() || node.control.trim() || "(Chưa chọn chức năng)";
    const tabPart = node.tab?.trim() ? `${node.tab.trim()} · ` : "";
    return {
      tag: "Chọn chức năng",
      title,
      meta: node.control.trim() ? `${tabPart}${node.control.trim()}` : "Chưa gắn mã lệnh",
    };
  }
  if (node.kind === "checkpoint") {
    const total = normalizeCheckpoint(node).criteria.length + node.existing.length;
    return {
      tag: "Red Flag",
      title: "Điểm kiểm tra kết quả",
      meta: node.range.trim()
        ? `Kiểm ${node.range.trim()} · ${String(total)} tiêu chí`
        : `${String(total)} tiêu chí`,
    };
  }
  return {
    tag: "Chọn vùng",
    title: node.range.trim() || "(Chưa chọn vùng)",
    meta: node.sheet ? `Sheet: ${node.sheet}` : "Chưa chọn trang tính",
  };
}
