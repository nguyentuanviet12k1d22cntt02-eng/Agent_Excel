/**
 * Tài liệu soạn authoring/1 trên Web (docs/thiet-ke/soan-thu-cong.md): kiểu dữ liệu, thao tác trên nhóm/bước,
 * chuyển khối ↔ node của Sơ đồ nội dung, gắn lỗi của Backend về bước và khối.
 *
 * Web KHÔNG biên dịch sang kịch bản v1 (quyết định D2): `scriptView` chỉ dựng phần kịch bản mà sơ đồ cần để vẽ
 * (tên bước, vùng, nhóm trang tính, điều kiện có mã). Lỗi và kết quả biên dịch thật do Backend trả về.
 */
import type { components } from "@/api/schema";
import type { CellTarget, Check, Script, Step, UiTarget } from "@/api/types";

import type { Criterion } from "./criteriaCatalog";
import type { FormulaArgument } from "./formulaText";
import {
  type CheckpointNode,
  type ConfirmNode,
  type QuestionNode,
  type VerifyNode,
  type FunctionNode,
  type DialogNode,
  type FillNode,
  type FormulaNode,
  type LinesNode,
  type OperationAction,
  type OperationNode,
  type LockedBlockKind,
  newBlockId,
  type NoticeNode,
  normalizeCheckpoint,
  type RangeNode,
  type StepContentNode,
} from "./stepContentNodes";

/** Một nhóm trang tính trên sơ đồ kịch bản: các bước có chỉ số trong [start, end). */
export interface SheetStepGroup {
  sheet: string;
  start: number;
  end: number;
  /** Lần thứ mấy làm trên trang này (từ 2; bỏ trống là lần đầu). */
  visit?: number;
}

export const AUTHORING_FORMAT = "authoring/1";
export const MAX_STEPS = 60;

export type AuthoringIssue = components["schemas"]["AuthoringIssue"];

export interface Anchor {
  sheet?: string;
  range?: string;
}

export type Block =
  | { id: string; kind: "task"; text?: string; anchor?: Anchor }
  | { id: string; kind: "notice"; text?: string; anchor?: Anchor }
  | { id: string; kind: "sheet"; sheet?: string; add?: boolean; instruction?: string }
  | {
      id: string;
      kind: "range";
      sheet?: string;
      range?: string;
      role?: "target" | "source";
      label?: string;
      instruction?: string;
      in_targets?: boolean;
      in_guide?: boolean;
    }
  | {
      id: string;
      kind: "ribbon";
      control?: string;
      tab?: string;
      label?: string;
      instruction?: string;
      in_targets?: boolean;
      in_guide?: boolean;
      observe?: boolean;
    }
  | { id: string; kind: "lines"; axis?: "cols" | "rows"; lines?: string[]; instruction?: string }
  | {
      id: string;
      kind: "formula";
      sheet?: string;
      range?: string;
      label?: string;
      function?: string;
      arguments?: FormulaArgument[];
      formula?: string;
      instruction?: string;
      in_targets?: boolean;
      stepwise?: boolean;
      argument_notes?: Record<string, string>;
    }
  | {
      id: string;
      kind: "fill";
      sheet?: string;
      from?: string;
      range?: string;
      label?: string;
      method?: "fill_handle" | "copy_paste";
      instruction?: string;
      in_targets?: boolean;
    }
  | {
      id: string;
      kind: "dialog";
      dialog?: string;
      tab?: string;
      control?: string;
      instruction?: string;
    }
  | {
      id: string;
      kind: "operation";
      action?: OperationAction;
      axis?: "cols" | "rows";
      lines?: string[];
      count?: number;
      sizes?: Record<string, number>;
    }
  | {
      id: string;
      kind: "checkpoint";
      criteria?: Criterion[];
      uses?: string[];
      pass_message?: string;
      fail_message?: string;
    }
  | { id: string; kind: "verify"; criteria?: Criterion[] }
  | {
      id: string;
      kind: "confirm";
      confirm_text?: string;
      check_id?: string;
      sheet?: string;
      description?: string;
    }
  | {
      id: string;
      kind: "question";
      prompt?: string;
      answer?: string;
      correct_message?: string;
      wrong_message?: string;
      check_id?: string;
      sheet?: string;
      description?: string;
    }
  | ({ id: string; kind: LockedBlockKind } & Record<string, unknown>);

export interface AuthoringStep {
  id: string;
  title?: string;
  skills?: string[];
  reference_ids?: string[];
  blocks: Block[];
  hints?: Record<string, Record<string, unknown>>;
  feedback?: Record<string, unknown>[];
  signals?: Record<string, unknown>;
}

export interface AuthoringGroup {
  id: string;
  sheet?: string;
  steps: AuthoringStep[];
}

export interface AuthoringDoc {
  format: typeof AUTHORING_FORMAT;
  exercise: { title?: string; summary?: string; sheet?: string; skills?: string[] };
  meta?: Record<string, unknown>;
  references?: Record<string, unknown>[];
  global_checks?: Record<string, unknown>[];
  completion?: Record<string, unknown>;
  emit_sheet_groups?: boolean;
  groups: AuthoringGroup[];
}

