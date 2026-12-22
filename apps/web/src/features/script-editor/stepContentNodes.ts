import type { Step } from "@/api/types";
import { parseRange } from "@/lib/a1";

import { type Criterion, newCriterion } from "./criteriaCatalog";
import { findDialog, findDialogControl, findDialogTab } from "./dialogCatalog";
import { type FormulaArgument, formulaText } from "./formulaText";
import { findRibbonTab, locateRibbonCommand, ribbonLabel, viewTabFor } from "./ribbonCatalog";

export type StepNodeKind =
  | "notice"
  | "sheet"
  | "function"
  | "range"
  | "lines"
  | "operation"
  | "formula"
  | "fill"
  | "dialog"
  | "checkpoint"
  | "verify"
  | "confirm"
  | "question";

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

/**
 * Mở trang tính: gia sư khoanh tab trang tính ở đáy cửa sổ Excel (lưu thành thao tác `select_sheet`). `add`:
 * học viên thêm trang mới tên `sheet` (thao tác `add_sheet`): gia sư khoanh nút + rồi khoanh tab vừa thêm để
 * nhắc nhấp đúp đổi tên.
 */
export interface SheetNode {
  id: string;
  kind: "sheet";
  sheet: string;
  add?: boolean;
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
  /** Thao tác trong luồng chỉ cho học viên quan sát nút (`observe`), không bấm. */
  observe?: boolean;
}

/** Chọn cả cột hoặc cả dòng (thao tác `select`); danh sách có thể không liền nhau như D, E, H. */
export interface LinesNode {
  id: string;
  kind: "lines";
  axis: "cols" | "rows";
  lines: string[];
  instruction: string;
}

export type OperationAction = "hide" | "unhide" | "insert" | "delete" | "resize";

/** Thao tác cấu trúc của bước (`step.operation`): ẩn, hiện, chèn, xóa, đổi kích thước dòng/cột. */
export interface OperationNode {
  id: string;
  kind: "operation";
  action: OperationAction;
  axis: "cols" | "rows";
  lines: string[];
  /** Chèn: số dòng/cột chèn (mặc định 1). */
  count?: number;
  /** Đổi kích thước: số đo sau thao tác theo từng dòng/cột. */
  sizes: Record<string, number>;
}

/** Nhập công thức vào ô (thao tác `enter_formula`): hàm + tham số, hoặc nguyên văn `raw`. */
export interface FormulaNode {
  id: string;
  kind: "formula";
  sheet: string;
  range: string;
  label: string;
  fn: string;
  args: FormulaArgument[];
  /** Công thức nguyên văn (không tách được thành một lời gọi hàm); chỉ dùng khi `fn` trống. */
  raw: string;
  instruction: string;
  inTargets?: boolean;
  /** false: Desktop không dẫn từng bước nhỏ lúc gõ (mặc định dẫn: gõ =SUM(, bôi vùng, dấu phân cách…). */
  stepwise?: boolean;
  /** Ý nghĩa tham số trong bảng (tham số như viết trong công thức → lời), hiện cạnh bước nhỏ gõ tham số đó. */
  argumentNotes?: Record<string, string>;
}

/** Sao chép công thức từ ô nguồn sang vùng đích (thao tác `fill`). */
export interface FillNode {
  id: string;
  kind: "fill";
  sheet: string;
  from: string;
  range: string;
  label: string;
  method: "fill_handle" | "copy_paste";
  instruction: string;
  inTargets?: boolean;
}

