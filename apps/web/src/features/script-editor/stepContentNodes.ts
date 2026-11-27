import type { CellTarget, Check, NoticeAnchor, Step, UiTarget } from "@/api/types";
import { parseRange } from "@/lib/a1";

import { type Criterion, criterionIssues, newCriterion } from "./criteriaCatalog";

export type StepNodeKind = "notice" | "sheet" | "function" | "range" | "checkpoint";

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
}

export interface RangeNode {
  id: string;
  kind: "range";
  sheet: string;
  range: string;
  role: "target" | "source";
  label: string;
  instruction: string;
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

/** Đổi khối Red Flag dạng cũ (lưu ở localStorage) sang danh sách tiêu chí. */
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

export type StepContentNode = NoticeNode | SheetNode | FunctionNode | RangeNode | CheckpointNode;

/** Lược đồ cho tối đa 5 thông báo thường mỗi bước. */
export const MAX_NOTICES = 5;
export type StepNodeMap = Record<string, StepContentNode[]>;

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
};

export function stepNodesStorageKey(exerciseId: string, versionId?: string): string {
  return versionId ? `tutor-step-nodes-v2:v:${versionId}` : `tutor-step-nodes-v2:draft:${exerciseId}`;
}

export function loadStepNodeMap(storageKey: string): StepNodeMap {
  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    return parsed as StepNodeMap;
  } catch {
    return {};
  }
}

export function saveStepNodeMap(storageKey: string, map: StepNodeMap): void {
  try {
    localStorage.setItem(storageKey, JSON.stringify(map));
  } catch {
    // Bỏ qua khi trình duyệt chặn ghi localStorage
  }
}

export function clearStepNodeMap(storageKey: string): void {
  try {
    localStorage.removeItem(storageKey);
  } catch {
    // Bỏ qua khi trình duyệt chặn xóa localStorage
  }
}

export function nextNodeId(nodes: StepContentNode[], kind: StepNodeKind): string {
  const existing = new Set(nodes.map((node) => node.id));
  let idx = 1;
  while (existing.has(`${kind}_${String(idx)}`)) idx++;
  return `${kind}_${String(idx)}`;
}