export function emptyDoc(title: string, sheet: string): AuthoringDoc {
  return { format: AUTHORING_FORMAT, exercise: { title, sheet }, groups: [] };
}

export interface FlatStep {
  group: number;
  position: number; // vị trí trong nhóm
  step: AuthoringStep;
}

/** Các bước theo thứ tự làm bài (nhóm nối tiếp nhau); chỉ số trong danh sách này là "chỉ số bước" của sơ đồ. */
export function flatSteps(doc: AuthoringDoc): FlatStep[] {
  return doc.groups.flatMap((group, g) =>
    group.steps.map((step, position) => ({ group: g, position, step })),
  );
}

/** Nhóm trang tính theo khoảng chỉ số bước (dùng cho sơ đồ kịch bản). */
export function stepGroups(doc: AuthoringDoc): SheetStepGroup[] {
  let start = 0;
  const visits = new Map<string, number>();
  return doc.groups.map((group) => {
    const end = start + group.steps.length;
    const sheet = group.sheet ?? doc.exercise.sheet ?? "";
    const visit = (visits.get(sheet) ?? 0) + 1;
    visits.set(sheet, visit);
    const out = { sheet, start, end, ...(visit > 1 && { visit }) };
    start = end;
    return out;
  });
}

/** Tên nhóm để hiện: trang làm lại lần nữa ghi thêm lượt, "TH Luong (lượt 2)". */
export const groupLabel = ({ sheet, visit }: Pick<SheetStepGroup, "sheet" | "visit">): string =>
  visit ? `${sheet} (lượt ${String(visit)})` : sheet;

/** Lựa chọn trang tính khi thêm bước: các nhóm đang có, trang chưa có nhóm, và quay lại trang đã làm trước đó. */
export function newGroupOptions(groups: readonly SheetStepGroup[], sheets: readonly string[]) {
  const last = groups.at(-1)?.sheet;
  return sheets
    .filter((sheet) => sheet !== last)
    .map((sheet) => {
      const visit = groups.filter((group) => group.sheet === sheet).length + 1;
      const label =
        visit > 1 ? `${groupLabel({ sheet, visit })} · quay lại, ở cuối bài` : `${sheet} · nhóm mới`;
      return { sheet, groupIndex: -1, label };
    });
}

const isTarget = (block: Block): block is Extract<Block, { kind: "range" }> =>
  block.kind === "range" && block.in_targets !== false;

/** Trang tính chính của bước: trang của vùng mục tiêu đầu tiên (giống excel_core step_sheet). */
export function primarySheet(step: AuthoringStep, fallback: string): string {
  const ranges = step.blocks.filter(isTarget);
  const primary = ranges.find((block) => (block.role ?? "target") === "target") ?? ranges[0];
  return primary?.sheet || fallback;
}

/** Điều kiện có mã trong bước (để Red Flag trỏ tới qua `uses`): mã tự sinh của Red Flag theo id khối. */
export function stepChecks(step: AuthoringStep): Check[] {
  const checks: Check[] = [];
  const withId = (list: unknown) =>
    ((Array.isArray(list) ? list : []) as Record<string, unknown>[]).filter((c) => typeof c.id === "string");
  for (const block of step.blocks) {
    if (block.kind === "checkpoint") {
      (block.criteria ?? []).forEach((criterion, j) => {
        checks.push({ ...criterion, id: criterion.id ?? `${block.id}_${String(j + 1)}` } as unknown as Check);
      });
    } else if (block.kind === "verify") {
      for (const check of withId(block.criteria)) checks.push(check as unknown as Check);
    } else if (block.kind === "raw") {
      for (const check of withId(block.checks)) checks.push(check as unknown as Check);
    } else if (
      (block.kind === "confirm" || block.kind === "question") &&
      typeof block.check_id === "string"
    ) {
      const type = block.kind === "confirm" ? "observation_only" : "learner_answer";
      checks.push({ type, id: block.check_id });
    }
  }
  return checks;
}

function stepView(step: AuthoringStep, sheet: string): Step {
  const task = step.blocks.find((block) => block.kind === "task");
  const cells: CellTarget[] = step.blocks.filter(isTarget).map((block) => ({
    ...(block.sheet ? { sheet: block.sheet } : {}),
    range: block.range ?? "",
    role: block.role ?? "target",
    ...(block.label ? { label: block.label } : {}),
  }));
  const ui: UiTarget[] = step.blocks
    .filter((block): block is Extract<Block, { kind: "ribbon" }> => block.kind === "ribbon")
    .filter((block) => block.in_targets !== false && Boolean(block.control))
    .map((block) => ({ control: block.control ?? "", ...(block.tab ? { tab: block.tab } : {}) }));
  const highlight = cells.length > 0 ? [{ cells: cells[0] as CellTarget }] : [];
  return {
    id: step.id,
    title: step.title ?? "",
    task: task && typeof task.text === "string" ? task.text : "",
    targets: {
      cells: cells.length > 0 ? cells : [{ sheet, range: "", role: "target" }],
      ...(ui.length ? { ui } : {}),
    },
    checks: stepChecks(step),
    hints: [
      { level: 1, text: "" },
      { level: 2, text: "" },
      { level: 3, text: "", highlight },
      { level: 4, text: "", actions: [] },
    ],
  };
}