/** Thao tác trong hộp thoại Excel (`dialog`): mã hộp thoại, tab, điều khiển theo danh mục dialogs.json. */
export interface DialogNode {
  id: string;
  kind: "dialog";
  dialog: string;
  /** Để trống: lấy tab của điều khiển trong danh mục. */
  tab: string;
  /** Để trống: chỉ cần mở tab. */
  control: string;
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
  | LinesNode
  | OperationNode
  | FormulaNode
  | FillNode
  | DialogNode
  | CheckpointNode
  | VerifyNode
  | ConfirmNode
  | QuestionNode
  | LockedNode;

/** Lược đồ cho tối đa 5 thông báo thường mỗi bước. */
export const MAX_NOTICES = 5;

export const NODE_KIND_META: Record<StepNodeKind, { label: string; shortDesc: string }> = {
  notice: {
    label: "Lời nhắn cho học viên",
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
  formula: {
    label: "Nhập công thức",
    shortDesc:
      "Chọn ô, chọn hàm trong danh mục và từng tham số (vùng hoặc giá trị, có $); sinh lời dẫn và Điểm kiểm tra.",
  },
  fill: {
    label: "Sao chép công thức",
    shortDesc: "Sao chép công thức từ ô nguồn sang vùng đích bằng nút điền (Fill Handle) hoặc Copy/Paste.",
  },
  dialog: {
    label: "Trong hộp thoại",
    shortDesc:
      "Dẫn học viên làm trong hộp thoại Excel (Format Cells, Sort, Page Setup, Insert Function, trang in…): mở tab, chọn mục, đánh dấu, bấm OK.",
  },
  operation: {
    label: "Thao tác cấu trúc",
    shortDesc:
      "Ẩn, hiện, chèn, xóa hoặc đổi kích thước cột/dòng theo đề; xem trạng thái sau thao tác và đề xuất Điểm kiểm tra.",
  },
  lines: {
    label: "Chọn cột/dòng",
    shortDesc:
      "Dẫn học viên chọn cả cột hoặc cả dòng (bấm tiêu đề), kể cả các cột không liền nhau như D, E, H.",
  },
  checkpoint: {
    label: "Điểm kiểm tra",
    shortDesc:
      "Điểm kiểm tra đặt giữa hoặc cuối các khối: đúng thì không dẫn lại các thao tác trước đó; điểm cuối đúng thì kết thúc bước; sai thì chỉ đúng ô sai để sửa.",
  },
  verify: {
    label: "Kiểm chứng kết quả",
    shortDesc:
      "Điều kiện bước phải đạt (không chặn giữa luồng như Điểm kiểm tra): bước xong khi mọi điều kiện đạt.",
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
  if (kind === "lines") {
    return { id, kind: "lines", axis: "cols", lines: [], instruction: "" };
  }
  if (kind === "formula") {
    const target = step.targets.cells.find((c) => c.role === "target") ?? step.targets.cells[0];
    const first = target?.range.split(":")[0] ?? "";
    return {
      id,
      kind: "formula",
      sheet: target?.sheet ?? "",
      range: first,
      label: "",
      fn: "",
      args: [],
      raw: "",
      instruction: "",
    };
  }
  if (kind === "fill") {
    const source = nodes.findLast((n) => n.kind === "formula");
    return {
      id,
      kind: "fill",
      sheet: source?.kind === "formula" ? source.sheet : "",
      from: source?.kind === "formula" ? source.range : "",
      range: "",
      label: "",
      method: "fill_handle",
      instruction: "",
    };
  }
  if (kind === "dialog") {
    // Thường đi sau khối Chọn chức năng mở hộp thoại hoặc khối Trong hộp thoại khác: lấy cùng hộp thoại
    const previous = nodes.findLast((n) => n.kind === "dialog");
    return {
      id,
      kind: "dialog",
      dialog: previous?.kind === "dialog" ? previous.dialog : "FormatCells",
      tab: "",
      control: "",
      instruction: "",
    };
  }
  if (kind === "operation") {
    // Thường đi ngay sau khối Chọn cột/dòng của cùng thao tác: lấy sẵn trục và danh sách
    const select = nodes.findLast((n) => n.kind === "lines");
    return {
      id,
      kind: "operation",
      action: "hide",
      axis: select?.kind === "lines" ? select.axis : "cols",
      lines: select?.kind === "lines" ? [...select.lines] : [],
      sizes: {},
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
      criteria: target?.range && !usesCommand(nodes) ? [newCriterion("value_equals", scope)] : [],
    };
  }
  if (kind === "checkpoint") {
    const target = step.targets.cells.find((c) => c.role === "target") ?? step.targets.cells[0];
    return {
      id,
      kind: "checkpoint",
      sheet: target?.sheet ?? sheets[0] ?? "",
      range: target?.range ?? "",
      criteria:
        target?.range && !usesCommand(nodes)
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

/**
 * Bước làm bằng nút lệnh, hộp thoại, thao tác dòng/cột (định dạng, sắp xếp, in…): giá trị ô không cho biết học viên
 * đã làm hay chưa nên không đặt sẵn điều kiện "Giá trị khớp đáp án". Bước có nhập công thức thì vẫn đặt.
 */
function usesCommand(nodes: StepContentNode[]): boolean {
  if (nodes.some((n) => n.kind === "formula" || n.kind === "fill")) return false;
  // AutoSum, Insert Function cũng là nút nhưng cho ra giá trị
  if (nodes.some((n) => n.kind === "function" && /^(AutoSum|Function)/.test(n.control))) return false;
  return nodes.some((n) => ["function", "dialog", "operation", "lines", "sheet"].includes(n.kind));
}

export const MAX_CHECKPOINTS = 8;

export const OPERATION_LABELS: Record<OperationAction, string> = {
  hide: "Ẩn",
  unhide: "Hiện",
  insert: "Chèn",
  delete: "Xóa",
  resize: "Đổi kích thước",
};

const LOCKED_LABELS: Record<LockedBlockKind, string> = { raw: "Phần giữ nguyên từ bản cũ" };

export function summarizeNode(
  node: StepContentNode,
  defaultSheet?: string,
): { tag: string; title: string; meta: string } {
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
      tag: "Lời nhắn cho học viên",
      title: node.message.trim() || node.title || "(Chưa nhập nội dung thông báo)",
      meta: [
        node.role === "task" ? "Yêu cầu của bước" : node.title || "Lời nhắn cho học viên",
        node.anchor?.trim() ? `Tại ${node.sheet ? `${node.sheet}!` : ""}${node.anchor.trim()}` : null,
      ]
        .filter(Boolean)
        .join(" · "),
    };
  }
  if (node.kind === "sheet") {
    if (node.add) {
      return {
        tag: "Thêm trang tính",
        title: node.sheet.trim() || "(Chưa nhập tên trang mới)",
        meta: "Bấm + ở đáy cửa sổ Excel rồi đổi tên tab",
      };
    }
    return {
      tag: "Chọn trang tính",
      title: node.sheet.trim() || "(Chưa chọn trang tính)",
      meta: "Bấm tab ở đáy cửa sổ Excel",
    };
  }
  if (node.kind === "formula") {
    return {
      tag: "Nhập công thức",
      title:
        formulaText(node.fn, node.args, node.raw) ??
        (node.fn ? `=${node.fn.toUpperCase()}(…)` : "(Chưa chọn hàm)"),
      meta: node.range.trim() ? `Ô ${node.range.trim().toUpperCase()}` : "Chưa chọn ô",
    };
  }
  if (node.kind === "fill") {
    return {
      tag: "Sao chép công thức",
      title: `${node.from.trim().toUpperCase() || "…"} → ${node.range.trim().toUpperCase() || "…"}`,
      meta: node.method === "copy_paste" ? "Copy/Paste" : "Kéo nút điền (Fill Handle)",
    };
  }
  if (node.kind === "dialog") {
    const info = findDialog(node.dialog);
    const control = findDialogControl(info, node.control);
    const tab = findDialogTab(info, node.tab || control?.tab);
    return {
      tag: "Trong hộp thoại",
      title: control?.label ?? (tab ? `Mở tab ${tab.label}` : "(Chưa chọn điều khiển)"),
      meta: [info?.label ?? "Chưa chọn hộp thoại", tab?.label].filter(Boolean).join(" · "),
    };
  }
  if (node.kind === "operation") {
    const what = node.axis === "cols" ? "cột" : "dòng";
    return {
      tag: "Thao tác cấu trúc",
      title: `${OPERATION_LABELS[node.action]} ${what} ${node.lines.join(", ") || "…"}`,
      meta:
        node.action === "insert"
          ? `Chèn ${String(node.count ?? 1)} ${what} vào trước`
          : "Theo bố cục lúc làm bước",
    };
  }
  if (node.kind === "lines") {
    const what = node.axis === "cols" ? "Cột" : "Dòng";
    return {
      tag: "Chọn cột/dòng",
      title: node.lines.length > 0 ? `${what} ${node.lines.join(", ")}` : `(Chưa nhập ${what.toLowerCase()})`,
      meta: "Bấm tiêu đề cột/dòng",
    };
  }
  if (node.kind === "function") {
    const control = node.control.trim();
    const hit = control ? locateRibbonCommand(control, node.tab) : undefined;
    const title =
      node.label.trim() || (hit ? ribbonLabel(hit.node, "vi") : control) || "(Chưa chọn chức năng)";
    let meta = "Chưa chọn nút lệnh";
    if (hit) {
      meta = [hit.tab, hit.group, ...hit.ancestors].map((item) => ribbonLabel(item, "vi")).join(" › ");
    } else if (control) {
      const tabInfo = node.tab ? findRibbonTab(viewTabFor(node.tab) ?? node.tab) : undefined;
      meta = tabInfo ? tabInfo.labelVi : control;
    }
    return {
      tag: node.observe ? "Quan sát nút" : "Chọn chức năng",
      title,
      meta,
    };
  }
  if (node.kind === "checkpoint") {
    const total = normalizeCheckpoint(node).criteria.length + node.existing.length;
    return {
      tag: "Điểm kiểm tra",
      title: "Điểm kiểm tra kết quả",
      meta: node.range.trim()
        ? `Kiểm ${node.range.trim()} · ${String(total)} tiêu chí`
        : `${String(total)} tiêu chí`,
    };
  }
  const rangeSheet = node.sheet.trim() || defaultSheet?.trim() || "";
  return {
    tag: "Chọn vùng",
    title: node.range.trim() || "(Chưa chọn vùng)",
    meta: rangeSheet ? `Trang ${rangeSheet}` : "Chưa chọn trang tính",
  };
}