export function createDefaultNode(
  kind: StepNodeKind,
  nodes: StepContentNode[],
  step: Step,
  sheets: string[],
): StepContentNode {
  const id = nextNodeId(nodes, kind);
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

/** Thao tác trong `guide` mà Sơ đồ nội dung diễn tả được: chọn vùng ô và bấm nút. */
type GuideItem = NonNullable<Step["guide"]>[number];
export const MAX_CHECKPOINTS = 8;

/** guide chỉ gồm chọn vùng ô / bấm nút thì sơ đồ sinh lại được; có chọn cột-dòng hay quan sát thì giữ nguyên. */
function isFlowGuide(guide: Step["guide"]): boolean {
  return (guide ?? []).every(
    (item) => item.action === "select_sheet" || item.action === "select_cells" || item.action === "click",
  );
}

/**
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

const CONTROL_PATTERN = /^[A-Za-z][A-Za-z0-9_]{1,63}$/;

/** Gốc id của điều kiện do các khối Red Flag tạo ra (id tối đa 40 ký tự, duy nhất trong cả kịch bản). */
function checkpointBase(step: Step): string {
  return `${step.id.slice(0, 26)}_cp`;
}

/** Tiền tố id điều kiện của Red Flag thứ `index` (đếm từ 0) trong bước. */
export function checkpointPrefix(step: Step, index: number): string {
  return `${checkpointBase(step)}${String(index + 1)}_`;
}

/** Điều kiện do khối Red Flag tạo ra (bị thay mỗi lần lưu sơ đồ). */
export function isGeneratedCheck(step: Step, check: Check): boolean {
  return new RegExp(`^${checkpointBase(step)}\\d+_`).test(check.id ?? "");
}

/** id của điều kiện sẵn có; điều kiện chưa có id thì đặt theo vị trí để Red Flag trỏ tới được. */
export function existingCheckId(step: Step, check: Check, index: number): string {
  return check.id ?? `${step.id.slice(0, 32)}_c${String(index + 1)}`;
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

/** Tiêu chí hợp lệ của cờ (tiêu chí còn lỗi không được lưu vào kịch bản). */
export function validCriteria(node: CheckpointNode): Criterion[] {
  return normalizeCheckpoint(node).criteria.filter((c) => criterionIssues(c).length === 0);
}

/** Thao tác của một node trên luồng: vùng mục tiêu → chọn vùng ô, chức năng → bấm nút. */
function guideItemOf(node: StepContentNode): GuideItem | undefined {
  if (node.kind === "sheet" && node.sheet.trim()) {
    const sheet = node.sheet.trim();
    return {
      action: "select_sheet",
      sheet,
      text: node.instruction.trim() || `Bấm vào trang tính ${sheet} ở đáy cửa sổ Excel.`,
    };
  }
  if (node.kind === "range" && node.role === "target" && parseRange(node.range.trim())) {
    const range = node.range.trim().toUpperCase();
    return {
      action: "select_cells",
      range,
      text: node.instruction.trim() || `Chọn vùng ${node.label.trim() || range}.`,
    };
  }
  if (node.kind === "function" && CONTROL_PATTERN.test(node.control.trim())) {
    const control = node.control.trim();
    return {
      action: "click",
      control,
      ...(node.tab?.trim() ? { tab: node.tab.trim() } : {}),
      text: node.instruction.trim() || `Bấm ${node.label.trim() || control}.`,
    };
  }
  return undefined;
}

/**
 * Đổi luồng trên sơ đồ thành `guide` + `checkpoints` + điều kiện chấm của các Red Flag.
 * guide chỉ sinh lại khi bước đã dùng guide dạng chọn vùng / bấm nút hoặc có Red Flag (cần vị trí trong luồng).
 */
function applyFlow(step: Step, nodes: StepContentNode[]): Pick<Step, "checks" | "checkpoints" | "guide"> {
  const flagNodes = nodes
    .filter((n): n is CheckpointNode => n.kind === "checkpoint")
    .slice(0, MAX_CHECKPOINTS);
  const flowGuide = isFlowGuide(step.guide);
  const regenerate =
    flowGuide && (step.guide !== undefined || flagNodes.length > 0 || nodes.some((n) => n.kind === "sheet"));
  const generatedGuide: GuideItem[] = [];
  const positions = new Map<CheckpointNode, number>();
  for (const node of nodes) {
    if (node.kind === "checkpoint") positions.set(node, generatedGuide.length);
    const item = guideItemOf(node);
    if (item) generatedGuide.push(item);
  }
  // Không cắt bớt: vượt giới hạn của lược đồ thì báo lỗi chặn lưu, tránh mất thao tác mà không ai hay
  const guide = regenerate ? generatedGuide : step.guide;

  const used = new Set(flagNodes.flatMap((n) => n.existing));
  const kept = step.checks
    .filter((c) => !isGeneratedCheck(step, c))
    .map((c, i) => (used.has(existingCheckId(step, c, i)) ? { ...c, id: existingCheckId(step, c, i) } : c));
  const generated: Check[] = [];
  const checkpoints: NonNullable<Step["checkpoints"]> = [];
  flagNodes.forEach((node, index) => {
    const prefix = checkpointPrefix(step, index);
    const own = validCriteria(node).map((criterion, i): Check => ({
      ...criterion,
      id: `${prefix}${String(i + 1)}`,
    }));
    generated.push(...own);
    const ids = [
      ...node.existing.filter((id) => kept.some((c) => c.id === id && c.type !== "observation_only")),
      ...own.map((c) => c.id ?? ""),
    ];
    if (ids.length === 0 || !node.passMessage.trim()) return;
    checkpoints.push({
      after: Math.min(positions.get(node) ?? 0, guide?.length ?? 0),
      checks: ids,
      pass_message: node.passMessage.trim(),
      ...(node.failMessage.trim() ? { fail_message: node.failMessage.trim() } : {}),
    });
  });
  const checks = [...kept, ...generated];
  return {
    checks: checks.length > 0 ? checks : step.checks,
    ...(checkpoints.length > 0 ? { checkpoints } : {}),
    ...(guide && guide.length > 0 ? { guide } : {}),
  };
}

/** Vị trí hợp lệ của khối thông báo theo lược đồ, hoặc `undefined` khi để trống / sai địa chỉ. */
export function noticeAnchor(node: NoticeNode): NoticeAnchor | undefined {
  const range = node.anchor?.trim().toUpperCase() ?? "";
  if (!parseRange(range)) return undefined;
  return { ...(node.sheet ? { sheet: node.sheet } : {}), range };
}

/** Đồng bộ cấu hình từ các node trên Sơ đồ nội dung về dữ liệu `Step` chuẩn lược đồ v1. */
export function applyNodesToStep(step: Step, nodes: StepContentNode[]): Step {
  const taskNode = nodes.find((n): n is NoticeNode => n.kind === "notice" && n.role === "task");
  const firstNote = nodes.find((n): n is NoticeNode => n.kind === "notice" && Boolean(n.message.trim()));
  // Bước luôn có yêu cầu: không có khối Yêu cầu bước thì lấy thông báo đầu tiên, rồi yêu cầu cũ, rồi tên bước
  const nextTask =
    taskNode?.message.trim() ||
    firstNote?.message.trim() ||
    step.task.trim() ||
    step.title.trim() ||
    "Thực hiện bước này.";

  const rangeNodes = nodes.filter((n): n is RangeNode => n.kind === "range");
  const validCells: CellTarget[] = rangeNodes
    .filter((n) => Boolean(parseRange(n.range.trim())))
    .map((n) => ({
      sheet: n.sheet,
      range: n.range.trim().toUpperCase(),
      role: n.role,
      ...(n.label.trim() ? { label: n.label.trim() } : {}),
    }));

  const nextCells =
    validCells.length > 0 ? validCells : rangeNodes.length > 0 ? step.targets.cells : step.targets.cells;

  const uiTargets: UiTarget[] = nodes
    .filter((n): n is FunctionNode => n.kind === "function" && CONTROL_PATTERN.test(n.control.trim()))
    .map((n) => ({
      control: n.control.trim(),
      ...(n.tab?.trim() ? { tab: n.tab.trim() } : {}),
      ...(n.label.trim() ? { label: n.label.trim() } : {}),
    }));

  const taskAnchor = taskNode ? noticeAnchor(taskNode) : undefined;
  const notices = nodes
    .filter((n): n is NoticeNode => n.kind === "notice" && n.role === "note" && Boolean(n.message.trim()))
    .slice(0, MAX_NOTICES)
    .map((n) => {
      const anchor = noticeAnchor(n);
      return { text: n.message.trim(), ...(anchor ? { anchor } : {}) };
    });
  const rest: Step = { ...step };
  delete rest.task_anchor;
  delete rest.notices;
  delete rest.checkpoints;
  delete rest.guide;
  const flow = applyFlow(step, nodes);

  return {
    ...rest,
    task: nextTask,
    ...(taskAnchor ? { task_anchor: taskAnchor } : {}),
    ...(notices.length > 0 ? { notices } : {}),
    ...flow,
    hints: syncLocationHint(step.hints, nextCells, uiTargets),
    targets: {
      cells: nextCells,
      ...(uiTargets.length > 0 ? { ui: uiTargets } : {}),
    },
  };
}

/** Vùng a nằm trong vùng b (cùng trang tính; thiếu tên trang tính coi là trang tính của bài). */
function inside(a: CellTarget, b: CellTarget, defaultSheet?: string): boolean {
  const boxA = parseRange(a.range);
  const boxB = parseRange(b.range);
  const sheetA = a.sheet ?? defaultSheet;
  const sheetB = b.sheet ?? defaultSheet;
  if (!boxA || !boxB || (sheetA && sheetB && sheetA !== sheetB)) return false;
  return boxB.r1 <= boxA.r1 && boxB.r2 >= boxA.r2 && boxB.c1 <= boxA.c1 && boxB.c2 >= boxA.c2;
}

/**
 * Gợi ý cấp 3 (chỉ vị trí) khoanh theo vùng và nút hiện tại của sơ đồ: bỏ chỗ khoanh đã không còn thuộc bước
 * (ví dụ vừa đổi vùng ở khối Chọn vùng); không còn chỗ nào thì khoanh vùng mục tiêu và nút đầu tiên.
 */
function syncLocationHint(
  hints: Step["hints"],
  cells: CellTarget[],
  ui: UiTarget[],
  defaultSheet?: string,
): Step["hints"] {
  const [orientation, tool, location, detailed] = hints;
  const kept = location.highlight.filter((mark) =>
    mark.cells
      ? cells.some((cell) => inside(mark.cells as CellTarget, cell, defaultSheet))
      : ui.some((u) => u.control === mark.ui?.control),
  );
  // Mọi chỗ khoanh còn đúng: giữ nguyên (mở trang không tự đổi kịch bản)
  if (kept.length === location.highlight.length) return hints;
  // Có chỗ khoanh cũ bị bỏ (ví dụ vừa đổi địa chỉ): khoanh thêm vùng mục tiêu chưa được khoanh
  const uncovered = cells
    .filter((cell) => cell.role === "target")
    .filter((cell) => !kept.some((mark) => mark.cells && inside(cell, mark.cells, defaultSheet)))
    .map((cell) => ({ cells: cell }));
  const highlight: Step["hints"][2]["highlight"] = [...uncovered, ...kept];
  if (highlight.length === 0 && ui[0]) highlight.push({ ui: ui[0] });
  if (highlight.length === 0 || JSON.stringify(highlight) === JSON.stringify(location.highlight))
    return hints;
  return [orientation, tool, { ...location, highlight }, detailed];
}

export function summarizeNode(node: StepContentNode): { tag: string; title: string; meta: string } {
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

/**
 * Sửa tự động những chỗ giảng viên không sửa được trên sơ đồ (dữ liệu cũ hoặc sinh ngầm): yêu cầu bước trống,
 * gợi ý cấp 3 còn khoanh vùng / nút đã không thuộc bước. Không đổi gì thì trả lại đúng `step`.
 */
export function repairStep(step: Step, defaultSheet: string): Step {
  const task = step.task.trim() ? step.task : step.title.trim() || "Thực hiện bước này.";
  const hints = syncLocationHint(step.hints, step.targets.cells, step.targets.ui ?? [], defaultSheet);
  return task === step.task && hints === step.hints ? step : { ...step, task, hints };
}