/** Phần kịch bản mà sơ đồ cần để vẽ (không phải kết quả biên dịch). */
export function scriptView(doc: AuthoringDoc, exerciseCode: string): Script {
  const fallback = doc.exercise.sheet ?? "";
  return {
    schema_version: "1",
    revision: 1,
    exercise: { id: exerciseCode, title: doc.exercise.title ?? "", sheet: fallback },
    steps: flatSteps(doc).map(({ group, step }) => stepView(step, doc.groups[group]?.sheet ?? fallback)),
    sheet_groups: doc.groups.map((group) => ({
      sheet: group.sheet ?? fallback,
      step_ids: group.steps.map((s) => s.id),
    })),
  };
}

// ---------------------------------------------------------------- khối ↔ node

function sessionFields(block: { check_id?: string; sheet?: string; description?: string }) {
  return {
    ...(block.check_id ? { checkId: block.check_id } : {}),
    ...(block.sheet ? { checkSheet: block.sheet } : {}),
    ...(block.description ? { description: block.description } : {}),
  };
}

export function nodesOfStep(step: AuthoringStep): StepContentNode[] {
  return step.blocks.map((block): StepContentNode => {
    switch (block.kind) {
      case "task":
      case "notice":
        return {
          id: block.id,
          kind: "notice",
          title: block.kind === "task" ? "Yêu cầu bước" : "Thông báo thường",
          message: block.text ?? "",
          role: block.kind === "task" ? "task" : "note",
          ...(block.anchor?.sheet ? { sheet: block.anchor.sheet } : {}),
          anchor: block.anchor?.range ?? "",
        } satisfies NoticeNode;
      case "sheet":
        return {
          id: block.id,
          kind: "sheet",
          sheet: block.sheet ?? "",
          ...(block.add ? { add: true } : {}),
          instruction: block.instruction ?? "",
        };
      case "range":
        return {
          id: block.id,
          kind: "range",
          sheet: block.sheet ?? "",
          range: block.range ?? "",
          role: block.role ?? "target",
          label: block.label ?? "",
          instruction: block.instruction ?? "",
          ...(block.in_targets !== undefined ? { inTargets: block.in_targets } : {}),
          ...(block.in_guide !== undefined ? { inGuide: block.in_guide } : {}),
        } satisfies RangeNode;
      case "ribbon":
        return {
          id: block.id,
          kind: "function",
          control: block.control ?? "",
          ...(block.tab ? { tab: block.tab } : {}),
          label: block.label ?? "",
          instruction: block.instruction ?? "",
          ...(block.in_targets !== undefined ? { inTargets: block.in_targets } : {}),
          ...(block.in_guide !== undefined ? { inGuide: block.in_guide } : {}),
          ...(block.observe ? { observe: true } : {}),
        } satisfies FunctionNode;
      case "lines":
        return {
          id: block.id,
          kind: "lines",
          axis: block.axis ?? "cols",
          lines: block.lines ?? [],
          instruction: block.instruction ?? "",
        } satisfies LinesNode;
      case "formula":
        return {
          id: block.id,
          kind: "formula",
          sheet: block.sheet ?? "",
          range: block.range ?? "",
          label: block.label ?? "",
          fn: block.function ?? "",
          args: block.arguments ?? [],
          raw: block.formula ?? "",
          instruction: block.instruction ?? "",
          ...(block.in_targets !== undefined ? { inTargets: block.in_targets } : {}),
          ...(block.stepwise === false ? { stepwise: false } : {}),
          ...(block.argument_notes && Object.keys(block.argument_notes).length > 0
            ? { argumentNotes: { ...block.argument_notes } }
            : {}),
        } satisfies FormulaNode;
      case "fill":
        return {
          id: block.id,
          kind: "fill",
          sheet: block.sheet ?? "",
          from: block.from ?? "",
          range: block.range ?? "",
          label: block.label ?? "",
          method: block.method ?? "fill_handle",
          instruction: block.instruction ?? "",
          ...(block.in_targets !== undefined ? { inTargets: block.in_targets } : {}),
        } satisfies FillNode;
      case "dialog":
        return {
          id: block.id,
          kind: "dialog",
          dialog: block.dialog ?? "",
          tab: block.tab ?? "",
          control: block.control ?? "",
          instruction: block.instruction ?? "",
        } satisfies DialogNode;
      case "operation":
        return {
          id: block.id,
          kind: "operation",
          action: block.action ?? "hide",
          axis: block.axis ?? "cols",
          lines: block.lines ?? [],
          ...(block.count !== undefined ? { count: block.count } : {}),
          sizes: block.sizes ?? {},
        } satisfies OperationNode;
      case "checkpoint": {
        const criteria = block.criteria ?? [];
        const first = criteria.find((c) => typeof c.range === "string");
        return {
          id: block.id,
          kind: "checkpoint",
          sheet: typeof first?.sheet === "string" ? first.sheet : "",
          range: typeof first?.range === "string" ? first.range : "",
          criteria,
          existing: block.uses ?? [],
          passMessage: block.pass_message ?? "",
          failMessage: block.fail_message ?? "",
        } satisfies CheckpointNode;
      }
      case "verify": {
        const criteria = block.criteria ?? [];
        const first = criteria.find((c) => typeof c.range === "string");
        return {
          id: block.id,
          kind: "verify",
          sheet: typeof first?.sheet === "string" ? first.sheet : "",
          range: typeof first?.range === "string" ? first.range : "",
          criteria,
        } satisfies VerifyNode;
      }
      case "confirm":
        return {
          id: block.id,
          kind: "confirm",
          confirmText: block.confirm_text ?? "",
          ...sessionFields(block),
        } satisfies ConfirmNode;
      case "question":
        return {
          id: block.id,
          kind: "question",
          prompt: block.prompt ?? "",
          answer: block.answer ?? "",
          correctMessage: block.correct_message ?? "",
          wrongMessage: block.wrong_message ?? "",
          ...sessionFields(block),
        } satisfies QuestionNode;
      default:
        return { id: block.id, kind: "locked", block };
    }
  });
}

const opt = <T>(key: string, value: T | undefined | "") =>
  value === undefined || value === "" ? {} : { [key]: value };

export function blocksOfNodes(nodes: StepContentNode[]): Block[] {
  return nodes.map((node): Block => {
    switch (node.kind) {
      case "notice": {
        const range = node.anchor?.trim() ?? "";
        const anchor = range ? { ...opt("sheet", node.sheet), range } : undefined;
        return {
          id: node.id,
          kind: node.role === "task" ? "task" : "notice",
          text: node.message,
          ...(anchor ? { anchor } : {}),
        };
      }
      case "sheet":
        return {
          id: node.id,
          kind: "sheet",
          sheet: node.sheet,
          ...(node.add ? { add: true } : {}),
          ...opt("instruction", node.instruction),
        };
      case "range":
        return {
          id: node.id,
          kind: "range",
          ...opt("sheet", node.sheet),
          range: node.range,
          role: node.role,
          ...opt("label", node.label),
          ...opt("instruction", node.instruction),
          ...opt("in_targets", node.inTargets),
          ...opt("in_guide", node.inGuide),
        };
      case "function":
        return {
          id: node.id,
          kind: "ribbon",
          control: node.control,
          ...opt("tab", node.tab),
          ...opt("label", node.label),
          ...opt("instruction", node.instruction),
          ...opt("in_targets", node.inTargets),
          ...opt("in_guide", node.inGuide),
          ...(node.observe ? { observe: true } : {}),
        };
      case "lines":
        return {
          id: node.id,
          kind: "lines",
          axis: node.axis,
          lines: node.lines,
          ...opt("instruction", node.instruction),
        };
      case "formula":
        return {
          id: node.id,
          kind: "formula",
          ...opt("sheet", node.sheet),
          range: node.range,
          ...opt("label", node.label),
          ...(node.fn ? { function: node.fn, arguments: node.args } : { formula: node.raw }),
          ...opt("instruction", node.instruction),
          ...opt("in_targets", node.inTargets),
          ...(node.stepwise === false ? { stepwise: false } : {}),
          ...notesField(node.argumentNotes),
        };
      case "fill":
        return {
          id: node.id,
          kind: "fill",
          ...opt("sheet", node.sheet),
          from: node.from,
          range: node.range,
          ...opt("label", node.label),
          ...(node.method === "copy_paste" ? { method: node.method } : {}),
          ...opt("instruction", node.instruction),
          ...opt("in_targets", node.inTargets),
        };
      case "dialog":
        return {
          id: node.id,
          kind: "dialog",
          dialog: node.dialog,
          ...opt("tab", node.tab),
          ...opt("control", node.control),
          ...opt("instruction", node.instruction),
        };
      case "operation": {
        const sizes = Object.fromEntries(
          Object.entries(node.sizes).filter(([line]) => node.lines.includes(line)),
        );
        const count = node.action === "insert" && node.count !== undefined && node.count !== 1;
        return {
          id: node.id,
          kind: "operation",
          action: node.action,
          axis: node.axis,
          lines: node.lines,
          ...(count ? { count: node.count } : {}),
          ...(node.action === "resize" && Object.keys(sizes).length > 0 ? { sizes } : {}),
        };
      }
      case "checkpoint": {
        const flag = normalizeCheckpoint(node);
        return {
          id: flag.id,
          kind: "checkpoint",
          criteria: flag.criteria,
          ...(flag.existing.length > 0 ? { uses: flag.existing } : {}),
          pass_message: flag.passMessage,
          ...opt("fail_message", flag.failMessage),
        };
      }
      case "verify":
        return { id: node.id, kind: "verify", criteria: node.criteria };
      case "confirm":
        return {
          id: node.id,
          kind: "confirm",
          confirm_text: node.confirmText,
          ...opt("check_id", node.checkId),
          ...opt("sheet", node.checkSheet),
          ...opt("description", node.description),
        };
      case "question":
        return {
          id: node.id,
          kind: "question",
          prompt: node.prompt,
          answer: node.answer,
          correct_message: node.correctMessage,
          wrong_message: node.wrongMessage,
          ...opt("check_id", node.checkId),
          ...opt("sheet", node.checkSheet),
          ...opt("description", node.description),
        };
      case "locked":
        return node.block;
    }
  });
}

// ---------------------------------------------------------------- thao tác trên tài liệu

function locate(doc: AuthoringDoc, index: number): FlatStep | undefined {
  return flatSteps(doc)[index];
}

function withGroups(doc: AuthoringDoc, groups: AuthoringGroup[]): AuthoringDoc {
  return { ...doc, groups: groups.filter((group) => group.steps.length > 0) };
}

function replaceStep(doc: AuthoringDoc, index: number, step: AuthoringStep): AuthoringDoc {
  const at = locate(doc, index);
  if (!at) return doc;
  const groups = doc.groups.map((group, g) =>
    g === at.group ? { ...group, steps: group.steps.map((s, p) => (p === at.position ? step : s)) } : group,
  );
  return { ...doc, groups };
}

function allBlockIds(doc: AuthoringDoc): string[] {
  return flatSteps(doc).flatMap(({ step }) => step.blocks.map((block) => block.id));
}

function newGroupId(doc: AuthoringDoc): string {
  const taken = new Set(doc.groups.map((group) => group.id));
  let n = doc.groups.length + 1;
  while (taken.has(`g${String(n)}`)) n++;
  return `g${String(n)}`;
}

export interface NewStep {
  title: string;
  task: string;
  sheet: string;
  range: string;
  /** Nhóm trang tính nhận bước (chỉ số trong `stepGroups`); -1 thì mở nhóm mới ở cuối cho trang `sheet`. */
  groupIndex: number;
  /** Chèn trước bước có chỉ số này (phải thuộc nhóm); bỏ trống thì nối cuối nhóm. */
  beforeIndex?: number;
  /** Khối dựng sẵn đứng sau khối Yêu cầu và Chọn vùng (bước từ mẫu); mã khối đặt lúc chèn. */
  blocks?: Record<string, unknown>[];
  /** Phần còn lại của bước từ mẫu (gợi ý, phản hồi). */
  extra?: Partial<AuthoringStep>;
}

/** Thêm bước gồm khối Yêu cầu bước và Chọn vùng; trả về tài liệu mới và mã bước vừa tạo. */
export function insertStep(doc: AuthoringDoc, input: NewStep): { doc: AuthoringDoc; stepId: string } {
  const steps = flatSteps(doc);
  if (steps.length >= MAX_STEPS) return { doc, stepId: "" };
  const ids = new Set(steps.map(({ step }) => step.id));
  let number = steps.length + 1;
  while (ids.has(`step_${String(number)}`)) number++;
  const taken = allBlockIds(doc);
  const task = newBlockId(taken);
  const step: AuthoringStep = {
    id: `step_${String(number)}`,
    title: input.title,
    blocks: [
      { id: task, kind: "task", text: input.task },
      // Bước chỉ dùng nút lệnh (in, thiết lập trang…) không có vùng ô
      ...(input.range
        ? [
            {
              id: newBlockId([...taken, task]),
              kind: "range" as const,
              sheet: input.sheet,
              range: input.range,
              role: "target" as const,
            },
          ]
        : []),
    ],
    ...input.extra,
  };
  for (const block of input.blocks ?? []) {
    const id = newBlockId([...taken, ...step.blocks.map((item) => item.id)]);
    step.blocks.push({ ...block, id } as Block);
  }
  const target =
    input.groupIndex < 0
      ? undefined
      : (doc.groups[input.groupIndex] ??
        doc.groups.find((group) => (group.sheet ?? doc.exercise.sheet) === input.sheet));
  if (!target) {
    return {
      doc: { ...doc, groups: [...doc.groups, { id: newGroupId(doc), sheet: input.sheet, steps: [step] }] },
      stepId: step.id,
    };
  }
  const g = doc.groups.indexOf(target);
  const start = stepGroups(doc)[g]?.start ?? 0;
  const before = input.beforeIndex === undefined ? target.steps.length : input.beforeIndex - start;
  const at = Math.max(0, Math.min(before, target.steps.length));
  const groups = doc.groups.map((group, i) =>
    i === g ? { ...group, steps: [...group.steps.slice(0, at), step, ...group.steps.slice(at)] } : group,
  );
  return { doc: { ...doc, groups }, stepId: step.id };
}

export function removeStep(doc: AuthoringDoc, index: number): AuthoringDoc {
  const at = locate(doc, index);
  if (!at) return doc;
  const removed = at.step.id;
  const groups = doc.groups.map((group, g) =>
    g === at.group ? { ...group, steps: group.steps.filter((_, p) => p !== at.position) } : group,
  );
  const completion = doc.completion as { criteria?: { step_ids: string[] }[] } | undefined;
  const criteria = completion?.criteria
    ?.map((item) => ({ ...item, step_ids: item.step_ids.filter((id) => id !== removed) }))
    .filter((item) => item.step_ids.length > 0);
  return withGroups({ ...doc, ...(completion ? { completion: { ...completion, criteria } } : {}) }, groups);
}

/** Đổi thứ tự bước trong cùng nhóm trang tính (không kéo sang nhóm khác). */
export function moveStep(doc: AuthoringDoc, index: number, delta: number): AuthoringDoc {
  const at = locate(doc, index);
  if (!at) return doc;
  const group = doc.groups[at.group];
  const to = at.position + delta;
  if (!group || to < 0 || to >= group.steps.length || delta === 0) return doc;
  const steps = [...group.steps];
  const [step] = steps.splice(at.position, 1);
  if (step) steps.splice(to, 0, step);
  return { ...doc, groups: doc.groups.map((g, i) => (i === at.group ? { ...g, steps } : g)) };
}

export function moveGroup(doc: AuthoringDoc, from: number, to: number): AuthoringDoc {
  if (from === to || !doc.groups[from] || to < 0 || to >= doc.groups.length) return doc;
  const groups = [...doc.groups];
  const [group] = groups.splice(from, 1);
  if (group) groups.splice(to, 0, group);
  return { ...doc, groups };
}

export function renameStep(doc: AuthoringDoc, index: number, title: string): AuthoringDoc {
  const at = locate(doc, index);
  return at ? replaceStep(doc, index, { ...at.step, title }) : doc;
}

/**
 * Ghi các node của Sơ đồ nội dung vào bước. Trang tính chính đổi (khối Chọn vùng sang trang khác) thì bước
 * chuyển xuống cuối nhóm (lượt cuối) của trang đó (chưa có thì mở nhóm mới ở cuối), giữ đúng thứ tự làm bài theo nhóm.
 */
export function setStepNodes(doc: AuthoringDoc, index: number, nodes: StepContentNode[]): AuthoringDoc {
  const at = locate(doc, index);
  if (!at) return doc;
  const step = { ...at.step, blocks: blocksOfNodes(nodes) };
  const updated = replaceStep(doc, index, step);
  const fallback = doc.exercise.sheet ?? "";
  const current = updated.groups[at.group];
  const sheet = primarySheet(step, current?.sheet ?? fallback);
  if (!current || (current.sheet ?? fallback) === sheet || doc.emit_sheet_groups === false) return updated;
  const groups = updated.groups.map((group, g) =>
    g === at.group ? { ...group, steps: group.steps.filter((s) => s.id !== step.id) } : group,
  );
  const target = groups.findLastIndex((group) => (group.sheet ?? fallback) === sheet);
  const moved =
    target >= 0
      ? groups.map((group, g) => (g === target ? { ...group, steps: [...group.steps, step] } : group))
      : [...groups, { id: newGroupId(updated), sheet, steps: [step] }];
  return withGroups(updated, moved);
}

/** Mọi mã điều kiện ghi rõ trong tài liệu (để nhân bản không sinh mã trùng). */
function explicitCheckIds(doc: AuthoringDoc): Set<string> {
  const ids = new Set<string>();
  for (const { step } of flatSteps(doc)) {
    for (const block of step.blocks as Record<string, unknown>[]) {
      const lists = [block.criteria, block.checks].filter(Array.isArray) as Record<string, unknown>[][];
      for (const check of lists.flat()) if (typeof check.id === "string") ids.add(check.id);
      if (typeof block.check_id === "string") ids.add(block.check_id);
    }
  }
  return ids;
}

function uniqueId(base: string, taken: Set<string>, max = 40): string {
  let n = 2;
  const stem = base.slice(0, max - 4);
  while (taken.has(`${stem}_${String(n)}`)) n++;
  const id = `${stem}_${String(n)}`;
  taken.add(id);
  return id;
}

/** Mã đã dùng trong một tài liệu: chép bước vào đó thì sinh mã mới không trùng. */
export interface TakenIds {
  steps: Set<string>;
  blocks: string[];
  checks: Set<string>;
}

export function takenIds(doc: AuthoringDoc): TakenIds {
  return {
    steps: new Set(flatSteps(doc).map(({ step }) => step.id)),
    blocks: allBlockIds(doc),
    checks: explicitCheckIds(doc),
  };
}

/**
 * Bản sao một bước với mã bước, mã khối, mã điều kiện mới (ghi thêm vào `taken`); Red Flag của bản sao trỏ tới
 * điều kiện của chính bản sao. Dùng cho Nhân bản và áp dụng mẫu (GĐ9 bước 9.1).
 */
export function copyStep(step: AuthoringStep, taken: TakenIds): AuthoringStep {
  const renamed = new Map<string, string>(); // mã điều kiện cũ → mới
  const blockMap = new Map<string, string>(); // mã khối cũ → mới
  for (const block of step.blocks) {
    const id = newBlockId(taken.blocks);
    taken.blocks.push(id);
    blockMap.set(block.id, id);
  }
  const rename = (id: unknown) => {
    if (typeof id !== "string") return id;
    const known = renamed.get(id);
    if (known) return known;
    const next = uniqueId(id, taken.checks);
    renamed.set(id, next);
    return next;
  };
  const withIds = (list: unknown) =>
    Array.isArray(list)
      ? (list as Record<string, unknown>[]).map((check) =>
          typeof check.id === "string" ? { ...check, id: rename(check.id) } : { ...check },
        )
      : list;
  const blocks = step.blocks.map((block) => {
    const copy: Record<string, unknown> = { ...structuredClone(block), id: blockMap.get(block.id) };
    if ("criteria" in copy) copy.criteria = withIds(copy.criteria);
    if ("checks" in copy) copy.checks = withIds(copy.checks);
    if (typeof copy.check_id === "string") copy.check_id = rename(copy.check_id);
    return copy as Block;
  });
  // Red Flag dùng thêm điều kiện của khối khác: trỏ sang điều kiện tương ứng của bản sao
  const retarget = (use: string) => {
    const known = renamed.get(use);
    if (known) return known;
    const generated = /^(b[a-z0-9]{6})_(\d+)$/.exec(use);
    const mapped = generated?.[1] ? blockMap.get(generated[1]) : undefined;
    return mapped ? `${mapped}_${generated?.[2] ?? ""}` : use;
  };
  for (const block of blocks) {
    if (block.kind === "checkpoint" && block.uses) block.uses = block.uses.map(retarget);
  }
  const id = taken.steps.has(step.id) ? uniqueId(step.id, taken.steps) : step.id;
  taken.steps.add(id);
  return { ...structuredClone(step), id, blocks };
}

/** Nhân bản bước ngay sau bước gốc (cùng nhóm), mọi mã đều mới. */
export function duplicateStep(doc: AuthoringDoc, index: number): { doc: AuthoringDoc; stepId: string } {
  const steps = flatSteps(doc);
  const at = steps[index];
  if (!at || steps.length >= MAX_STEPS) return { doc, stepId: "" };
  const copy: AuthoringStep = {
    ...copyStep(at.step, takenIds(doc)),
    title: `${at.step.title ?? ""} (bản sao)`.trim(),
  };
  const groups = doc.groups.map((group, g) =>
    g === at.group
      ? {
          ...group,
          steps: [...group.steps.slice(0, at.position + 1), copy, ...group.steps.slice(at.position + 1)],
        }
      : group,
  );
  return { doc: { ...doc, groups }, stepId: copy.id };
}

/**
 * Chuyển bước sang nhóm trang tính khác (trước bước `beforeIndex`, bỏ trống thì cuối nhóm). Bước làm trên
 * trang tính của nhóm nên các vùng mục tiêu đang ở trang cũ được chuyển sang trang mới (tầng 2 yêu cầu trang
 * chính của bước khớp nhóm).
 */
export function moveStepToGroup(
  doc: AuthoringDoc,
  index: number,
  groupIndex: number,
  beforeIndex?: number,
): AuthoringDoc {
  const at = locate(doc, index);
  const target = doc.groups[groupIndex];
  if (!at || !target || at.group === groupIndex) return doc;
  const fallback = doc.exercise.sheet ?? "";
  const from = doc.groups[at.group]?.sheet ?? fallback;
  const to = target.sheet ?? fallback;
  const step: AuthoringStep = {
    ...at.step,
    blocks: at.step.blocks.map((block) =>
      // Chỉ vùng mục tiêu: vùng nguồn (dữ liệu tham chiếu) vẫn có thể nằm ở trang cũ
      isTarget(block) && (block.role ?? "target") === "target" && (block.sheet ?? fallback) === from
        ? { ...block, sheet: to }
        : block,
    ),
  };
  const start = stepGroups(doc)[groupIndex]?.start ?? 0;
  const position =
    beforeIndex === undefined
      ? target.steps.length
      : Math.max(0, Math.min(beforeIndex - start, target.steps.length));
  const groups = doc.groups.map((group, g) => {
    if (g === at.group) return { ...group, steps: group.steps.filter((_, p) => p !== at.position) };
    if (g === groupIndex)
      return { ...group, steps: [...group.steps.slice(0, position), step, ...group.steps.slice(position)] };
    return group;
  });
  return withGroups(doc, groups);
}

// ---------------------------------------------------------------- lỗi của Backend

const STEP_PATH = /^\/groups\/(\d+)\/steps\/(\d+)(?:\/|$)/;

/** Chỉ số bước (theo `flatSteps`) của một lỗi, hoặc `undefined` khi lỗi thuộc cả tài liệu. */
export function issueStepIndex(doc: AuthoringDoc, path: string): number | undefined {
  const match = STEP_PATH.exec(path);
  if (!match) return undefined;
  const [g, s] = [Number(match[1]), Number(match[2])];
  const index = flatSteps(doc).findIndex(({ group, position }) => group === g && position === s);
  return index >= 0 ? index : undefined;
}

/** Số lỗi chặn lưu theo từng bước (chỉ số bước → số lỗi). */
export function errorCountByStep(doc: AuthoringDoc, issues: AuthoringIssue[]): Map<number, number> {
  const counts = new Map<number, number>();
  for (const issue of issues) {
    if (issue.level !== "error") continue;
    const index = issueStepIndex(doc, issue.path);
    if (index !== undefined) counts.set(index, (counts.get(index) ?? 0) + 1);
  }
  return counts;
}

/** Cách sửa theo mã lỗi (excel_core/authoring/issues.py). */
export function fixHint(issue: AuthoringIssue): string {
  // Phần toàn bài (mục Cả bài): cách sửa theo phần, không theo khối
  if (issue.path.startsWith("/global_checks"))
    return "Mở thẻ Điều kiện toàn bài trong mục Cả bài, chọn loại điều kiện và nhập vùng ô (ví dụ B17:I22).";
  if (issue.path.startsWith("/references"))
    return "Mở thẻ Nguồn trích dẫn trong mục Cả bài và nhập đủ loại, tên nguồn.";
  if (issue.path.startsWith("/completion"))
    return "Mở thẻ Màn hình hoàn thành trong mục Cả bài: mỗi tiêu chí cần nội dung và ít nhất một bước còn trong bài.";
  if (/^\/(exercise|meta)(\/|$)/.test(issue.path))
    return "Mở thẻ Tổng quan trong mục Cả bài và nhập tên bài.";
  switch (issue.code) {
    case "task_missing":
      return "Bấm + Thêm khối, chọn “Lời nhắn cho học viên” và nhập yêu cầu của bước.";
    case "target_missing":
      return "Thêm khối Chọn vùng (ví dụ E7:E10), hoặc khối Chọn chức năng nếu bước chỉ dùng nút lệnh như In.";
    case "range_invalid":
      return "Mở khối được khoanh đỏ, nhập địa chỉ một ô hoặc một vùng liền kề (ví dụ B2 hoặc E7:E10).";
    case "control_invalid":
      return issue.message.includes("hộp thoại") || issue.message.includes("tab")
        ? "Mở khối Trong hộp thoại, chọn lại hộp thoại, tab và điều khiển trong danh sách."
        : "Mở khối Chọn chức năng, chọn lại nút trên Ribbon.";
    case "checkpoint_empty":
      return "Mở khối Điểm kiểm tra, thêm ít nhất một tiêu chí.";
    case "too_many_guide_items":
      return "Bước có quá nhiều thao tác Chọn vùng / Chức năng: tách bớt sang một bước mới.";
    case "too_many_notices":
      return "Mỗi bước tối đa 5 lời nhắn cho học viên: gộp hoặc xóa bớt.";
    case "step_id_duplicate":
    case "block_id_duplicate":
      return "Tải lại trang; nếu vẫn còn, xóa rồi tạo lại bước bị trùng.";
    case "script_schema":
      return "Mở khối được khoanh đỏ và sửa tiêu chí có nhãn “Cần sửa”.";
    case "script_cross_reference":
      if (issue.message.includes("lần chọn này cần"))
        return "Nếu khối Chọn vùng đứng trước không cần cho thao tác này thì xóa nó; nếu cần thì thêm khối Điểm kiểm tra giữa hai lần chọn.";
      return issue.message.includes("nguồn trích dẫn")
        ? "Mở bước, ở thẻ Gợi ý bỏ chọn nguồn không còn trong bài, hoặc thêm lại nguồn ở mục Cả bài."
        : "Kiểm lại vùng, nút và tiêu chí của khối được nêu cho khớp nhau.";
    default:
      return "Mở khối được nêu và nhập đủ các ô còn trống.";
  }
}

// ---------------------------------------------------------------- thao tác cấu trúc (GĐ4 bước 4.2)

export interface OperationInput {
  sheet: string;
  operation: {
    action: string;
    axis: string;
    lines: string[];
    count?: number;
    sizes?: Record<string, number>;
  };
}

/**
 * Mọi thao tác cấu trúc của bài theo thứ tự trên sơ đồ (bước `stepIndex` lấy các khối đang sửa `nodes`) và vị
 * trí của khối `blockId` trong đó: Backend làm lần lượt trên file đề để xem trước thao tác này.
 */
export function operationSequence(
  doc: AuthoringDoc,
  stepIndex: number,
  nodes: StepContentNode[],
  blockId: string,
): { operations: OperationInput[]; index: number } {
  const operations: OperationInput[] = [];
  let index = -1;
  flatSteps(doc).forEach(({ group, step }, i) => {
    const blocks = i === stepIndex ? blocksOfNodes(nodes) : step.blocks;
    const sheet = primarySheet({ ...step, blocks }, doc.groups[group]?.sheet ?? doc.exercise.sheet ?? "");
    for (const block of blocks) {
      if (block.kind !== "operation" || !block.action || !block.axis) continue;
      if (block.id === blockId) index = operations.length;
      const { action, axis, lines = [], count, sizes } = block;
      operations.push({
        sheet,
        operation: { action, axis, lines, ...(count ? { count } : {}), ...(sizes ? { sizes } : {}) },
      });
    }
  });
  return { operations, index };
}

/** Ý nghĩa tham số khác trống (lời trống coi như chưa viết). */
function notesField(notes: Record<string, string> | undefined): { argument_notes?: Record<string, string> } {
  const kept = Object.entries(notes ?? {})
    .map(([key, text]) => [key, text.trim()] as const)
    .filter(([, text]) => text);
  return kept.length > 0 ? { argument_notes: Object.fromEntries(kept) } : {};
}
